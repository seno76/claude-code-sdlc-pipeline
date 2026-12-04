#!/usr/bin/env python3
"""Проверка записки передачи (handoff).

Использование:
    check_handoff.py <файл записки.md> [<ещё файлы>…]

Правила:
  * ≤ 20 непустых строк (включая заголовок и заголовки разделов);
  * заголовок первой строкой: `# Handoff: <from> → <to> | <T-NNN | stage N> | YYYY-MM-DD`;
  * ровно пять разделов `## Сделано`, `## Не сделано`, `## Открытые вопросы`,
    `## Проверить следующему`, `## Валидация` в этом порядке;
  * в «Сделано» ≥ 1 строка и каждая содержит ссылку: путь с `/` или `.md`, SHA (7+ hex), `PR #N`, `T-NNN`, `ADR/CR/F-NNN`;
  * «Проверить следующему» непуст и не состоит из `—` / «всё проверено»;
  * «Валидация» содержит `validate_artifact.py`;
  * нет блоков ``` (вложенные логи/диффы).
Печатает `file:line: message`; exit 1 при ошибках, exit 0 иначе.
"""
import re
import sys
from pathlib import Path

SECTIONS = ["## Сделано", "## Не сделано", "## Открытые вопросы", "## Проверить следующему", "## Валидация"]
TITLE = re.compile(r"^# Handoff: \S.* → \S.* \| (T-\d{3}|stage \d) \| \d{4}-\d{2}-\d{2}\s*$")
LINK = re.compile(r"(\S+/\S+|\S+\.(md|py|go|ts|yaml|yml|csv|json)\b|\b[0-9a-f]{7,40}\b|PR #\d+|\b(T|ADR|CR|F|US|FR|NFR|R)-\d{3}\b)")
EMPTY_CHECK = re.compile(r"^(—|-|\s*|.*вс[её] проверено.*|.*можно мержить.*)$", re.IGNORECASE)
MAX_LINES = 20


def check(path: Path):
    errors = 0
    lines = path.read_text(encoding="utf-8").splitlines()
    nonempty = [(i, l) for i, l in enumerate(lines, 1) if l.strip()]
    if len(nonempty) > MAX_LINES:
        print(f"{path}:{nonempty[MAX_LINES][0]}: {len(nonempty)} непустых строк, лимит {MAX_LINES}")
        errors += 1
    if not nonempty or not TITLE.match(nonempty[0][1]):
        print(f"{path}:1: первая строка должна быть `# Handoff: <from> → <to> | <T-NNN | stage N> | YYYY-MM-DD`")
        errors += 1
    for i, l in nonempty:
        if l.strip().startswith("```"):
            print(f"{path}:{i}: вложенный блок кода/лога — только ссылки на файлы и строки")
            errors += 1
            break

    # разбор разделов
    found = []
    body = {}
    cur = None
    for i, l in nonempty:
        if l.startswith("## "):
            cur = l.strip()
            found.append((i, cur))
            body[cur] = []
        elif cur:
            body[cur].append((i, l.strip()))
    names = [n for _, n in found]
    if names != SECTIONS:
        print(f"{path}:{found[0][0] if found else 1}: разделы должны быть ровно {SECTIONS}, найдено {names}")
        errors += 1
        return errors

    done = [l for _, l in body["## Сделано"] if l not in ("—", "-")]
    if not done:
        print(f"{path}:{found[0][0]}: «Сделано» пусто")
        errors += 1
    for i, l in body["## Сделано"]:
        if l not in ("—", "-") and not LINK.search(l):
            print(f"{path}:{i}: строка «Сделано» без ссылки на артефакт/коммит/PR/ID: {l!r}")
            errors += 1

    chk = body["## Проверить следующему"]
    if not chk or all(EMPTY_CHECK.match(l) for _, l in chk):
        print(f"{path}:{found[3][0]}: «Проверить следующему» пуст или формален — укажи файл/раздел и что подозрительно")
        errors += 1

    val = body["## Валидация"]
    if not any("validate_artifact.py" in l for _, l in val):
        print(f"{path}:{found[4][0]}: «Валидация» должна содержать результат validate_artifact.py")
        errors += 1
    return errors


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    total = 0
    for a in argv[1:]:
        p = Path(a)
        if not p.is_file():
            print(f"{p}:0: файл не найден")
            total += 1
            continue
        total += check(p)
    print(f"\nОшибок: {total}")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
