#!/usr/bin/env python3
"""Согласованность эпиков и историй.

Использование: check_epics.py <docs/02-epics> <docs/02-stories>
Каждая действующая история (status не superseded) входит ровно в один эпик: её поле `epic`
совпадает с эпиком, в списке `stories` которого она стоит. Эпик ссылается только на существующие истории,
id эпика совпадает с именем файла. Вывод: file:line: message; exit 1 при ошибках, иначе 0.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

EPIC_RE = re.compile(r"^EP-\d{2,}$")
STORY_RE = re.compile(r"US-\d{3,}")


def frontmatter(path: Path) -> dict[str, tuple[str, int]]:
    """Ключи frontmatter → (значение, строка). Блочный список `- X` склеивается в «[X, Y]»."""
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    out: dict[str, tuple[str, int]] = {}
    if not lines or lines[0].strip() != "---":
        return out
    key = None
    for i, line in enumerate(lines[1:], start=2):
        if line.strip() == "---":
            break
        m = re.match(r"^([a-z_]+):\s*(.*)$", line)
        if m:
            key = m.group(1)
            out[key] = (m.group(2).strip(), i)
        elif key and re.match(r"^\s+-\s+\S", line):
            val, ln = out[key]
            out[key] = ((val + " " + line.strip()[1:].strip()).strip(), ln)
    return out


def check(epics_dir: Path, stories_dir: Path) -> list[str]:
    errors: list[str] = []
    stories = {}
    for p in sorted(stories_dir.glob("US-*.md")):
        fm = frontmatter(p)
        sid = fm.get("id", (p.stem.split("_")[0], 1))[0]
        stories[sid] = (p, fm)
    owners: dict[str, list[str]] = {}
    for p in sorted(epics_dir.glob("EP-*.md")):
        fm = frontmatter(p)
        eid, eln = fm.get("id", ("", 1))
        if not EPIC_RE.match(eid):
            errors.append(f"{p}:{eln}: id «{eid}» не вида EP-NN")
            continue
        if not p.name.startswith(eid):
            errors.append(f"{p}:{eln}: имя файла не начинается с id {eid}")
        listed, sln = fm.get("stories", ("", 1))
        ids = STORY_RE.findall(listed)
        if not ids:
            errors.append(f"{p}:{sln}: в эпике нет историй (`stories: [US-NNN, …]`)")
        for sid in ids:
            if sid not in stories:
                errors.append(f"{p}:{sln}: история {sid} не найдена в {stories_dir}")
            owners.setdefault(sid, []).append(eid)
    for sid, (p, fm) in stories.items():
        if fm.get("status", ("", 1))[0] == "superseded":
            continue
        eps = owners.get(sid, [])
        own, ln = fm.get("epic", ("", 1))
        if len(eps) == 0:
            errors.append(f"{p}:{ln}: история не входит ни в один эпик")
        elif len(eps) > 1:
            errors.append(f"{p}:{ln}: история входит в несколько эпиков: {', '.join(eps)} — нужен ровно один")
        if not own:
            errors.append(f"{p}:1: нет поля `epic: EP-NN`")
        elif len(eps) == 1 and own != eps[0]:
            errors.append(f"{p}:{ln}: epic «{own}», а история перечислена в {eps[0]}")
    return errors


def main() -> int:
    if len(sys.argv) != 3:
        print("usage: check_epics.py <docs/02-epics> <docs/02-stories>")
        return 2
    ep, st = Path(sys.argv[1]), Path(sys.argv[2])
    if not ep.is_dir():
        print(f"OK: {ep} нет — проверка эпиков не применяется")
        return 0
    errors = check(ep, st)
    for e in errors:
        print(e)
    if errors:
        print(f"{len(errors)} problem(s)")
        return 1
    print(f"OK: эпики и истории согласованы ({len(list(ep.glob('EP-*.md')))} эпиков)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
