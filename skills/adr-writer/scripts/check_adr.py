#!/usr/bin/env python3
"""Проверка ADR по MADR-структуре.

Использование: check_adr.py <ADR-файл | каталог docs/decisions>
Проверяет:
  - заголовок `# ADR-NNN: ...`;
  - таблица метаданных со статусом из {proposed, accepted, deprecated, superseded};
  - обязательные разделы в порядке MADR;
  - «Рассмотренные варианты» — ≥ 3 пунктов; «Отвергнутые варианты» — ≥ 2 подразделов `### Вариант`;
  - «Последствия» содержит «### Положительные» и «### Отрицательные»;
  - «Условие пересмотра» непустое и содержит число/дату/конкретный факт (цифру или ID);
  - фразы-блокеры («обычно берут», «для таких задач», «стандартный выбор» …).
Вывод: file:line: message; exit 1 при ошибках, иначе 0.
"""
import os
import re
import sys

SECTIONS = [
    "## Контекст и проблема",
    "## Факторы решения",
    "## Рассмотренные варианты",
    "## Решение",
    "## Последствия",
    "## Отвергнутые варианты",
    "## Условие пересмотра",
]
STATUSES = {"proposed", "accepted", "deprecated", "superseded"}
BLOCKERS = [
    "обычно берут", "обычно используют", "стандартный выбор", "стандартный стек", "индустриальный стандарт",
    "де-факто стандарт", "общепринято", "для таких задач", "для подобных задач", "классический вариант",
    "проверенное решение", "все используют", "популярный выбор", "золотой стандарт",
]


def section_body(lines, header):
    """Возвращает (start_line, [строки]) тела раздела до следующего `## `."""
    start = None
    for i, l in enumerate(lines):
        if l.strip() == header:
            start = i
            break
    if start is None:
        return None, []
    body = []
    for l in lines[start + 1:]:
        if l.startswith("## "):
            break
        body.append(l)
    return start + 1, body


def check_file(path):
    errors = []
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError as e:
        return [f"{path}:0: cannot read: {e}"]

    if not lines or not re.match(r"^# ADR-\d{3}: \S", lines[0]):
        errors.append(f"{path}:1: первая строка должна быть `# ADR-NNN: <решение>`")

    # статус
    status_line = None
    for i, l in enumerate(lines, 1):
        m = re.match(r"^\|\s*Статус\s*\|\s*(.+?)\s*\|", l)
        if m:
            status_line = i
            status = m.group(1).split()[0].lower()
            if status not in STATUSES:
                errors.append(f"{path}:{i}: статус «{status}» не из {sorted(STATUSES)}")
            break
    if status_line is None:
        errors.append(f"{path}:0: нет строки `| Статус | ... |` в таблице метаданных")

    # разделы и порядок
    positions = []
    for s in SECTIONS:
        idx = next((i for i, l in enumerate(lines) if l.strip() == s), None)
        if idx is None:
            errors.append(f"{path}:0: отсутствует раздел «{s}»")
        else:
            positions.append((idx, s))
    if [p[1] for p in positions] != [s for s in SECTIONS if s in [p[1] for p in positions]]:
        errors.append(f"{path}:0: разделы идут не в порядке MADR")

    # рассмотренные варианты ≥ 3
    st, body = section_body(lines, "## Рассмотренные варианты")
    if st is not None:
        n = sum(1 for l in body if re.match(r"^\s*\d+\.\s+\S", l))
        if n < 3:
            errors.append(f"{path}:{st}: «Рассмотренные варианты» — {n} пунктов, нужно ≥ 3 (принятый + ≥ 2 отвергнутых)")

    # отвергнутые ≥ 2 с непустым обоснованием
    st, body = section_body(lines, "## Отвергнутые варианты")
    if st is not None:
        subs = [i for i, l in enumerate(body) if re.match(r"^### Вариант \d+", l)]
        if len(subs) < 2:
            errors.append(f"{path}:{st}: «Отвергнутые варианты» — {len(subs)} подразделов `### Вариант N`, нужно ≥ 2")
        for k, si in enumerate(subs):
            end = subs[k + 1] if k + 1 < len(subs) else len(body)
            text = " ".join(x.strip() for x in body[si + 1:end]).strip()
            if len(text) < 40:
                errors.append(f"{path}:{st + si + 1}: причина отказа для «{body[si].strip()}» пустая или короче 40 символов")

    # последствия
    st, body = section_body(lines, "## Последствия")
    if st is not None:
        txt = "\n".join(body)
        for sub in ("### Положительные", "### Отрицательные"):
            if sub not in txt:
                errors.append(f"{path}:{st}: в «Последствия» нет подраздела «{sub}»")
            else:
                part = txt.split(sub, 1)[1].split("###", 1)[0]
                if not re.search(r"^\s*[-*]\s+\S", part, re.M):
                    errors.append(f"{path}:{st}: «{sub}» без ни одного пункта")

    # условие пересмотра
    st, body = section_body(lines, "## Условие пересмотра")
    if st is not None:
        text = " ".join(x.strip() for x in body).strip()
        if len(text) < 20:
            errors.append(f"{path}:{st}: условие пересмотра пустое")
        elif not re.search(r"\d|\b(FR|NFR|ADR|CR)-\d+", text):
            errors.append(f"{path}:{st}: условие пересмотра не измеримо — нет числа, даты или ID требования")

    # блокеры
    for i, l in enumerate(lines, 1):
        low = l.lower()
        for b in BLOCKERS:
            if b in low:
                errors.append(f"{path}:{i}: фраза-блокер «{b}» — замени на утверждение с числом и источником")
    return errors


def main():
    if len(sys.argv) != 2:
        print("usage: check_adr.py <ADR.md | dir>")
        return 2
    target = sys.argv[1]
    files = []
    if os.path.isdir(target):
        for n in sorted(os.listdir(target)):
            if n.startswith("ADR-") and n.endswith(".md"):
                files.append(os.path.join(target, n))
    else:
        files = [target]
    errors = []
    for f in files:
        errors += check_file(f)
    for e in errors:
        print(e)
    if errors:
        print(f"{len(errors)} problem(s)")
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
