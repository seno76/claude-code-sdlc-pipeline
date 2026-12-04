#!/usr/bin/env python3
"""tmp_mark.py — пометка и уборка временных файлов агентов (stack-profile/references/temp-files.md).

  python3 scripts/tmp_mark.py new <путь> --task T-NNN --until test|task --purpose "зачем" [--regen "как пересоздать"] [--dir]
  python3 scripts/tmp_mark.py scan  [--task T-NNN] [--until test|task] [--root DIR]... [--system-temp]
  python3 scripts/tmp_mark.py clean --task T-NNN [--until test|task] [--root DIR]... [--system-temp] [--pipeline-tmp]
  python3 scripts/tmp_mark.py promote <путь> --to <куда>      # нужное дальше → постоянное место, пометка снимается
  python3 scripts/tmp_mark.py fixtures                        # реестр готовых данных: tests/fixtures + fixtures-cache

Пометка. В имени — суффикс .agtmp перед последним расширением (probe.agtmp.rs, run.agtmp.log, data.agtmp/).
Внутри — первая строка-маркер комментарием по типу файла: слово-маркер и поля
task=T-NNN until=test|task purpose="зачем" [regen="команда"]; JSON — ключ "_agent_tmp" со строкой тех же полей;
бинарные типы — только имя; каталог — файл с именем маркера внутри. Маркер ищется в первых 2 строках
(после shebang) и ключ — в первых 4 КБ; читаются только первые 4 КБ файла.

Классы данных: фикстуры (нужны больше чем одному тесту/задаче) НЕ помечаются — tests/fixtures/ (коммитятся) или
генератор в коде; кэш фикстур — <SCRATCH>/fixtures-cache/ с manifest.json (run_clean считает его кэшем);
одноразовое — помечается .agtmp. Перед созданием данных — `fixtures`: нет ли уже готовых.

Обход: .git, node_modules, __pycache__, target, .venv, .claude/worktrees (у каждого worktree свой корень),
<SCRATCH>/{tools,fixtures-cache,build,build-*}, junction и симлинки пропускаются. SCRATCH — рабочий каталог
конвейера (PIPELINE_SCRATCH_DIR, по умолчанию .pipeline-cache). Корни по умолчанию: верх git-репозитория текущего каталога и,
при --task, worktree задачи (по ветке feat/T-NNN из `git worktree list`; запасной путь .claude/worktrees/T-NNN)
и сам основной репозиторий.

Правило принадлежности задаче (--task T-NNN):
  * явный маркер task=T-NNN — где угодно в корнях;
  * только имя (.agtmp без маркера с task) — если лежит в worktree этой задачи (корень называется T-NNN или его
    ветка feat/T-NNN); в остальных корнях такие файлы задаче не приписываются (scan их показывает, clean не трогает);
  * системный TEMP (--system-temp, только верхний уровень, *.agtmp* и шаблоны PIPELINE_SYSTEM_TEMP_GLOBS через
    запятую — например, префикс временных каталогов тестов продукта): маркер task=T-NNN или T-NNN в имени
    (с учётом регистра и границ: myapp-test-12345-0 — не T-123). Без --task (run_clean) — все новые записи прогона;
    записи по шаблонам без until считаются until=test.
until без маркера: в системном TEMP — test, иначе — task. --until test берёт только test; --until task — test и task
(закрытие задачи); без --until — всё.

Закрытие задачи (clean --task, task_status.py --status done): удаляется ВСЁ помеченное задачей — и until=task, и
забытые until=test. Нужное дальше переносится `promote` ДО закрытия (на ревью). Нет purpose — не блокирует:
удаляется, в журнале «purpose: не указан», печатается предупреждение. Перед удалением — журнал
tests/reports/<T-NNN>-tmp-cleanup.log (путь, размер, until, purpose, regen). Отслеживаемый git файл не удаляется
(это нарушение — временное попало в коммит). --pipeline-tmp: удалить .pipeline-tmp worktree задачи.
Итог: «TMP-CLEAN: OK» (exit 0) или «TMP-CLEAN: FAIL <пути>» (exit 1) — только если удалить не удалось.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

TOKEN = "AGENT" + "-TMP"            # склейка: сам скрипт не должен выглядеть помеченным
JSON_KEY = "_agent_tmp"
SUFFIX = ".agtmp"
NAME_RE = re.compile(r"\.agtmp(?=\.|$)", re.I)
TASK_RE = re.compile(r"^T-\d{3,}$")
MARK_RE = re.compile(r"^\s*(?:﻿)?(?://|#|<!--|/\*|REM\b|rem\b|--)?\s*" + re.escape(TOKEN) + r"(?:\s+(?P<rest>.*))?$")
KV_RE = re.compile(r'(\w+)=("(?:[^"\\]|\\.)*"|\S+)')
JSON_RE = re.compile(r'"' + JSON_KEY + r'"\s*:\s*"((?:[^"\\]|\\.)*)"')
HEAD = 4096
PRUNE_NAMES = {".git", "node_modules", "__pycache__", "target", ".venv"}
SCRATCH = (os.environ.get("PIPELINE_SCRATCH_DIR") or ".pipeline-cache").strip("/")
PRUNE_REL = {".claude/worktrees", f"{SCRATCH}/tools", f"{SCRATCH}/fixtures-cache"}
SYSTEM_GLOBS = [g.strip().lower() for g in os.environ.get("PIPELINE_SYSTEM_TEMP_GLOBS", "").split(",") if g.strip()]
FIXTURES_CACHE = f"{SCRATCH}/fixtures-cache"

STYLE = {}
for _k, _exts in {
    "slash": "rs js ts tsx jsx mjs cjs c h cc cpp hpp cxx go java kt kts cs swift scala dart proto",
    "hash": "py sh bash zsh ps1 psm1 yaml yml toml ini cfg conf gitignore gitattributes dockerignore env rb pl r "
            "dockerfile makefile mk cmake properties editorconfig",
    "html": "md markdown html htm xml svg vue xaml",
    "css": "css scss less",
    "rem": "bat cmd",
    "dash": "sql lua hs",
    "json": "json",
    "plain": "csv tsv txt log out err",
    "binary": "png jpg jpeg gif bmp ico webp tif tiff mp4 mkv avi mov webm wav mp3 ogg flac aac m4a zip gz tgz 7z "
              "tar xz zst rar exe dll so dylib bin dat pdf rlib o obj pdb lib a db sqlite sqlite3 wasm class jar "
              "raw yuv h264 h265 ivf ttf otf woff woff2",
}.items():
    for _e in _exts.split():
        STYLE[_e] = _k


def out(msg: str = "") -> None:
    print(msg, flush=True)


def _utf8() -> None:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass


# ---------------------------------------------------------------- имя и маркер
def kind(name: str) -> str:
    """Стиль комментария по имени файла (суффикс .agtmp не учитывается); неизвестное — plain."""
    base = NAME_RE.sub("", name).lower()
    body = base.lstrip(".")
    ext = body.rsplit(".", 1)[1] if "." in body else body
    return STYLE.get(ext, "plain")


def is_marked_name(name: str) -> bool:
    return bool(NAME_RE.search(name))


def marked_name(name: str, is_dir: bool = False) -> str:
    """probe.rs → probe.agtmp.rs; run → run.agtmp; каталог data → data.agtmp; уже помеченное — как есть."""
    if is_marked_name(name):
        return name
    if is_dir or "." not in name[1:]:
        return name + SUFFIX
    i = name.rfind(".")
    return name[:i] + SUFFIX + name[i:]


def unmarked_name(name: str) -> str:
    return NAME_RE.sub("", name)


def _q(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)


def fields_text(task: str, until: str, purpose: str, regen: str | None = None) -> str:
    s = f"task={task} until={until} purpose={_q(purpose)}"
    return s + (f" regen={_q(regen)}" if regen else "")


def marker_line(style: str, fields: str) -> str | None:
    m = f"{TOKEN} {fields}"
    return {"slash": f"// {m}", "hash": f"# {m}", "html": f"<!-- {m} -->", "css": f"/* {m} */",
            "rem": f"REM {m}", "dash": f"-- {m}", "plain": m}.get(style)


def content_for(name: str, fields: str) -> str | None:
    """Начальное содержимое помеченного файла; None — бинарный тип (только имя)."""
    st = kind(name)
    if st == "binary":
        return None
    if st == "json":
        return "{\n  " + _q(JSON_KEY) + ": " + _q(fields) + "\n}\n"
    return marker_line(st, fields) + "\n"


def parse_fields(rest: str) -> dict:
    rest = re.sub(r"\s*(-->|\*/)\s*$", "", rest or "")
    res = {}
    for k, v in KV_RE.findall(rest):
        if v.startswith('"'):
            try:
                v = json.loads(v)
            except ValueError:
                v = v.strip('"')
        res[k] = v
    return res if ("task" in res or "until" in res) else {}


def read_marker(path: Path) -> dict | None:
    """Поля маркера из первых 2 строк (или ключа JSON в первых 4 КБ); None — маркера нет."""
    try:
        with open(path, "rb") as f:
            head = f.read(HEAD)
    except OSError:
        return None
    text = head.decode("utf-8", errors="replace")
    for ln in text.splitlines()[:2]:
        m = MARK_RE.match(ln)
        if m:
            fl = parse_fields(m.group("rest") or "")
            if fl:
                return fl
    if JSON_KEY in text and kind(path.name) == "json":   # ключ — только в JSON (в документах это текст)
        m = JSON_RE.search(text)
        if m:
            try:
                val = json.loads('"' + m.group(1) + '"')
            except ValueError:
                val = m.group(1)
            fl = parse_fields(val)
            if fl:
                return fl
    return None


def dir_marker(d: Path) -> dict | None:
    f = d / TOKEN
    return read_marker(f) if f.is_file() else None


# ---------------------------------------------------------------- создание
def new(path: str | Path, task: str, until: str, purpose: str, regen: str | None = None, is_dir: bool = False) -> Path:
    if not TASK_RE.match(task or ""):
        raise ValueError(f"--task должен быть вида T-NNN, получено {task!r}")
    if until not in ("test", "task"):
        raise ValueError("--until: test или task")
    if not (purpose or "").strip():
        raise ValueError("--purpose обязателен: зачем этот файл (по нему решают, удалить или promote)")
    for v in (purpose, regen or ""):
        if "\n" in v or "\r" in v:
            raise ValueError("purpose/regen — одна строка")
    s = str(path)
    is_dir = is_dir or s.endswith(("/", "\\"))
    p = Path(s.rstrip("/\\"))
    target = p.with_name(marked_name(p.name, is_dir))
    if target.exists():
        raise FileExistsError(f"{target} уже существует")
    fl = fields_text(task, until, purpose.strip(), (regen or "").strip() or None)
    if is_dir:
        target.mkdir(parents=True)
        (target / TOKEN).write_text(marker_line("plain", fl) + "\n", encoding="utf-8", newline="\n")
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    body = content_for(target.name, fl)
    if body is None:
        target.touch()
    else:
        target.write_text(body, encoding="utf-8", newline="\n")
    return target


# ---------------------------------------------------------------- поиск
@dataclass
class Item:
    path: Path
    root: Path | None          # None — системный TEMP
    by: str                    # name | marker | name+marker
    task: str | None = None
    until: str | None = None
    purpose: str | None = None
    regen: str | None = None

    @property
    def system(self) -> bool:
        return self.root is None

    @property
    def eff_until(self) -> str:
        return self.until if self.until in ("test", "task") else ("test" if self.system else "task")


def _git(root: Path, *args: str) -> str:
    try:
        return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True,
                              encoding="utf-8", errors="replace").stdout.strip()
    except OSError:
        return ""


def repo_top(start: Path | None = None) -> Path:
    out_ = _git(start or Path.cwd(), "rev-parse", "--show-toplevel")
    return Path(out_) if out_ else (start or Path.cwd())


def main_root(root: Path) -> Path:
    out_ = _git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return Path(out_).parent if out_ else root


def task_worktrees(root: Path, task: str) -> list[Path]:
    """Worktree задачи: по ветке feat/T-NNN из `git worktree list --porcelain` (каталоги агентов называются
    agent-<hash>, t132 …); запасной путь — <основной>/.claude/worktrees/T-NNN."""
    res: list[Path] = []
    cur = None
    for ln in _git(root, "worktree", "list", "--porcelain").splitlines():
        if ln.startswith("worktree "):
            cur = Path(ln[9:])
        elif ln.startswith("branch ") and cur is not None:
            if ln[7:].removeprefix("refs/heads/") in (f"feat/{task}", task) and cur.is_dir():
                res.append(cur)
    p = main_root(root) / ".claude" / "worktrees" / task
    if p.is_dir() and p.resolve() not in {q.resolve() for q in res}:
        res.append(p)
    return res


def default_roots(task: str | None = None, start: Path | None = None) -> list[Path]:
    """Верх репозитория текущего каталога; при task — ещё worktree задачи и основной репозиторий."""
    top = repo_top(start)
    roots = [top]
    if task:
        for p in (*task_worktrees(top, task), main_root(top)):
            if p and p.resolve() not in {r.resolve() for r in roots}:
                roots.append(p)
    return roots


def task_in_name(name: str, task: str) -> bool:
    """T-183 в имени — с учётом регистра и границ: myapp-test-12345-0 не задача T-123."""
    return bool(re.search(r"(?<![A-Za-z0-9])" + re.escape(task) + r"(?!\d)", name))


def is_task_root(root: Path, task: str) -> bool:
    if root.name == task:
        return True
    br = _git(root, "rev-parse", "--abbrev-ref", "HEAD")
    return br.lower() in (f"feat/{task}".lower(), task.lower())


def real_temp() -> Path:
    """Настоящий системный TEMP: run_clean передаёт его прогону в PIPELINE_REAL_TEMP (свой TEMP подменён)."""
    for v in ("PIPELINE_REAL_TEMP", "TEMP", "TMP"):
        if os.environ.get(v):
            return Path(os.environ[v])
    return Path(tempfile.gettempdir())


def is_system_tmp_name(name: str) -> bool:
    return is_marked_name(name) or any(fnmatch.fnmatch(name.lower(), g) for g in SYSTEM_GLOBS)


def list_top(d: Path) -> set[str]:
    try:
        return set(os.listdir(d))
    except OSError:
        return set()


def _item(path: Path, root: Path | None, by_name: bool, fl: dict | None) -> Item:
    fl = fl or {}
    by = "name+marker" if by_name and fl else ("marker" if fl else "name")
    return Item(path, root, by, fl.get("task"), fl.get("until"), fl.get("purpose") or None, fl.get("regen") or None)


def is_link(p: Path) -> bool:
    """Симлинк или junction/точка повторной обработки Windows — не обходим (может вести вне корня)."""
    if os.path.islink(p):
        return True
    try:
        return bool(getattr(os.lstat(p), "st_file_attributes", 0) & 0x400)  # FILE_ATTRIBUTE_REPARSE_POINT
    except OSError:
        return False


def walk(root: Path, skip: set[str] | None = None) -> list[Item]:
    """Помеченные файлы и каталоги под root (по имени или маркеру); в помеченный каталог не спускаемся.
    skip — другие корни (resolve, нижний регистр): у них своя принадлежность задаче, обходятся отдельно."""
    items: list[Item] = []
    skip = skip or set()
    root = Path(root)
    if not root.is_dir():
        return items
    for dp, dn, fn in os.walk(root):
        dpath = Path(dp)
        rel = dpath.relative_to(root).as_posix()
        rel = "" if rel == "." else rel
        keep = []
        for d in dn:
            r = f"{rel}/{d}" if rel else d
            if d in PRUNE_NAMES or r in PRUNE_REL or (rel == SCRATCH and (d == "build" or d.startswith("build-"))):
                continue
            full = dpath / d
            if is_link(full) or (skip and str(full.resolve()).lower() in skip):
                continue
            by_name = is_marked_name(d)
            fl = dir_marker(full)
            if by_name or fl:
                items.append(_item(full, root, by_name, fl))
                continue
            keep.append(d)
        dn[:] = keep
        for f in fn:
            if f == TOKEN and rel:   # маркер каталога — каталог уже учтён уровнем выше
                continue
            full = dpath / f
            by_name = is_marked_name(f)
            fl = read_marker(full)
            if by_name or fl:
                items.append(_item(full, root, by_name, fl))
    return items


def system_items(temp: Path | None = None, names: set[str] | None = None) -> list[Item]:
    """Верхний уровень системного TEMP: *.agtmp* и SYSTEM_GLOBS; names — ограничить списком (новое прогона)."""
    temp = temp or real_temp()
    res = []
    for n in sorted(names if names is not None else list_top(temp)):
        if not is_system_tmp_name(n):
            continue
        p = temp / n
        if not (p.exists() or p.is_symlink()):
            continue
        fl = dir_marker(p) if p.is_dir() else read_marker(p)
        res.append(_item(p, None, True, fl))
    return res


def select(items: list[Item], task: str | None, until: str | None) -> list[Item]:
    res = []
    for it in items:
        if until == "test" and it.eff_until != "test":
            continue
        if task:
            if it.system:
                if not (it.task == task or (it.task is None and task_in_name(it.path.name, task))):
                    continue
            elif not (it.task == task or (it.task is None and is_task_root(it.root, task))):
                continue
        res.append(it)
    return res


def collect(roots: list[Path], task: str | None = None, until: str | None = None,
            system_temp: bool = False) -> list[Item]:
    items: list[Item] = []
    seen: set[str] = set()
    keys = {str(Path(r).resolve()).lower() for r in roots}
    for r in roots:
        for it in walk(Path(r), keys - {str(Path(r).resolve()).lower()}):
            k = str(it.path.resolve()).lower()
            if k not in seen:
                seen.add(k)
                items.append(it)
    if system_temp:
        items += system_items()
    return select(items, task, until)


# ---------------------------------------------------------------- удаление
def size_of(p: Path) -> int:
    try:
        if p.is_file() or p.is_symlink():
            return p.lstat().st_size
        return sum(os.lstat(os.path.join(a, f)).st_size for a, _, fs in os.walk(p) for f in fs)
    except OSError:
        return 0


def rm(p: Path, tries: int = 3) -> bool:
    def onerr(func, q, _):
        try:
            os.chmod(q, 0o700)
            func(q)
        except OSError:
            pass
    for i in range(tries):
        try:
            if p.is_dir() and not p.is_symlink():
                shutil.rmtree(p, onerror=onerr)
            elif p.exists() or p.is_symlink():
                p.unlink()
        except OSError:
            pass
        if not (p.exists() or p.is_symlink()):
            return True
        if i + 1 < tries:
            time.sleep(0.5)
    return False


def tracked(it: Item) -> bool:
    if it.system:
        return False
    try:
        rel = it.path.resolve().relative_to(Path(it.root).resolve()).as_posix()
    except ValueError:
        return False
    return bool(_git(it.root, "ls-files", "--", rel))


def show(it: Item, base: Path | None = None) -> str:
    for b in [base, it.root]:
        if b:
            try:
                return it.path.resolve().relative_to(Path(b).resolve()).as_posix()
            except ValueError:
                pass
    return str(it.path)


def journal(journal_root: Path, task: str | None, rows: list[tuple[Item, int, str]]) -> Path | None:
    if not rows:
        return None
    jp = Path(journal_root) / "tests" / "reports" / f"{task or 'no-task'}-tmp-cleanup.log"
    try:
        jp.parent.mkdir(parents=True, exist_ok=True)
        now = _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(jp, "a", encoding="utf-8", newline="\n") as f:
            for it, size, status in rows:
                f.write(f"{now} | {status} | until={it.eff_until} | {size} B | {it.path} | "
                        f"purpose: {it.purpose or 'не указан'} | regen: {it.regen or '-'}\n")
        return jp
    except OSError:
        return None


def remove(items: list[Item], journal_root: Path | None = None, task: str | None = None,
           log=out) -> tuple[list[tuple[Item, int]], list[tuple[Item, str]]]:
    """Журнал → удаление. Возвращает (удалено [(item, размер)], не удалено [(item, причина)])."""
    deleted, failed, rows = [], [], []
    plan = []
    for it in items:
        if tracked(it):
            failed.append((it, "отслеживается git — временное попало в коммит, уберите git rm"))
            continue
        size = size_of(it.path)
        plan.append((it, size))
        rows.append((it, size, "delete"))
    if journal_root is not None:
        by_task: dict[str, list] = {}
        for it, size, st in rows:
            by_task.setdefault(task or it.task or "no-task", []).append((it, size, st))
        for t, rs in by_task.items():
            journal(journal_root, t, rs)
    for it, size in plan:
        if not it.purpose and not it.system:
            log(f"tmp_mark: предупреждение: {show(it)} — purpose не указан, удаляю")
        if rm(it.path):
            deleted.append((it, size))
        else:
            failed.append((it, "не удаляется (занят процессом?)"))
    return deleted, failed


def remove_pipeline_tmp(roots: list[Path], task: str) -> tuple[list[tuple[Item, int]], list[tuple[Item, str]]]:
    deleted, failed = [], []
    for r in roots:
        p = Path(r) / ".pipeline-tmp"
        if p.is_dir() and is_task_root(Path(r), task) and Path(r).resolve() != main_root(Path(r)).resolve():
            it = Item(p, Path(r), "pipeline-tmp", task, "task", "временное прогонов worktree задачи")
            size = size_of(p)
            (deleted.append((it, size)) if rm(p) else failed.append((it, "не удаляется")))
    return deleted, failed


def clean(task: str, until: str | None = None, roots: list[Path] | None = None, system_temp: bool = False,
          pipeline_tmp: bool = False, journal_root: Path | None = None, log=out) -> int:
    """Удалить помеченное задачей; печатает TMP-CLEAN: OK|FAIL; 0/1."""
    roots = [Path(r) for r in (roots or default_roots(task))]
    items = collect(roots, task, until, system_temp)
    deleted, failed = remove(items, journal_root or roots[0], task, log)
    if pipeline_tmp:
        d2, f2 = remove_pipeline_tmp(roots, task)
        deleted += d2
        failed += f2
    for it, size in deleted:
        log(f"tmp_mark: deleted {show(it)} ({size} B, until={it.eff_until}, purpose: {it.purpose or 'не указан'})")
    for it, why in failed:
        log(f"tmp_mark: NOT DELETED {show(it)} — {why}")
    if failed:
        log("TMP-CLEAN: FAIL " + " ".join(show(it) for it, _ in failed))
        return 1
    log(f"TMP-CLEAN: OK task={task} deleted={len(deleted)}")
    return 0


# ---------------------------------------------------------------- promote / fixtures
def strip_marker(text: str, style: str) -> str:
    if style == "json":
        try:
            data = json.loads(text)
            if isinstance(data, dict) and JSON_KEY in data:
                data.pop(JSON_KEY)
                return json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        except ValueError:
            pass
        return re.sub(r'\s*"' + JSON_KEY + r'"\s*:\s*"(?:[^"\\]|\\.)*"\s*,?', "", text, count=1)
    lines = text.splitlines(keepends=True)
    for i in range(min(2, len(lines))):
        m = MARK_RE.match(lines[i].rstrip("\r\n"))
        if m and parse_fields(m.group("rest") or ""):
            del lines[i]
            break
    return "".join(lines)


def promote(src: str | Path, dest: str | Path) -> Path:
    src = Path(src)
    if not (src.exists() and (is_marked_name(src.name) or (dir_marker(src) if src.is_dir() else read_marker(src)))):
        raise ValueError(f"{src}: не помечен как временный (нет .agtmp в имени и маркера)")
    d = str(dest)
    dpath = Path(d.rstrip("/\\"))
    target = dpath / unmarked_name(src.name) if (dpath.is_dir() or d.endswith(("/", "\\"))) else \
        dpath.with_name(unmarked_name(dpath.name))
    if target.exists():
        raise FileExistsError(f"{target} уже существует")
    target.parent.mkdir(parents=True, exist_ok=True)
    fl = (dir_marker(src) if src.is_dir() else read_marker(src)) or {}
    if src.is_dir():
        shutil.move(str(src), str(target))
        (target / TOKEN).unlink(missing_ok=True)
    elif kind(src.name) == "binary":
        shutil.move(str(src), str(target))
    else:
        raw = src.read_bytes()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            shutil.move(str(src), str(target))
            return target
        target.write_bytes(strip_marker(text, kind(src.name)).encode("utf-8"))
        src.unlink()
    top = repo_top(target.parent if target.parent.exists() else None)
    fx = top / "tests" / "fixtures"
    try:
        rel = target.resolve().relative_to(fx.resolve()).as_posix()
        idx = fx / "INDEX.md"
        new_file = not idx.exists()
        with open(idx, "a", encoding="utf-8", newline="\n") as f:
            if new_file:
                f.write("# Реестр фикстур\n\nГотовые тестовые данные: перед созданием новых проверь здесь.\n\n")
            f.write(f"- `{rel}` — {fl.get('purpose') or 'назначение не указано'}"
                    + (f" (пересоздать: `{fl['regen']}`)" if fl.get("regen") else "") + "\n")
    except ValueError:
        pass
    return target


def fixtures(start: Path | None = None) -> None:
    top = repo_top(start)
    fx = top / "tests" / "fixtures"
    out("== tests/fixtures ==")
    idx = fx / "INDEX.md"
    if idx.is_file():
        out(idx.read_text(encoding="utf-8", errors="replace").rstrip())
    elif fx.is_dir():
        n = 0
        for dp, dn, fn in os.walk(fx):
            for f in sorted(fn):
                out(f"- {(Path(dp) / f).relative_to(top).as_posix()} ({size_of(Path(dp) / f)} B)")
                n += 1
        if not n:
            out("(пусто)")
        out("(INDEX.md нет — опишите фикстуры в tests/fixtures/INDEX.md)")
    else:
        out("(нет)")
    out("== " + FIXTURES_CACHE + "/manifest.json ==")
    mf = main_root(top) / FIXTURES_CACHE / "manifest.json"
    if not mf.is_file():
        out("(нет)")
        return
    try:
        data = json.loads(mf.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        out(f"(не читается: {e})")
        return
    entries = data.get("entries", data) if isinstance(data, dict) else data
    if isinstance(entries, dict):
        entries = [dict(v, name=k) if isinstance(v, dict) else {"name": k, "info": v} for k, v in entries.items()]
    for e in entries or []:
        if isinstance(e, dict):
            out(f"- {e.get('name', '?')}: генератор={e.get('generator', '?')} хеш входов={e.get('hash', e.get('inputs_hash', '?'))}")
    if not entries:
        out("(пусто)")


# ---------------------------------------------------------------- CLI
def main(argv: list[str] | None = None) -> int:
    _utf8()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="op", required=True)
    n = sub.add_parser("new")
    n.add_argument("path")
    n.add_argument("--task", required=True)
    n.add_argument("--until", required=True, choices=["test", "task"])
    n.add_argument("--purpose", required=True)
    n.add_argument("--regen")
    n.add_argument("--dir", action="store_true", help="создать каталог name.agtmp/ с файлом-маркером")
    for name in ("scan", "clean"):
        s = sub.add_parser(name)
        s.add_argument("--task", required=(name == "clean"))
        s.add_argument("--until", choices=["test", "task"])
        s.add_argument("--root", action="append", default=[])
        s.add_argument("--system-temp", action="store_true")
        if name == "clean":
            s.add_argument("--pipeline-tmp", action="store_true", help="удалить .pipeline-tmp worktree задачи")
    p = sub.add_parser("promote")
    p.add_argument("path")
    p.add_argument("--to", required=True)
    sub.add_parser("fixtures")
    a = ap.parse_args(argv)
    try:
        if a.op == "new":
            out(str(new(a.path, a.task, a.until, a.purpose, a.regen, a.dir)))
            return 0
        if a.op == "promote":
            out(f"PROMOTED: {a.path} -> {promote(a.path, a.to)}")
            return 0
        if a.op == "fixtures":
            fixtures()
            return 0
    except (ValueError, OSError) as e:
        out(f"tmp_mark: {e}")
        return 2
    if a.task and not TASK_RE.match(a.task):
        ap.error("--task вида T-NNN")
    roots = [Path(r) for r in a.root] or default_roots(a.task)
    if a.op == "scan":
        items = collect(roots, a.task, a.until, a.system_temp)
        for it in items:
            out(f"{it.eff_until:4} {it.task or '-':6} {it.by:11} {it.path}  purpose: {it.purpose or '-'}")
        out(f"TMP-SCAN: {len(items)}")
        return 0
    return clean(a.task, a.until, roots, a.system_temp, a.pipeline_tmp)


if __name__ == "__main__":
    sys.exit(main())
