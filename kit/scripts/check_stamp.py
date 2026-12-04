#!/usr/bin/env python3
"""check_stamp.py — отметка зелёного check.sh, чтобы хук коммита не повторял ту же проверку.

  python3 scripts/check_stamp.py fingerprint                    # отпечаток рабочей копии (печатает)
  python3 scripts/check_stamp.py record --mode fast --target T --fp FP   # после зелёного check.sh
  python3 scripts/check_stamp.py match --target T               # exit 0 — коммит можно не проверять повторно
  python3 scripts/check_stamp.py clear                          # check.sh красный — отметка снимается
  python3 scripts/check_stamp.py touches                        # «yes»/«no» — коммит затрагивает BUILD_PATHS
  python3 scripts/check_stamp.py merge-clean                    # exit 0 — слияние без конфликтов, сборка не нужна

Отпечаток — sha256 списка `git ls-files -s` (режим, хеш содержимого, стадия, путь) по файлам, входящим в сборку и
проверку (BUILD_PATHS). Рабочая копия считается через временный индекс: копия индекса + `git add -A` — туда
попадают изменённые и новые неигнорируемые файлы; настоящий индекс не трогается.

check.sh снимает отпечаток рабочей копии в начале, а в конце пишет отметку, только если отпечаток не изменился
за время прогона (агент не правил файлы, пока шла сборка). Хук пропускает check, только если совпадают все три:
отметка == отпечаток индекса (то, что уйдёт в коммит) == отпечаток рабочей копии (`commit -a`, `commit <пути>`
тоже коммитят проверенное), режим fast или full, та же цель сборки, отметке не больше MAX_AGE_H часов.
Раздельные коммиты test→feat: после зелёного --fast на полном дереве агент коммитит сначала
тесты, потом код — индекс первого коммита лишь часть проверенного дерева. Такой коммит тоже не проверяется повторно,
если (а) отпечаток рабочей копии == отметка (на диске ровно проверенное дерево) и (б) для каждого пути из BUILD_PATHS
в индексе или HEAD состояние в индексе (режим, хеш, стадия; отсутствие пути — тоже состояние) равно либо строке
`git ls-files -s` из отметки, либо HEAD — то есть коммит переносит в историю только проверенные версии файлов, а
остальные оставляет как были. Для этого отметка хранит листинг `ls-files -s` (поле `listing`). Старая отметка без
листинга — прежнее правило: индекс == рабочая копия == отметка.
Файлы *.md внутри tests/ (реестр фикстур tests/fixtures/INDEX.md и т. п.) — не вход сборки, в отпечаток не входят.
Список BUILD_PATHS настраивается файлом .claude/skills/stack-profile/build_paths.txt (по пути или pathspec git в
строке, `#` — комментарий); без файла — DEFAULT_BUILD_PATHS. BUILD_PATHS — единый источник и для хука:
`touches` отвечает, есть ли в коммите (индекс + рабочая копия против HEAD) что-то из сборки.

Коммит слияния (`git merge --no-commit` → `git commit`) — `merge-clean` разрешает пропуск, только
если (1) MERGE_HEAD один и `git merge-tree --write-tree HEAD MERGE_HEAD` слил без конфликтов по BUILD_PATHS
(exit 0; при exit 1 — конфликтные пути только вне BUILD_PATHS, например docs/*),
(2) дерево индекса (`git write-tree`) по BUILD_PATHS совпадает с этим деревом — ни ручного разрешения конфликта в
коде, ни посторонних файлов в индексе, (3) рабочая копия по BUILD_PATHS совпадает с индексом. Код обеих сторон
уже прошёл check.sh --fast у автора и прогон runner. Конфликты в docs/* (вне BUILD_PATHS) пропуску не мешают.
Отметка — в git-dir worktree (`git rev-parse --git-path`): у каждого worktree своя, run_clean её не видит.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

# Всё, от чего зависит результат check.sh: код, тесты, манифесты, конфиги линтеров, сам check.sh.
# Профиль стека уточняет список в BUILD_PATHS_FILE (одна строка — путь или pathspec git).
DEFAULT_BUILD_PATHS = ["src", "tests", ".claude/skills/stack-profile/scripts",
                       ":(exclude)tests/reports",          # логи прогонов runner — не вход сборки
                       ":(exclude,glob)tests/**/*.md"]     # описания фикстур и т. п. — не код
BUILD_PATHS_FILE = ".claude/skills/stack-profile/build_paths.txt"


def load_build_paths() -> list[str]:
    """BUILD_PATHS из файла профиля стека (относительно корня репозитория/cwd), иначе — по умолчанию."""
    f = Path.cwd() / BUILD_PATHS_FILE
    if f.is_file():
        items = [ln.strip() for ln in f.read_text(encoding="utf-8").splitlines()]
        items = [x for x in items if x and not x.startswith("#")]
        if items:
            return items
    return list(DEFAULT_BUILD_PATHS)


BUILD_PATHS = load_build_paths()
OK_MODES = {"fast", "full"}   # режим «по задаче» гоняет не все модульные тесты — хуку (--fast) не замена
MAX_AGE_H = 24                # базы уязвимостей зависимостей меняются со временем
STAMP = "check-stamp.json"


def git(*args: str, env: dict | None = None, check: bool = True) -> str:
    p = subprocess.run(["git", *args], capture_output=True, env=env)
    if check and p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {p.stderr.decode(errors='replace').strip()}")
    return p.stdout.decode("utf-8", errors="replace")


def stamp_path() -> Path:
    return Path(git("rev-parse", "--path-format=absolute", "--git-path", STAMP).strip())


def digest(listing: str) -> str:
    return hashlib.sha256(listing.encode("utf-8")).hexdigest()


def index_listing() -> str:
    """Листинг индекса — того, что войдёт в коммит."""
    return git("ls-files", "-s", "--", *BUILD_PATHS)


def index_fp() -> str:
    return digest(index_listing())


def worktree_listing() -> str:
    """Листинг рабочей копии: копия индекса + `git add -A` во временном индексе."""
    idx = Path(git("rev-parse", "--path-format=absolute", "--git-path", "index").strip())
    tmpdir = Path(tempfile.mkdtemp(prefix="check-stamp-"))
    try:
        tmp = tmpdir / "index"
        if idx.is_file():
            shutil.copy2(idx, tmp)
        env = dict(os.environ, GIT_INDEX_FILE=str(tmp))
        git("add", "-A", env=env)
        return git("ls-files", "-s", "--", *BUILD_PATHS, env=env)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def worktree_fp() -> str:
    return digest(worktree_listing())


def head_listing() -> str:
    """Листинг HEAD тем же форматом (`read-tree` во временный индекс); до первого коммита — пусто."""
    if subprocess.run(["git", "rev-parse", "-q", "--verify", "HEAD^{commit}"], capture_output=True).returncode:
        return ""
    tmpdir = Path(tempfile.mkdtemp(prefix="check-stamp-"))
    try:
        env = dict(os.environ, GIT_INDEX_FILE=str(tmpdir / "index"))
        git("read-tree", "HEAD", env=env)
        return git("ls-files", "-s", "--", *BUILD_PATHS, env=env)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def by_path(listing: str) -> dict[str, list[str]]:
    """путь → строки `ls-files -s` (несколько — при конфликте стадий)."""
    out: dict[str, list[str]] = {}
    for line in listing.splitlines():
        if "\t" in line:
            out.setdefault(line.split("\t", 1)[1], []).append(line)
    return out


def index_subset_of_checked(stamp_listing: str) -> str | None:
    """None — каждый путь индекса либо как в отметке, либо как в HEAD; иначе — первый непроверенный путь."""
    idx, chk, head = by_path(index_listing()), by_path(stamp_listing), by_path(head_listing())
    for path in sorted(set(idx) | set(head)):
        state = idx.get(path)
        if state != chk.get(path) and state != head.get(path):
            return path
    return None


def cmd_fingerprint(_args) -> int:
    print(worktree_fp())
    return 0


def cmd_record(args) -> int:
    if args.mode not in OK_MODES:
        return 0
    now = worktree_listing()
    if args.fp and args.fp != digest(now):
        print("check-stamp: файлы менялись во время прогона — отметка не записана")
        clear()
        return 0
    data = {"fp": digest(now), "listing": now, "mode": args.mode, "target": args.target, "time": time.time(),
            "root": os.getcwd()}
    p = stamp_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".part")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(tmp, p)
    return 0


def clear() -> None:
    try:
        stamp_path().unlink(missing_ok=True)
    except (OSError, RuntimeError):
        pass


def cmd_clear(_args) -> int:
    clear()
    return 0


def cmd_match(args) -> int:
    """exit 0 — дерево коммита уже проверено зелёным check.sh; 1 — проверять (причина в stdout)."""
    try:
        data = json.loads(stamp_path().read_text(encoding="utf-8"))
    except (OSError, ValueError, RuntimeError):
        print("check-stamp: отметки зелёного прогона нет")
        return 1
    if data.get("mode") not in OK_MODES:
        print(f"check-stamp: отметка режима {data.get('mode')} — не замена --fast")
        return 1
    if data.get("target") != args.target:
        print(f"check-stamp: отметка для цели {data.get('target')}, нужна {args.target}")
        return 1
    if time.time() - float(data.get("time", 0)) > MAX_AGE_H * 3600:
        print(f"check-stamp: отметке больше {MAX_AGE_H} ч")
        return 1
    if worktree_fp() != data.get("fp"):
        print("check-stamp: рабочая копия отличается от проверенного дерева")
        return 1
    listing = data.get("listing")
    if isinstance(listing, str) and digest(listing) == data.get("fp"):
        # коммит части проверенного дерева (test→feat) — проверенные версии или как в HEAD
        bad = index_subset_of_checked(listing)
        if bad is not None:
            print(f"check-stamp: {bad} в индексе не совпадает ни с проверенным деревом, ни с HEAD")
            return 1
    elif index_fp() != data.get("fp"):   # старая отметка без листинга — прежнее правило
        print("check-stamp: индекс коммита отличается от проверенного дерева")
        return 1
    print(f"check-stamp: дерево коммита проверено check.sh --{data['mode']} — повтор не нужен")
    return 0


EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


def cmd_touches(_args) -> int:
    """Печатает «yes», если индекс или рабочая копия меняют BUILD_PATHS относительно HEAD, иначе «no»."""
    has_head = subprocess.run(["git", "rev-parse", "-q", "--verify", "HEAD^{commit}"],
                              capture_output=True).returncode == 0
    changed = git("diff", "--name-only", "HEAD" if has_head else EMPTY_TREE, "--", *BUILD_PATHS).strip()
    changed += git("diff", "--name-only", "--cached", "HEAD" if has_head else EMPTY_TREE, "--", *BUILD_PATHS).strip()
    changed += git("ls-files", "--others", "--exclude-standard", "--", *BUILD_PATHS).strip()
    print("yes" if changed else "no")
    return 0


def cmd_merge_clean(_args) -> int:
    """exit 0 — коммит слияния без конфликтов и без посторонних правок по BUILD_PATHS; 1 — собирать."""
    mh = Path(git("rev-parse", "--path-format=absolute", "--git-path", "MERGE_HEAD").strip())
    heads = mh.read_text(encoding="utf-8").split() if mh.is_file() else []
    if len(heads) != 1:
        print("check-stamp: не слияние двух веток")
        return 1
    p = subprocess.run(["git", "merge-tree", "--write-tree", "--name-only", "-z", "HEAD", heads[0]],
                       capture_output=True)
    if p.returncode not in (0, 1):
        print("check-stamp: git merge-tree не сработал")
        return 1
    parts = p.stdout.split(b"\0\0", 1)[0].split(b"\0")
    merged = parts[0].decode()
    conflicted = {x.decode("utf-8", errors="replace") for x in parts[1:] if x}
    if p.returncode == 1:
        # конфликт только в документах (вне BUILD_PATHS) не мешает; конфликт в коде — разрешён вручную, собирать
        build = set()
        for tree in (merged, "HEAD", heads[0]):
            build |= set(git("diff", "--name-only", "--no-renames", EMPTY_TREE, tree, "--", *BUILD_PATHS).split("\n"))
        hit = sorted(conflicted & build)
        if hit or not conflicted:
            print(f"check-stamp: конфликт слияния в коде ({', '.join(hit) or '?'}) — разрешённое вручную собирается")
            return 1
    w = subprocess.run(["git", "write-tree"], capture_output=True)
    if w.returncode != 0:
        print("check-stamp: в индексе неразрешённые конфликты")
        return 1
    index_tree = w.stdout.decode().strip()
    if subprocess.run(["git", "diff", "--quiet", merged, index_tree, "--", *BUILD_PATHS]).returncode != 0:
        print("check-stamp: индекс по коду отличается от автоматического слияния")
        return 1
    if worktree_listing() != index_listing():
        print("check-stamp: рабочая копия по коду отличается от индекса")
        return 1
    print("check-stamp: чистое слияние проверенных веток — сборка не нужна")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="op", required=True)
    sub.add_parser("fingerprint").set_defaults(fn=cmd_fingerprint)
    r = sub.add_parser("record")
    r.add_argument("--mode", required=True)
    r.add_argument("--target", default="default")
    r.add_argument("--fp", default="", help="отпечаток рабочей копии в начале прогона")
    r.set_defaults(fn=cmd_record)
    m = sub.add_parser("match")
    m.add_argument("--target", default="default")
    m.set_defaults(fn=cmd_match)
    sub.add_parser("clear").set_defaults(fn=cmd_clear)
    sub.add_parser("touches").set_defaults(fn=cmd_touches)
    sub.add_parser("merge-clean").set_defaults(fn=cmd_merge_clean)
    args = ap.parse_args()
    try:
        return args.fn(args)
    except RuntimeError as e:   # вне git, битый индекс — никогда не «пропустить проверку» (touches не печатает «no»)
        print(f"check-stamp: {e}")
        return 1 if args.op in ("match", "merge-clean", "touches") else 0


if __name__ == "__main__":
    sys.exit(main())
