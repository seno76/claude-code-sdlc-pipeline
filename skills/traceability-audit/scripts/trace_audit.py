#!/usr/bin/env python3
"""Аудит матрицы трассировки.

Использование:
    trace_audit.py docs/02-traceability.csv docs/02-requirements.md [--iteration N]

--iteration N — проверять только требования итерации N по столбцу «Итерация» SRS.
    Берутся строки таблиц, где в заголовке есть столбцы «ID» и «Итерация», а ID
    требования стоит в первой ячейке; итерация — ведущее число ячейки («1», «2»;
    «—» не относится ни к одной итерации). Приоритет и строка берутся из той же
    строки определения (столбец «Приоритет»). Строки CSV без требования в SRS
    сверяются со всем SRS, а не с отфильтрованным набором.
Без --iteration поведение прежнее: все требования SRS.

Печатает таблицу пробелов в формате `file:line: message`.
exit 1 — если есть требование с приоритетом Must без test_id (или файлы не читаются).
exit 0 — иначе (пробелы Should/Could печатаются как предупреждения).
"""
import csv
import re
import sys
from pathlib import Path

REQ_ID = re.compile(r"\b((?:FR|NFR)-\d{3})\b")
# В строках определения (режим --iteration) ID может иметь буквенный суффикс: NFR-001a.
REQ_ID_DEF = re.compile(r"(?:FR|NFR)-\d{3}[a-z]?")
PRIORITY = re.compile(r"\b(Must|Should|Could|Won't)\b", re.IGNORECASE)


def parse_requirements(path: Path):
    """Возвращает {req_id: (priority, line_no)} по таблицам SRS."""
    reqs = {}
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.lstrip().startswith("|"):
            continue
        m = REQ_ID.search(line)
        if not m:
            continue
        rid = m.group(1)
        pm = PRIORITY.search(line)
        prio = pm.group(1).capitalize() if pm else "Unknown"
        reqs.setdefault(rid, (prio, n))
    return reqs


def _cells(line: str):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def parse_iterations(path: Path):
    """Возвращает {req_id: (iteration|None, priority, line_no)} по строкам определения
    требований — таблицам SRS со столбцом «Итерация»."""
    result = {}
    header = None  # (idx_iter, idx_prio)
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.lstrip().startswith("|"):
            header = None
            continue
        cells = _cells(line)
        if cells and cells[0] == "ID":
            header = None
            if "Итерация" in cells:
                prio_idx = cells.index("Приоритет") if "Приоритет" in cells else None
                header = (cells.index("Итерация"), prio_idx)
            continue
        if header is None:
            continue
        m = REQ_ID_DEF.fullmatch(cells[0]) if cells else None
        if not m:
            continue
        it_idx, prio_idx = header
        it_cell = cells[it_idx] if it_idx < len(cells) else ""
        im = re.match(r"\d+", it_cell)
        iteration = int(im.group(0)) if im else None
        prio = "Unknown"
        if prio_idx is not None and prio_idx < len(cells):
            pm = PRIORITY.search(cells[prio_idx])
            if pm:
                prio = pm.group(1).capitalize()
        result.setdefault(m.group(0), (iteration, prio, n))
    return result


def parse_csv(path: Path):
    rows = []
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        expected = {"req_id", "story_id", "task_id", "test_id", "module"}
        if not reader.fieldnames or not expected.issubset(set(reader.fieldnames)):
            print(f"{path}:1: ожидались колонки {','.join(sorted(expected))}, "
                  f"получены {reader.fieldnames}")
            sys.exit(1)
        for n, row in enumerate(reader, 2):
            rows.append((n, {k: (v or "").strip() for k, v in row.items()}))
    return rows


def main(argv):
    args = list(argv[1:])
    iteration = None
    if "--iteration" in args:
        i = args.index("--iteration")
        if i + 1 >= len(args) or not re.fullmatch(r"\d+", args[i + 1], re.ASCII):
            print(__doc__)
            return 2
        iteration = int(args[i + 1])
        del args[i:i + 2]
    if len(args) != 2:
        print(__doc__)
        return 2
    csv_path, srs_path = Path(args[0]), Path(args[1])
    for p in (csv_path, srs_path):
        if not p.is_file():
            print(f"{p}:0: файл не найден")
            return 1

    all_reqs = parse_requirements(srs_path)
    reqs = all_reqs
    if iteration is not None:
        defs = parse_iterations(srs_path)
        if not defs:
            print(f"{srs_path}:0: нет таблиц требований со столбцом «Итерация»")
            return 1
        all_reqs = {**all_reqs, **{rid: (p, n) for rid, (_, p, n) in defs.items()}}
        reqs = {rid: (prio, n) for rid, (it, prio, n) in defs.items() if it == iteration}
        if not reqs:
            print(f"{srs_path}:0: нет требований итерации {iteration} в столбце «Итерация»")
            return 1
        print(f"Итерация {iteration}: требований {len(reqs)} из {len(defs)} определённых в SRS")
    rows = parse_csv(csv_path)

    by_req = {}
    for n, row in rows:
        by_req.setdefault(row["req_id"], []).append((n, row))

    errors = 0
    warnings = 0
    table = []  # (req_id, prio, task_ids, test_ids, gap)

    for rid, (prio, line) in sorted(reqs.items()):
        links = by_req.get(rid, [])
        task_ids = sorted({r["task_id"] for _, r in links if r["task_id"]})
        test_ids = sorted({t for _, r in links for t in r["test_id"].split(";") if t.strip()})
        gaps = []
        if not links:
            gaps.append("нет строки в CSV")
        if not task_ids:
            gaps.append("без task_id")
        if not test_ids:
            gaps.append("без test_id")
        gap = "; ".join(gaps) or "—"
        table.append((rid, prio, ",".join(task_ids) or "—", ",".join(test_ids) or "—", gap))
        if gaps:
            msg = f"{srs_path}:{line}: {rid} ({prio}) {gap}"
            if prio == "Must" and not test_ids:
                print(f"{msg} [ERROR]")
                errors += 1
            else:
                print(f"{msg} [WARN]")
                warnings += 1

    # тесты/строки CSV без требования в SRS
    for n, row in rows:
        rid = row["req_id"]
        if rid not in all_reqs:
            print(f"{csv_path}:{n}: {rid or '<пусто>'} отсутствует в SRS "
                  f"(test_id={row['test_id'] or '—'}) [WARN]")
            warnings += 1

    print()
    print("| req_id | Приоритет | task_id | test_id | Пробел |")
    print("|---|---|---|---|---|")
    for rid, prio, tasks, tests, gap in table:
        print(f"| {rid} | {prio} | {tasks} | {tests} | {gap} |")

    must_total = sum(1 for p, _ in reqs.values() if p == "Must")
    must_gap = sum(1 for rid, prio, _, tests, _ in table if prio == "Must" and tests == "—")
    covered = sum(1 for *_, tests, _ in table if tests != "—")
    pct = round(100 * covered / len(reqs)) if reqs else 0
    print()
    print(f"Требований всего: {len(reqs)}; Must: {must_total}; Must без test_id: {must_gap}; "
          f"покрытие тестами: {pct} %; предупреждений: {warnings}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
