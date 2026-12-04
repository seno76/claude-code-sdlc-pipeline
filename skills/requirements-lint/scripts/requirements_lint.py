#!/usr/bin/env python3
"""Lint для SRS docs/02-requirements.md (ISO/IEC/IEEE 29148).

Использование: requirements_lint.py <путь к 02-requirements.md>
Проверки (ошибки → exit 1):
  - ID вида FR-\\d{3} / NFR-\\d{3} уникальны;
  - в таблицах требований есть колонки ID, Приоритет, Источник, Верификация
    (и Требование); у каждой строки эти ячейки непустые;
  - приоритет ∈ {Must, Should, Could, Won't};
  - верификация ∈ {test, inspection, demo, analysis} или «—» для Won't /
    «не применимо»;
  - стоп-слова неоднозначности без числа в той же строке;
  - нет TBD / TODO / ??? / <…> в строках требований.
Печатает file:line: message.
"""
import re
import sys

ID_RE = re.compile(r"\b(N?FR-\d{3})[a-z]?\b")
ROW_ID_RE = re.compile(r"^\|\s*(N?FR-\d{3}[a-z]?)\s*\|")
PRIORITIES = {"must", "should", "could", "won't", "won’t", "wont"}
VERIFICATION = {"test", "inspection", "demo", "analysis"}
AMBIGUOUS = [
    "быстро", "удобно", "по возможности", "и т.д.", "и т.п.", "как можно",
    "достаточно", "оптимально", "гибко", "просто", "интуитивно", "современно",
    "надёжно", "надежно", "безопасно", "эффективно", "масштабируемо", "корректно",
    "легко", "минимально", "максимально", "при необходимости", "желательно",
]
AMBIGUOUS_RE = re.compile("|".join(re.escape(w) for w in AMBIGUOUS), re.IGNORECASE)
NUMBER_RE = re.compile(r"\d")
TBD_RE = re.compile(r"\bTBD\b|\bTODO\b|\?\?\?|<[^>]*…[^>]*>|<\.\.\.>", re.IGNORECASE)
NA_RE = re.compile(r"не применимо", re.IGNORECASE)

HEADER_ALIASES = {
    "id": "id",
    "требование": "req", "requirement": "req",
    "приоритет": "prio", "priority": "prio",
    "источник": "src", "source": "src",
    "верификация": "ver", "verification": "ver", "метод верификации": "ver",
    "тип": "type",
    "обоснование": "rationale",
}
REQUIRED_COLS = {"id": "ID", "prio": "Приоритет", "src": "Источник", "ver": "Верификация"}


def cells_of(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def is_sep(line):
    return re.match(r"^\s*\|?\s*:?-{3,}", line) is not None


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    path = sys.argv[1]
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError as e:
        print(f"{path}:0: не удалось открыть файл: {e}")
        return 1

    errors = []
    seen = {}
    header = None
    header_line = 0
    in_table = False
    tables_with_reqs = 0

    for n, line in enumerate(lines, 1):
        s = line.strip()
        if not s.startswith("|"):
            in_table = False
            header = None
            continue
        if is_sep(line):
            continue
        cells = cells_of(line)
        if not in_table:
            lowered = [c.lower() for c in cells]
            if "id" in lowered:
                header = {}
                for i, c in enumerate(lowered):
                    canon = HEADER_ALIASES.get(c)
                    if canon and canon not in header:
                        header[canon] = i
                header_line = n
                in_table = True
                header_checked = False
            continue

        m = ROW_ID_RE.match(s)
        if not m:
            # таблица с ID, но строка не требование (глоссарий, C-01, T-01…) — пропускаем
            continue
        rid = m.group(1)
        if header is None:
            continue

        if not header_checked:
            header_checked = True
            tables_with_reqs += 1
            for key, label in REQUIRED_COLS.items():
                if key not in header:
                    errors.append(f"{path}:{header_line}: в таблице требований нет колонки «{label}»")

        # уникальность
        base = ID_RE.match(rid).group(1) if ID_RE.match(rid) else rid
        key_id = rid
        if key_id in seen:
            errors.append(f"{path}:{n}: дублируется ID {rid} (первое вхождение строка {seen[key_id]})")
        else:
            seen[key_id] = n

        def cell(k):
            i = header.get(k)
            return cells[i] if i is not None and i < len(cells) else None

        req = cell("req") or ""
        prio = cell("prio")
        src = cell("src")
        ver = cell("ver")
        is_na = bool(NA_RE.search(req))

        if "req" in header and not req:
            errors.append(f"{path}:{n}: {rid}: пустой текст требования")
        if "prio" in header:
            if not prio:
                errors.append(f"{path}:{n}: {rid}: не указан приоритет (Must/Should/Could/Won't)")
            elif prio.lower() not in PRIORITIES:
                errors.append(f"{path}:{n}: {rid}: приоритет «{prio}» не из Must/Should/Could/Won't")
        if "src" in header and (not src or src in ("—", "-")):
            errors.append(f"{path}:{n}: {rid}: не указан источник")
        if "ver" in header:
            if not ver or ver in ("—", "-"):
                if not (is_na or (prio and prio.lower().startswith("won"))):
                    errors.append(f"{path}:{n}: {rid}: не указан метод верификации (test/inspection/demo/analysis)")
            else:
                methods = [v.strip().lower() for v in re.split(r"[,/;]", ver)]
                bad = [v for v in methods if v and v not in VERIFICATION]
                if bad:
                    errors.append(f"{path}:{n}: {rid}: метод верификации «{', '.join(bad)}» не из test/inspection/demo/analysis")

        # неоднозначность: только в тексте требования (не в обосновании/источнике)
        if not is_na:
            for am in AMBIGUOUS_RE.finditer(req):
                if not NUMBER_RE.search(req):
                    errors.append(f"{path}:{n}: {rid}: слово неоднозначности «{am.group(0)}» без числа в требовании")
                    break

        # TBD в любой ячейке строки
        if TBD_RE.search(line):
            errors.append(f"{path}:{n}: {rid}: содержит TBD/TODO/заглушку")

    # ID, встречающиеся в тексте, но с неверным форматом (FR-1, FR-0001)
    for n, line in enumerate(lines, 1):
        for bad in re.findall(r"\|\s*(N?FR-\d{1,2}|N?FR-\d{4,})\s*\|", line):
            errors.append(f"{path}:{n}: ID «{bad}» не соответствует формату FR-NNN/NFR-NNN")

    if tables_with_reqs == 0:
        errors.append(f"{path}:0: не найдено ни одной таблицы требований со строками FR-NNN/NFR-NNN")

    for e in errors:
        print(e)
    if errors:
        print(f"Ошибок: {len(errors)}")
        return 1
    print(f"OK: {len(seen)} требований, замечаний нет")
    return 0


if __name__ == "__main__":
    sys.exit(main())
