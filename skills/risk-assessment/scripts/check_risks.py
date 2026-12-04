#!/usr/bin/env python3
"""Проверка реестра рисков docs/risks.md.

Использование: check_risks.py <путь к risks.md>
Проверяет:
  - в таблице реестра >= 5 строк с ID вида R-NNN;
  - у каждой строки вероятность (В) и влияние (Вл) — целые 1..5;
  - балл = В × Вл (если столбец присутствует);
  - ответ — одно из: избежать | снизить | принять | передать;
  - непустые владелец, триггер, статус (если такие столбцы есть);
  - ID уникальны.
Печатает file:line: message; exit 1 при ошибках, exit 0 иначе.
"""
import re
import sys

ALLOWED_RESPONSES = {"избежать", "снизить", "принять", "передать"}
ALLOWED_STATUS = {"open", "mitigating", "closed", "occurred"}
ID_RE = re.compile(r"^R-\d{3}$")
MIN_ROWS = 5

# Варианты заголовков столбцов -> каноническое имя
HEADER_ALIASES = {
    "id": "id",
    "риск": "risk",
    "в": "prob", "вероятность": "prob", "p": "prob",
    "вл": "impact", "влияние": "impact", "i": "impact",
    "балл": "score", "score": "score",
    "ответ": "response",
    "владелец": "owner",
    "триггер": "trigger",
    "статус": "status",
}


def split_row(line):
    cells = line.strip().strip("|").split("|")
    return [c.strip() for c in cells]


def is_separator(line):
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
    rows = 0
    seen_ids = {}
    header = None
    in_table = False

    for n, line in enumerate(lines, 1):
        if not line.strip().startswith("|"):
            in_table = False
            header = None
            continue
        if is_separator(line):
            continue
        cells = split_row(line)
        if not in_table:
            # потенциальная шапка таблицы
            lowered = [c.lower() for c in cells]
            if "id" in lowered and any(c in ("в", "вероятность") for c in lowered):
                header = {}
                for idx, c in enumerate(lowered):
                    canon = HEADER_ALIASES.get(c)
                    if canon:
                        header[canon] = idx
                in_table = True
            continue
        # строка данных реестра
        if header is None:
            continue
        rid = cells[header["id"]] if header["id"] < len(cells) else ""
        if not ID_RE.match(rid):
            errors.append(f"{path}:{n}: ID «{rid}» не соответствует формату R-NNN")
            continue
        rows += 1
        if rid in seen_ids:
            errors.append(f"{path}:{n}: дублируется ID {rid} (первое вхождение строка {seen_ids[rid]})")
        seen_ids[rid] = n

        def cell(name):
            idx = header.get(name)
            if idx is None or idx >= len(cells):
                return None
            return cells[idx]

        prob = cell("prob")
        impact = cell("impact")
        pi = []
        for label, val in (("вероятность", prob), ("влияние", impact)):
            if val is None or val == "":
                errors.append(f"{path}:{n}: {rid}: не указано поле «{label}»")
                pi.append(None)
                continue
            if not val.isdigit() or not 1 <= int(val) <= 5:
                errors.append(f"{path}:{n}: {rid}: {label} «{val}» должна быть целым числом 1–5")
                pi.append(None)
            else:
                pi.append(int(val))

        score = cell("score")
        if score is not None and None not in pi:
            if not score.isdigit() or int(score) != pi[0] * pi[1]:
                errors.append(f"{path}:{n}: {rid}: балл «{score}» ≠ В×Вл = {pi[0] * pi[1]}")

        resp = cell("response")
        if resp is None or resp == "":
            errors.append(f"{path}:{n}: {rid}: не указан ответ (избежать/снизить/принять/передать)")
        elif resp.lower() not in ALLOWED_RESPONSES:
            errors.append(f"{path}:{n}: {rid}: ответ «{resp}» не из словаря избежать/снизить/принять/передать")

        for name, label in (("owner", "владелец"), ("trigger", "триггер")):
            v = cell(name)
            if v is not None and v in ("", "—", "-"):
                errors.append(f"{path}:{n}: {rid}: пустой {label}")

        st = cell("status")
        if st is not None and st and st.lower() not in ALLOWED_STATUS:
            errors.append(f"{path}:{n}: {rid}: статус «{st}» не из open/mitigating/closed/occurred")

    if rows == 0:
        errors.append(f"{path}:0: таблица реестра не найдена (нужна шапка с колонками ID, В, Вл, Ответ)")
    elif rows < MIN_ROWS:
        errors.append(f"{path}:0: в реестре {rows} рисков, требуется не менее {MIN_ROWS}")

    for e in errors:
        print(e)
    if errors:
        print(f"Ошибок: {len(errors)}")
        return 1
    print(f"OK: {rows} рисков, реестр корректен")
    return 0


if __name__ == "__main__":
    sys.exit(main())
