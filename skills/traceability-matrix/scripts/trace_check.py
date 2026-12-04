#!/usr/bin/env python3
"""Проверка матрицы трассировки.

Использование:
  trace_check.py <02-requirements.md> <02-traceability.csv> [<каталог 02-stories>]

Ошибки (exit 1):
  - заголовок CSV ≠ req_id,story_id,task_id,test_id,module;
  - req_id в CSV отсутствует в SRS;
  - story_id в CSV отсутствует в каталоге историй (если каталог передан);
  - требование FR/NFR из SRS с приоритетом Must/Should/Could не имеет
    ни одной строки с непустым story_id.
    Won't и «не применимо» — исключение (строка с пустым story_id допустима).
Печатает file:line: message и сводку покрытия по столбцам task_id/test_id.
"""
import csv
import os
import re
import sys

EXPECTED_HEADER = ["req_id", "story_id", "task_id", "test_id", "module"]
REQ_ROW_RE = re.compile(r"^\|\s*(N?FR-\d{3}[a-z]?)\s*\|")
PRIO_RE = re.compile(r"\|\s*(Must|Should|Could|Won't|Won’t)\s*\|", re.IGNORECASE)
NA_RE = re.compile(r"не применимо", re.IGNORECASE)
REQ_ID_RE = re.compile(r"^N?FR-\d{3}[a-z]?$")
STORY_ID_RE = re.compile(r"^US-\d{3}$")


def load_requirements(path):
    """Возвращает {req_id: {'line': n, 'optional': bool}}."""
    reqs = {}
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            m = REQ_ROW_RE.match(line.strip())
            if not m:
                continue
            rid = m.group(1)
            pm = PRIO_RE.search(line)
            prio = pm.group(1).lower() if pm else ""
            optional = prio.startswith("won") or bool(NA_RE.search(line))
            if rid not in reqs:
                reqs[rid] = {"line": n, "optional": optional}
    return reqs


def load_stories(dir_path):
    ids = set()
    if not dir_path or not os.path.isdir(dir_path):
        return None
    for name in os.listdir(dir_path):
        m = re.match(r"^(US-\d{3})\.md$", name)
        if m:
            ids.add(m.group(1))
    return ids


def main():
    if len(sys.argv) not in (3, 4):
        print(__doc__)
        return 2
    srs_path, csv_path = sys.argv[1], sys.argv[2]
    stories_dir = sys.argv[3] if len(sys.argv) == 4 else None

    errors = []
    try:
        reqs = load_requirements(srs_path)
    except OSError as e:
        print(f"{srs_path}:0: не удалось открыть: {e}")
        return 1
    if not reqs:
        errors.append(f"{srs_path}:0: в SRS не найдено требований FR-NNN/NFR-NNN")

    stories = load_stories(stories_dir)

    try:
        with open(csv_path, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f))
    except OSError as e:
        print(f"{csv_path}:0: не удалось открыть: {e}")
        return 1

    if not rows:
        print(f"{csv_path}:0: файл пуст")
        return 1
    header = [h.strip() for h in rows[0]]
    if header != EXPECTED_HEADER:
        errors.append(f"{csv_path}:1: заголовок «{','.join(rows[0])}» ≠ «{','.join(EXPECTED_HEADER)}»")

    covered = {}        # req_id -> set(story_id)
    with_task = set()
    with_test = set()
    for n, row in enumerate(rows[1:], 2):
        if not any(c.strip() for c in row):
            continue
        if len(row) != len(EXPECTED_HEADER):
            errors.append(f"{csv_path}:{n}: {len(row)} колонок вместо {len(EXPECTED_HEADER)}")
            continue
        req_id, story_id, task_id, test_id, module = [c.strip() for c in row]
        if not REQ_ID_RE.match(req_id):
            errors.append(f"{csv_path}:{n}: req_id «{req_id}» не соответствует FR-NNN/NFR-NNN")
            continue
        if req_id not in reqs:
            errors.append(f"{csv_path}:{n}: req_id {req_id} отсутствует в {srs_path}")
        if story_id:
            if not STORY_ID_RE.match(story_id):
                errors.append(f"{csv_path}:{n}: story_id «{story_id}» не соответствует US-NNN")
            elif stories is not None and story_id not in stories:
                errors.append(f"{csv_path}:{n}: история {story_id} не найдена в {stories_dir}")
            covered.setdefault(req_id, set()).add(story_id)
        placeholders = ("—", "-", "N/A", "n/a", "TODO", "TBD")
        for val, label in ((task_id, "task_id"), (test_id, "test_id")):
            if val in placeholders:
                errors.append(f"{csv_path}:{n}: {label} «{val}» — пустая ячейка должна быть пустой")
        if task_id and task_id not in placeholders:
            with_task.add(req_id)
        if test_id and test_id not in placeholders:
            with_test.add(req_id)

    uncovered = []
    for rid, info in sorted(reqs.items()):
        if info["optional"]:
            continue
        if not covered.get(rid):
            uncovered.append(rid)
            errors.append(f"{srs_path}:{info['line']}: {rid} не покрыт ни одной историей (нет строки с story_id в {csv_path})")

    for e in errors:
        print(e)

    mandatory = [r for r, i in reqs.items() if not i["optional"]]
    print(f"Сводка: требований {len(reqs)} (обязательных {len(mandatory)}), "
          f"с историей {len([r for r in mandatory if covered.get(r)])}, "
          f"с task_id {len(with_task & set(mandatory))}, с test_id {len(with_test & set(mandatory))}")
    if uncovered:
        print("Непокрытые: " + ", ".join(uncovered))
    if errors:
        print(f"Ошибок: {len(errors)}")
        return 1
    print("OK: все обязательные требования имеют историю")
    return 0


if __name__ == "__main__":
    sys.exit(main())
