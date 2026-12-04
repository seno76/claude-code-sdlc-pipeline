#!/usr/bin/env python3
"""Тесты задачи для режима «по задаче» в check.sh: только тесты самой задачи, весь набор — полным аудитом блока.

  python3 scripts/test_scope.py            # файлы тестов задачи (пути от корня), по одному на строку (может быть пусто)
  python3 scripts/test_scope.py --unit     # фильтр имён тестов: префикс tNNN_ задачи ветки (пусто — задачи нет)
  python3 scripts/test_scope.py --explain  # + причина выбора каждого файла (stderr)

Правило: задача проверяется только своими тестами; все тесты проекта — только полным аудитом после блока
закрытых задач (скилл full-test-audit, check.sh --full). Регрессии чужих мест ловит аудит.
Выбор:
  файлы в TEST_DIRS с тестами tNNN_ задачи ветки (feat/T-NNN…)  → эти файлы
  файлы тестов, изменённые веткой (тест правили в рамках задачи)  → эти файлы
  модульные тесты рядом с кодом                                   → только по фильтру --unit (tNNN_)
Каталоги и расширения тестов настраиваются: PIPELINE_TEST_DIRS (через запятую, по умолчанию tests,test,spec) и
PIPELINE_TEST_EXTS (по умолчанию — расширения популярных языков). check.sh профиля стека сам решает, как передать
выбранные файлы и фильтр своему тест-раннеру.
Изменения ветки = коммиты от merge-base с main/master + незакоммиченные + новые файлы в каталогах тестов.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True).stdout.strip() or ".")


def _list(var: str, default: str) -> list[str]:
    return [x.strip().strip("/") for x in (os.environ.get(var) or default).split(",") if x.strip()]


TEST_DIRS = _list("PIPELINE_TEST_DIRS", "tests,test,spec")
TEST_EXTS = {"." + e.lstrip(".") for e in _list(
    "PIPELINE_TEST_EXTS", "py,js,mjs,cjs,ts,tsx,jsx,go,rs,java,kt,kts,cs,rb,php,swift,scala,ex,exs,c,cc,cpp,dart")}


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace").stdout.strip()


def task_prefix() -> str:
    m = re.search(r"T-(\d{3})", git("rev-parse", "--abbrev-ref", "HEAD"))
    return f"t{m[1]}_" if m else ""


def changed_files(*paths: str) -> set[str]:
    base = ""
    for b in ("main", "master"):
        if git("rev-parse", "--verify", "--quiet", b):
            base = git("merge-base", "HEAD", b)
            break
    files = set()
    if base and base != git("rev-parse", "HEAD"):
        files |= set(git("diff", "--name-only", base, "--", *paths).splitlines())
    files |= set(git("diff", "--name-only", "HEAD", "--", *paths).splitlines())
    files |= set(git("ls-files", "--others", "--exclude-standard", "--", *paths).splitlines())
    return {f for f in files if f}


def test_files() -> list[str]:
    out = []
    for d in TEST_DIRS:
        base = ROOT / d
        if base.is_dir():
            out += [p.relative_to(ROOT).as_posix() for p in base.rglob("*") if p.is_file() and p.suffix in TEST_EXTS]
    return sorted(out)


def select() -> tuple[list[str], list[str]]:
    files = test_files()
    why, picked = [], set()
    prefix = task_prefix()
    if prefix:
        name_re = re.compile(rf"\b{prefix}\w*", re.I)
        for f in files:
            if name_re.search((ROOT / f).read_text(encoding="utf-8", errors="replace")):
                picked.add(f); why.append(f"{f}: тесты задачи ({prefix}*)")
    for f in sorted(changed_files(*[d for d in TEST_DIRS if (ROOT / d).is_dir()]) & set(files)) if files else []:
        if f not in picked:
            picked.add(f); why.append(f"{f}: изменён веткой")
    return sorted(picked), why


def main() -> int:
    if "--unit" in sys.argv:
        print(task_prefix())
        return 0
    sel, why = select()
    if "--explain" in sys.argv:
        for w in why:
            print(f"scope: {w}", file=sys.stderr)
    print("\n".join(sel))
    return 0


if __name__ == "__main__":
    sys.exit(main())
