#!/usr/bin/env python3
"""run_clean.py — шаг конвейера возвращает диск в исходное состояние (часть определения done, CLAUDE.md).

  python3 scripts/run_clean.py exec --skill <имя> [--keep GLOB]... [--timeout-s N] [--restore-sources] [--quiet] -- <команда> ...
  python3 scripts/run_clean.py sweep                 # дочистить убитые и отложенные прогоны (идемпотентно)
  python3 scripts/run_clean.py audit [--skill S|--run ID]   # независимая сверка «после = до», ничего не удаляет

exec:
  1. Снимок: файлы и размеры рабочей области (без .git, .pipeline-tmp, .claude/worktrees и кэша сборки); в рабочем
     каталоге инструментов SCRATCH (по умолчанию .pipeline-cache, переменная PIPELINE_SCRATCH_DIR) — только записи
     верхнего уровня; отслеживаемые файлы с изменениями — хэши.
  2. Временное прогона — в .pipeline-tmp/<скилл>/<run-id>/: TMP/TEMP/TMPDIR, кэши pip/npm, имя docker-compose
     проекта (COMPOSE_PROJECT_NAME), PYTHONDONTWRITEBYTECODE.
  3. Команда. Ctrl+C, SIGTERM/SIGBREAK, --timeout-s → дерево процессов останавливается, очистка идёт дальше.
  4. finally: удалить каталог прогона и docker-ресурсы проекта прогона; удалить новые пути, которые git игнорирует
     (__pycache__, <SCRATCH>/<новое>). Новые НЕигнорируемые пути и
     изменённые отслеживаемые файлы НЕ удаляются (может быть чужая работа) — печатаются как нарушение.
     С --restore-sources отслеживаемые файлы, чистые до прогона, откатываются (мутанты).
  4а. (scripts/tmp_mark.py) помеченные until=test хвосты в worktree и каталоге прогона удаляются
     (не удалось — нарушение; при живом параллельном прогоне — не трогаются). Верхний уровень настоящего системного
     TEMP снимается до и после команды: новые *.agtmp* (и шаблоны PIPELINE_SYSTEM_TEMP_GLOBS) удаляются и называются
     в отчёте, прочие новые записи — только предупреждение (чужие процессы тоже пишут в TEMP). Прогону настоящий TEMP
     передаётся в PIPELINE_REAL_TEMP. Кэш фикстур <SCRATCH>/fixtures-cache — постоянный, как кэш сборки.
  5. Сверка: новых путей не осталось и прирост объёма ≤ 50 МБ → «CLEAN: OK», иначе «CLEAN: FAIL», exit 3.
Код выхода: код команды, если очистка сошлась; 3 — нет (шаг не done); 124 — таймаут; 130 — прерван.
--quiet (check.sh без --verbose): при успехе — только строка CLEAN; удалённые пути, строка старта и
успешная дочистка чужих прогонов не печатаются. Нарушения, отложенное и заметки печатаются всегда.

Кэш сборки — постоянный, только белый список: шаблоны BUILD_CACHE от корня рабочей области (по умолчанию target,
node_modules/.cache, __pycache__, .pytest_cache, .mypy_cache, .ruff_cache, .gradle; переопределяются переменной
PIPELINE_BUILD_CACHE через запятую или файлом .claude/skills/stack-profile/build_cache.txt, строка — шаблон),
а также <SCRATCH>/build и <SCRATCH>/build-* (своего worktree и основного репозитория). Он не снимается, не удаляется
и не входит в прирост — повторная сборка инкрементна. Каталог сборки прогона задаётся переменной PIPELINE_BUILD_DIR
(имя переменной меняется через PIPELINE_BUILD_DIR_VAR — профиль стека подставляет переменную своего инструмента);
вне белого списка (src, корень, …) он сверяется как обычные файлы целиком.
Защита от раздувания: (а) exec дописывает корень прогона в список владельцев .run-clean-owner каталога <SCRATCH>/build-*;
sweep удаляет такой каталог, когда ни одного владельца (worktree) не осталось и нет живых прогонов — с перепроверкой
перед удалением; общий <SCRATCH>/build автоматически не удаляется; (б) кэш больше CACHE_WARN_GB → предупреждение.
Прочий кэш: удаляется только то, чего не было до прогона. Существовавшие файлы, глобальные кэши вне репозитория,
пользовательские конфиги не трогаются никогда.

Убийство без finally (TerminateProcess, kill -9): журнал прогона (.pipeline-tmp/.runs/ основного репозитория) остаётся
незавершённым; следующий exec или sweep дочищает по сохранённой базе. Параллельные прогоны (worktree с общим
каталогом сборки) не удаляют чужое: удаление откладывается, дочищает последний завершившийся.

Допуск 50 МБ: инструменты сборки и git дописывают в уже существующие файлы (отпечатки сборки, .git/index, телеметрия) —
килобайты–единицы МБ, удалить их без порчи кэша нельзя. Новые пути проверяются с нулевым допуском; объём лишь
страхует от роста существующих файлов.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import tmp_mark  # noqa: E402  # импорт после sys.path: пометка временных файлов
except Exception:  # без tmp_mark прежнее поведение
    tmp_mark = None

TOLERANCE_MB = 50
PRUNE = {".git", ".pipeline-tmp"}                 # имена каталогов, которые не обходятся нигде
PRUNE_REL = {".claude/worktrees"}                 # другие worktree — свои корни, свои прогоны
# рабочий каталог инструментов и кэшей конвейера (большой): снимаются только записи верхнего уровня
SCRATCH = (os.environ.get("PIPELINE_SCRATCH_DIR") or ".pipeline-cache").strip("/")
SHALLOW_REL = {SCRATCH}
# замок desktop-тестов снимает check.sh; телеметрия хуков; полные логи check.sh (ротацию ведёт check.sh)
IGNORE = [f"{SCRATCH}/desktop-tests.lock", "telemetry/*", f"{SCRATCH}/logs"]
DEFAULT_KEEP = ["tests/reports/*", "docs/*", "tasks/*"]      # результаты этапа: отчёты, артефакты
KEEP_RUNS = 30
# белый список каталогов сборки в SCRATCH; fixtures-cache — кэш фикстур
CACHE_NAMES = ["build", "build-*", "fixtures-cache"]
# кэш сборки от корня рабочей области (шаблоны fnmatch; `*` совпадает и с `/`), примеры для разных стеков
DEFAULT_BUILD_CACHE = ["target", "node_modules/.cache", "__pycache__", "*/__pycache__", ".pytest_cache",
                       ".mypy_cache", ".ruff_cache", ".gradle"]
BUILD_CACHE_FILE = ".claude/skills/stack-profile/build_cache.txt"
BUILD_DIR_VAR = os.environ.get("PIPELINE_BUILD_DIR_VAR") or "PIPELINE_BUILD_DIR"   # каталог сборки прогона
CACHE_WARN_GB = 20                      # кэш одного каталога сборки больше — предупреждение «очистите кэш»
OWNER = ".run-clean-owner"              # список корней (worktree), собиравших в <SCRATCH>/build-*, по строке
MASTER_CACHE = "build-master"           # тёплый кэш основной ветки для засева задач — sweep не удаляет
QUIET = False                           # exec --quiet
MB = 2**20


# ---------------------------------------------------------------- пути
def git(root: Path, *args: str, inp: bytes | None = None) -> bytes:
    return subprocess.run(["git", "-C", str(root), *args], input=inp, capture_output=True).stdout


def repo_root() -> Path:
    out = git(Path.cwd(), "rev-parse", "--show-toplevel").decode().strip()
    if not out:
        sys.exit("run_clean: не внутри git-репозитория")
    return Path(out)


def main_root(root: Path) -> Path:
    """Основной репозиторий, общий для всех worktree: журнал прогонов, общие каталоги сборки."""
    out = git(root, "rev-parse", "--path-format=absolute", "--git-common-dir").decode().strip()
    return Path(out).parent if out else root


def build_cache_globs() -> list[str]:
    """Шаблоны кэша сборки: PIPELINE_BUILD_CACHE (через запятую) > build_cache.txt профиля стека > по умолчанию."""
    global _BUILD_CACHE
    if _BUILD_CACHE is None:
        env = os.environ.get("PIPELINE_BUILD_CACHE")
        items: list[str] = []
        if env:
            items = [x.strip().strip("/") for x in env.split(",")]
        else:
            top = git(Path.cwd(), "rev-parse", "--show-toplevel").decode().strip()
            f = Path(top or ".") / BUILD_CACHE_FILE
            if f.is_file():
                items = [x.strip().strip("/") for x in f.read_text(encoding="utf-8").splitlines()
                         if x.strip() and not x.strip().startswith("#")]
        _BUILD_CACHE = [x for x in items if x] or list(DEFAULT_BUILD_CACHE)
    return _BUILD_CACHE


_BUILD_CACHE: list[str] | None = None


def key_of(root: Path, p: Path) -> str:
    try:
        return p.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return "abs:" + p.resolve().as_posix()


def path_of(root: Path, key: str) -> Path:
    return Path(key[4:]) if key.startswith("abs:") else root / key


def inside(p: Path, base: Path) -> bool:
    try:
        p.resolve().relative_to(base.resolve())
        return True
    except ValueError:
        return False


def is_cache(rel: str) -> bool:
    """Путь (от корня рабочей области) — каталог сборки из белого списка: шаблоны BUILD_CACHE,
    <SCRATCH>/build, <SCRATCH>/build-*. Не снимается, не удаляется, не входит в прирост."""
    head, _, name = rel.rpartition("/")
    if head == SCRATCH:
        return any(fnmatch.fnmatchcase(name, g) for g in CACHE_NAMES)
    return any(fnmatch.fnmatchcase(rel, g) for g in build_cache_globs())


def is_cache_path(root: Path, p: Path) -> bool:
    """То же для абсолютного пути: белый список своего корня или основного репозитория (общий SCRATCH)."""
    for r in {root.resolve(), main_root(root).resolve()}:
        try:
            rel = p.resolve().relative_to(r).as_posix()
        except ValueError:
            continue
        if rel != "." and is_cache(rel):
            return True
    return False


def target_dir(root: Path, env) -> Path | None:
    """Каталог сборки прогона (переменная BUILD_DIR_VAR), если он внутри основного репозитория (кэш вне репозитория не наш)."""
    ctd = env.get(BUILD_DIR_VAR)
    if not ctd:
        return None
    p = Path(ctd) if Path(ctd).is_absolute() else root / ctd
    return p if inside(p, main_root(root)) else None


def deep_roots(root: Path, env) -> list[str]:
    """Каталог сборки прогона вне белого списка кэша — обычные файлы: обходится целиком, даже в «мелкой» зоне."""
    p = target_dir(root, env)
    if not p or is_cache_path(root, p):
        return []
    k = key_of(root, p)
    return [] if k in ("", ".") else [k]   # корень и так обходится целиком


def match(rel: str, globs: list[str]) -> bool:
    """Шаблон fnmatch или путь каталога: `tests/reports` покрывает всё внутри.
    Звёздочку в --keep не передавать: Python из MSYS2 на Windows разворачивает `*` в argv даже в кавычках."""
    for g in globs:
        base = g.rstrip("/*")
        if fnmatch.fnmatchcase(rel, g) or rel == base or rel.startswith(base + "/"):
            return True
    return False


def dir_size(p: Path) -> int:
    if p.is_symlink() or p.is_file():
        try:
            return p.lstat().st_size
        except OSError:
            return 0
    total = 0
    for dp, _, fn in os.walk(p):
        for f in fn:
            try:
                total += os.lstat(os.path.join(dp, f)).st_size
            except OSError:
                pass
    return total


# ---------------------------------------------------------------- снимок
def snapshot(root: Path, deep: list[str] | None = None) -> dict:
    """deep — каталог сборки прогона вне белого списка кэша: обходится целиком (может лежать в «мелкой» зоне SCRATCH)."""
    deep = [k for k in (deep or []) if not is_cache_path(root, path_of(root, k))]
    files: dict[str, int] = {}
    dirs: list[str] = []
    shallow: dict[str, list[str]] = {}
    walks = [(root, "")] + [(path_of(root, k), k) for k in deep if path_of(root, k).is_dir()]
    for top, prefix in walks:
        for dp, dn, fn in os.walk(top):
            rel = Path(dp).relative_to(top).as_posix()
            rel = "" if rel == "." else rel
            rel = f"{prefix}/{rel}" if prefix and rel else (prefix or rel)
            keep_dn = []
            for d in dn:
                r = f"{rel}/{d}" if rel else d
                if d in PRUNE or r in PRUNE_REL or (not prefix and (r in deep or is_cache(r))):
                    continue
                if not prefix and r in SHALLOW_REL:
                    try:
                        names = os.listdir(os.path.join(dp, d))
                    except OSError:
                        names = []
                    shallow[r] = sorted(n for n in names if not is_cache(f"{r}/{n}") and f"{r}/{n}" not in deep)
                    continue
                keep_dn.append(d)
                dirs.append(r)
            dn[:] = keep_dn
            for f in fn:
                r = f"{rel}/{f}" if rel else f
                try:
                    files[r] = os.lstat(os.path.join(dp, f)).st_size
                except OSError:
                    pass
    return {"files": files, "dirs": dirs, "shallow": shallow, "deep": deep, "dirty": dirty_tracked(root)}


def dirty_tracked(root: Path) -> dict[str, str]:
    """Отслеживаемые файлы с изменениями → хэш содержимого."""
    entries = git(root, "status", "--porcelain=v1", "-z", "--untracked-files=no").decode(errors="replace").split("\0")
    paths, i = [], 0
    while i < len(entries):
        e = entries[i]
        i += 1
        if len(e) < 4:
            continue
        if e[0] in "RC":  # переименование: следующая запись — старый путь
            i += 1
        paths.append(e[3:])
    return {p: (git(root, "hash-object", "--", p).decode().strip() if (root / p).exists() else "deleted")
            for p in sorted(set(paths))}


def total_size(snap: dict) -> int:
    return sum(snap["files"].values())


# ---------------------------------------------------------------- сравнение
def diff(base: dict, now: dict) -> dict:
    cand = {p for p in now["files"] if p not in base["files"]}
    cand |= set(now["dirs"]) - set(base["dirs"])
    for sd, names in now["shallow"].items():
        old = set(base["shallow"].get(sd, []))
        cand |= {f"{sd}/{n}" for n in names if n not in old}
    roots: list[str] = []
    for p in sorted(cand):  # родитель в отсортированном списке раньше потомков → оставляем минимальные корни
        if roots and p.startswith(roots[-1] + "/"):
            continue
        roots.append(p)
    roots = [r for r in roots if not match(r, IGNORE)]
    changed = {p: h for p, h in now["dirty"].items() if base["dirty"].get(p) != h}
    return {"roots": roots, "changed_src": changed}


def ignored(root: Path, paths: list[str]) -> set[str]:
    res: set[str] = set()
    rest = [p for p in paths if not p.startswith("abs:")]
    if rest:
        out = git(root, "check-ignore", "-z", "--no-index", "--stdin", inp="\0".join(rest).encode() + b"\0")
        res |= {p for p in out.decode(errors="replace").split("\0") if p}
    # пути вне worktree (каталог сборки в SCRATCH основного репозитория) — по .gitignore основного
    main = main_root(root)
    absk = {key_of(main, path_of(root, p)): p for p in paths if p.startswith("abs:")}
    absk = {k: p for k, p in absk.items() if not k.startswith("abs:")}
    if absk:
        out = git(main, "check-ignore", "-z", "--no-index", "--stdin", inp="\0".join(absk).encode() + b"\0")
        res |= {absk[k] for k in out.decode(errors="replace").split("\0") if k in absk}
    return res


def base_size(root: Path, base: dict) -> int:
    """Объём базы без кэша сборки: старая база могла включать каталог сборки целиком (deep)."""
    cache = [k for k in base.get("deep", []) if is_cache_path(root, path_of(root, k))]
    return total_size(base) - sum(s for k, s in base["files"].items() if any(k.startswith(c + "/") for c in cache))


def tracked(root: Path, paths: list[str]) -> set[str]:
    paths = [p for p in paths if not p.startswith("abs:")]
    if not paths:
        return set()
    # пути — через stdin: тысячи путей после полного аудита не влезают в командную строку Windows (WinError 206)
    out = git(root, "ls-files", "-z", "--pathspec-from-file=-", "--pathspec-file-nul",
              inp="\0".join(":(literal)" + p for p in paths).encode() + b"\0")
    hits = {p for p in out.decode(errors="replace").split("\0") if p}
    return {p for p in paths if p in hits or any(h.startswith(p + "/") for h in hits)}


def rm(path: Path) -> bool:
    def onerr(func, p, _):
        try:
            os.chmod(p, 0o700)
            func(p)
        except OSError:
            pass
    for _ in range(5):  # Windows: файл может ещё держать только что остановленный процесс
        try:
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path, onerror=onerr)
            elif path.exists() or path.is_symlink():
                path.unlink()
        except OSError:
            pass
        if not path.exists() and not path.is_symlink():
            return True
        time.sleep(1)
    return False


# ---------------------------------------------------------------- docker
def docker_cleanup(project: str) -> list[str]:
    if not shutil.which("docker"):
        return []
    label = f"label=com.docker.compose.project={project}"
    done = []
    for kind, ls, rmcmd in (
        ("контейнеры", ["ps", "-aq"], ["rm", "-f"]),
        ("тома", ["volume", "ls", "-q"], ["volume", "rm", "-f"]),
        ("сети", ["network", "ls", "-q"], ["network", "rm"]),
        ("образы", ["image", "ls", "-q"], ["rmi", "-f"]),
    ):
        try:
            ids = subprocess.run(["docker", *ls, "--filter", label], capture_output=True, text=True, timeout=60).stdout.split()
            if ids:
                subprocess.run(["docker", *rmcmd, *ids], capture_output=True, timeout=300)
                done.append(f"docker {kind}: удалено {len(ids)}")
        except (OSError, subprocess.SubprocessError):
            done.append(f"docker {kind}: ошибка очистки")
    return done


# ---------------------------------------------------------------- журнал прогонов
def runs_dir(root: Path) -> Path:
    return main_root(root) / ".pipeline-tmp" / ".runs"


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def save(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def pid_alive(pid: int) -> bool:
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def live_runs(root: Path, exclude: str = "") -> list[str]:
    rd = runs_dir(root)
    res = []
    for mp in rd.glob("*.run.json") if rd.exists() else []:
        m = load(mp)
        if m["id"] != exclude and not m.get("finished") and pid_alive(m["pid"]):
            res.append(m["id"])
    return res


def prune_history(root: Path) -> None:
    rd = runs_dir(root)
    for mp in sorted(rd.glob("*.run.json"), key=lambda p: p.stat().st_mtime)[:-KEEP_RUNS]:
        m = load(mp)
        if m.get("finished") and not m.get("pending"):
            for suf in (".run.json", ".base.json", ".result.json"):
                (rd / f"{m['id']}{suf}").unlink(missing_ok=True)


def telemetry(root: Path, res: dict, event: str = "cleanup") -> None:
    try:
        sys.path.insert(0, str(main_root(root) / "scripts"))
        import pipeline_lib as pl  # noqa: E402
        pl.log_event(event, skill=res["skill"], run=res["id"], ok=res["ok"], delta_mb=round(res["delta_b"] / MB, 1),
                     leftovers=len(res["violations"]), deferred=len(res["deferred"]) or None)
    except Exception:
        pass


# ---------------------------------------------------------------- очистка
def marked_tails(root: Path, meta: dict, base: dict,
                 systemp: tuple[Path, set] | None) -> tuple[list, list, list, list]:
    """Помеченные until=test в worktree и каталоге прогона; новое в настоящем системном TEMP.
    Возвращает (удалено, нарушения, заметки, отложенные ключи — при живом параллельном прогоне)."""
    deleted, violations, notes, held = [], [], [], []
    meta["task_held"] = []
    if tmp_mark is None:
        return deleted, violations, notes, held
    others = live_runs(root, exclude=meta["id"])
    for ps in ([] if others else meta.get("systemp_held", [])):  # отложенное прошлым прогоном (sweep)
        if Path(ps).exists() and tmp_mark.rm(Path(ps)):
            notes.append(f"удалено из системного TEMP {ps} (отложенное)")
    try:
        found = tmp_mark.collect([root, root / meta["run_dir"]])
        items = [it for it in found if it.eff_until == "test"]
        # until=task живёт до закрытия задачи (task_status --status done): не удаляется и не нарушение
        meta["task_held"] = [key_of(root, it.path) for it in found if it.eff_until == "task"]
    except Exception as e:
        return deleted, violations, [f"поиск помеченных until=test не удался: {e}"], held
    if items and others:
        held = [key_of(root, it.path) for it in items]
    elif items:
        jr = root if (root / "tests" / "reports").is_dir() else None  # журнал — только в готовый каталог отчётов
        dl, fl = tmp_mark.remove(items, journal_root=jr, log=lambda m: notes.append(m.replace("tmp_mark: ", "")))
        deleted += [[key_of(root, it.path) + " (until=test)", s] for it, s in dl]
        old_dirs = set(base.get("dirs", []))
        for it, _ in dl:  # пустые каталоги, созданные прогоном под помеченный файл (probe/x.agtmp.rs)
            q = it.path.parent
            while inside(q, root) and q.resolve() != root.resolve() and key_of(root, q) not in old_dirs:
                try:
                    q.rmdir()
                except OSError:
                    break
                q = q.parent
        violations += [[key_of(root, it.path), dir_size(it.path), f"помечен until=test, {why}"] for it, why in fl]
    if systemp:
        temp, before = systemp
        new = sorted(tmp_mark.list_top(temp) - before)
        ours = [n for n in new if tmp_mark.is_system_tmp_name(n)]
        rest = [n for n in new if n not in ours]
        for n in list(ours):  # маркер until=task — удалит закрытие задачи
            q = temp / n
            fl = (tmp_mark.dir_marker(q) if q.is_dir() else tmp_mark.read_marker(q)) or {}
            if fl.get("until") == "task":
                ours.remove(n)
                notes.append(f"системный TEMP: {n} помечен until=task ({fl.get('task', '?')}) — удалит закрытие задачи")
        if ours and others:
            meta["systemp_held"] = [str(temp / n) for n in ours]
        for n in ([] if others else ours):
            p = temp / n
            size = dir_size(p)
            if tmp_mark.rm(p):
                notes.append(f"удалено из системного TEMP {p} ({size / MB:.1f} МБ)")
            else:
                violations.append([f"abs:{p.as_posix()}", size, "временное теста в системном TEMP не удаляется"])
        if rest:
            notes.append(f"предупреждение: в системном TEMP новых непомеченных записей {len(rest)} (не удаляю): "
                         + ", ".join(rest[:3]) + (" …" if len(rest) > 3 else ""))
    return deleted, violations, notes, held


def cleanup(root: Path, meta: dict, base: dict, restore: bool, check_src: bool = True,
            systemp: tuple[Path, set] | None = None) -> tuple[bool, dict]:
    """Удалить временное прогона и всё новое игнорируемое, сверить с базой. Идемпотентна."""
    tmp_deleted, tmp_violations, notes, held = marked_tails(root, meta, base, systemp)
    sys_held = [[f"abs:{Path(q).as_posix()}", 0, "временное теста в системном TEMP, идёт параллельный прогон — дочистит последний"]
                for q in meta.get("systemp_held", []) if Path(q).exists()]
    rd = root / meta["run_dir"]
    if rd.exists() and not rm(rd):
        notes.append(f"не удалён каталог прогона {meta['run_dir']}")
    if rd.parent.exists() and not any(rd.parent.iterdir()):
        rd.parent.rmdir()
    notes += docker_cleanup(meta["compose"])

    deep = base.get("deep", [])
    d = diff(base, snapshot(root, deep))
    others = live_runs(root, exclude=meta["id"])
    ign = ignored(root, d["roots"])
    trk = tracked(root, d["roots"])
    keep = meta.get("keep", [])
    violations, deleted, deferred = list(tmp_violations), list(tmp_deleted), sys_held
    for r in d["roots"]:
        if match(r, keep) or r in trk:
            continue
        p = path_of(root, r)
        if any(k == r or k.startswith(r + "/") for k in meta.get("task_held", [])):
            notes.append(f"{r} — помечен until=task, оставлен до закрытия задачи (tmp_mark.py clean)")
        elif any(k == r or k.startswith(r + "/") for k in held):
            deferred.append([r, dir_size(p), f"помечен until=test, идёт параллельный прогон {others[0]} — дочистит последний"
                             if others else "помечен until=test — дочистит последний прогон"])
        elif r in ign and not others:
            size = dir_size(p)
            if rm(p):
                deleted.append([r, size])
            else:
                violations.append([r, size, "не удаляется (занят процессом?)"])
        elif r in ign:
            deferred.append([r, dir_size(p), f"идёт параллельный прогон {others[0]} — дочистит последний"])
        else:
            violations.append([r, dir_size(p), "новый путь не в .gitignore — не удаляю, может быть чужой работой"])
    # отчёты, документы и файлы задач (keep) — законный результат шага, их правка не нарушение
    for p in ([q for q in d["changed_src"] if not match(q, keep)] if check_src else []):
        if restore and base["dirty"].get(p) is None:
            git(root, "checkout", "--", p)
            if dirty_tracked(root).get(p) is None:
                notes.append(f"восстановлен {p}")
                continue
        violations.append([p, 0, "изменён отслеживаемый файл (исходник/конфиг)"])

    after = snapshot(root, deep)
    before = base_size(root, base)
    delta = total_size(after) - before - sum(s for _, s, _ in deferred)
    # Параллельные прогоны в общем каталоге сборки растят его своими файлами: объём тогда не показатель этого прогона,
    # проверяются только новые пути (их удаление отложено до последнего завершившегося).
    volume_ok = delta <= TOLERANCE_MB * MB or bool(others)
    if others and delta > TOLERANCE_MB * MB:
        notes.append(f"объём {delta / MB:+.1f} МБ включает параллельные прогоны ({', '.join(others)}) — не засчитан")
    ok = not violations and volume_ok
    td = meta.get("target_dir")
    cache_b = dir_size(Path(td)) if check_src and td and Path(td).is_dir() else None
    if cache_b is not None and cache_b > CACHE_WARN_GB * 2**30:
        notes.append(f"кэш сборки {td} = {cache_b / 2**30:.1f} ГБ > {CACHE_WARN_GB} ГБ — очистите его "
                     f"командой очистки инструмента сборки (профиль стека)")
    res = {"id": meta["id"], "skill": meta["skill"], "ok": ok, "pending": bool(deferred), "sweep": not check_src,
           "before_b": before, "after_b": total_size(after), "delta_b": delta, "cache_b": cache_b,
           "deleted": deleted, "deferred": deferred, "violations": violations, "notes": notes}
    report(res)
    return ok, res


def report(res: dict) -> None:
    quiet = QUIET and res["ok"]
    for p, s in ([] if quiet else res["deleted"][:15]):
        print(f"run_clean: удалено {p} ({s / MB:.1f} МБ)")
    if len(res["deleted"]) > 15 and not quiet:
        rest = res["deleted"][15:]
        print(f"run_clean: … и ещё {len(rest)} путей ({sum(s for _, s in rest) / MB:.1f} МБ)")
    for n in res["notes"]:
        print(f"run_clean: {n}")
    for p, s, why in res["deferred"]:
        print(f"run_clean: отложено {p} ({s / MB:.1f} МБ) — {why}")
    for p, s, why in res["violations"]:
        print(f"run_clean: ОСТАЛОСЬ {p} ({s / MB:.1f} МБ) — {why}")
    freed = sum(s for _, s in res["deleted"])
    if quiet and res.get("sweep"):
        return
    print(f"{'SWEEP' if res.get('sweep') else 'CLEAN'}: {'OK' if res['ok'] else 'FAIL'} skill={res['skill']} run={res['id']} "
          f"до={res['before_b'] / MB:.1f} МБ после={res['after_b'] / MB:.1f} МБ прирост={res['delta_b'] / MB:+.1f} МБ "
          f"(допуск {TOLERANCE_MB} МБ) удалено={freed / MB:.1f} МБ осталось лишних={len(res['violations'])}"
          + (f" кэш сборки={res['cache_b'] / MB:.0f} МБ (не в приросте)" if res.get("cache_b") is not None else ""))


# ---------------------------------------------------------------- команды
def prunable(root: Path, p: Path) -> bool:
    """Удаляемый автоматически кэш — только <основной>/<SCRATCH>/build-*. Общий <SCRATCH>/build, build-master
    (засев задач, обновляет оркестратор) и кэш в корне worktree (уходит вместе с worktree) sweep не трогает."""
    return (p.parent.resolve() == (main_root(root) / SCRATCH).resolve()
            and p.name not in ("build", MASTER_CACHE) and fnmatch.fnmatchcase(p.name, "build-*"))


def owners(p: Path) -> list[str] | None:
    """Список владельцев каталога сборки; None — метки нет (чужой каталог, не трогаем)."""
    try:
        return [s for s in dict.fromkeys(l.strip() for l in (p / OWNER).read_text(encoding="utf-8").splitlines()) if s]
    except OSError:
        return None


def add_owner(p: Path, root: Path) -> None:
    try:
        p.mkdir(parents=True, exist_ok=True)
        if str(root) not in (owners(p) or []):
            m = p / OWNER
            sep = "\n" if m.is_file() and not m.read_bytes().endswith(b"\n") and m.stat().st_size else ""
            with open(m, "a", encoding="utf-8") as f:  # дописывание строки: параллельные прогоны не теряют друг друга
                f.write(f"{sep}{root}\n")
    except OSError:
        pass


def orphan(p: Path) -> bool:
    who = owners(p)
    return bool(who) and not any(Path(w).exists() for w in who)


def prune_orphan_caches(root: Path) -> None:
    """Каталог <SCRATCH>/build-*, у которого не осталось ни одного живого владельца (worktree), — удалить целиком."""
    if live_runs(root):
        return
    base = main_root(root) / SCRATCH
    for p in sorted(base.iterdir()) if base.is_dir() else []:
        if not (p.is_dir() and prunable(root, p) and orphan(p)):
            continue
        size = dir_size(p)
        if live_runs(root) or not orphan(p):  # перепроверка перед удалением: за время подсчёта мог прийти новый прогон
            continue
        ok = rm(p)
        print(f"run_clean: кэш сборки {p.name} ({size / MB:.0f} МБ) — владельцев (worktree) не осталось, "
              f"{'кэш удалён' if ok else 'удалить не удалось'}")


def sweep(root: Path) -> int:
    try:
        prune_orphan_caches(root)
    except Exception as e:  # чужой кэш не должен ронять прогон
        print(f"run_clean: проверка кэшей сборки не удалась: {e}")
    rd = runs_dir(root)
    rc = 0
    for mp in sorted(rd.glob("*.run.json")) if rd.exists() else []:
        meta = load(mp)
        if meta.get("finished") and not meta.get("pending"):
            continue
        if not meta.get("finished") and pid_alive(meta["pid"]):
            continue
        if meta.get("pending") and live_runs(root):
            continue
        rroot = Path(meta.get("root", str(root)))
        bp = rd / f"{meta['id']}.base.json"
        if not rroot.exists() or not bp.exists():  # worktree удалён вместе со всем временным
            meta.update(finished=True, pending=False)
            save(mp, meta)
            continue
        why = "отложенная очистка" if meta.get("finished") else "завершился без очистки"
        if not QUIET:
            print(f"run_clean: прогон {meta['id']} ({meta['skill']}) — {why}, дочищаю")
        ok, res = cleanup(rroot, meta, load(bp), restore=False, check_src=False)
        meta.update(finished=True, pending=res["pending"])
        save(mp, meta)
        save(rd / f"{meta['id']}.result.json", res)
        telemetry(rroot, res, "cleanup_sweep")
        rc = rc or (0 if ok else 3)
    return rc


def kill_tree(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    else:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
            proc.wait(10)
        except Exception:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                pass
    try:
        proc.wait(30)
    except subprocess.TimeoutExpired:
        pass


def resolve_cmd(cmd: list[str]) -> list[str]:
    """Windows: `bash` из PATH нативного Python — это WSL (System32\\bash.exe); берём bash Git for Windows."""
    if os.name != "nt" or cmd[0] not in ("bash", "sh"):
        return cmd
    cands = [os.environ.get("PIPELINE_BASH", "")]
    g = shutil.which("git")
    if g:
        gp = Path(g).resolve()
        cands += [str(p / "bin" / "bash.exe") for p in (gp.parent.parent, gp.parent.parent.parent)]
    cands.append(r"C:\Program Files\Git\bin\bash.exe")
    for c in cands:
        if c and Path(c).is_file():
            return [c, *cmd[1:]]
    return cmd


class Interrupted(Exception):
    pass


def exec_cmd(args) -> int:
    root = repo_root()
    if os.environ.get("PIPELINE_RUN_ID"):  # уже внутри обёртки (вложенный вызов) — очищает внешний прогон
        return subprocess.call(resolve_cmd(args.cmd))
    try:
        sweep(root)
    except Exception as e:  # чужой незавершённый прогон не должен блокировать этот
        print(f"run_clean: дочистка чужих прогонов не удалась: {e}")
    rid = time.strftime("%Y%m%d-%H%M%S") + f"-{os.getpid()}"
    run_rel = f".pipeline-tmp/{args.skill}/{rid}"
    rd = root / run_rel
    meta = {"id": rid, "skill": args.skill, "pid": os.getpid(), "root": str(root), "run_dir": run_rel,
            "keep": DEFAULT_KEEP + args.keep, "compose": "p" + rid.replace("-", ""), "restore": args.restore_sources,
            "started": time.time(), "cmd": args.cmd, "finished": False}
    systemp = None
    if tmp_mark is not None:  # настоящий системный TEMP — до подмены env
        real = tmp_mark.real_temp()
        if not inside(real, root / ".pipeline-tmp"):
            systemp = (real, tmp_mark.list_top(real))
    td = target_dir(root, os.environ)
    if td and is_cache_path(root, td):
        meta["target_dir"] = str(td)
        if prunable(root, td):  # список владельцев: кэш, у которого не осталось worktree, удалит sweep
            add_owner(td, root)
    elif os.environ.get(BUILD_DIR_VAR):
        print(f"run_clean: {BUILD_DIR_VAR}={os.environ[BUILD_DIR_VAR]} вне белого списка кэша сборки "
              f"({', '.join(build_cache_globs())}, {SCRATCH}/build, {SCRATCH}/build-*) — сверяется как обычные файлы")
    base = snapshot(root, deep_roots(root, os.environ))
    save(runs_dir(root) / f"{rid}.base.json", base)
    save(runs_dir(root) / f"{rid}.run.json", meta)
    t = rd / "tmp"
    t.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.update({"TMP": str(t), "TEMP": str(t), "TMPDIR": str(t), "PIPELINE_RUN_ID": rid, "PIPELINE_RUN_DIR": str(rd),
                "PIP_CACHE_DIR": str(rd / "pip-cache"), "npm_config_cache": str(rd / "npm-cache"),
                "COMPOSE_PROJECT_NAME": meta["compose"], "PYTHONDONTWRITEBYTECODE": "1"})
    if systemp:
        env["PIPELINE_REAL_TEMP"] = str(systemp[0])
    cache =f", кэш сборки: {td}" if td else ""
    if not QUIET:
        print(f"run_clean: {args.skill} run={rid} база={total_size(base) / MB:.1f} МБ временное={run_rel}{cache}")

    def on_signal(signum, _frame):
        raise Interrupted(signum)
    for s in ("SIGTERM", "SIGBREAK", "SIGHUP"):
        if hasattr(signal, s):
            signal.signal(getattr(signal, s), on_signal)

    rc, proc = 1, None
    try:
        proc = subprocess.Popen(resolve_cmd(args.cmd), env=env, **({"start_new_session": True} if os.name != "nt" else {}))
        try:
            rc = proc.wait(timeout=args.timeout_s)
        except subprocess.TimeoutExpired:
            print(f"run_clean: таймаут {args.timeout_s:g} с — останавливаю команду")
            kill_tree(proc)
            rc = 124
    except (KeyboardInterrupt, Interrupted):
        print("run_clean: прерван — останавливаю команду и чищу")
        if proc:
            kill_tree(proc)
        rc = 130
    except FileNotFoundError as e:
        print(f"run_clean: команда не найдена: {e}")
        rc = 127
    finally:
        signal.signal(signal.SIGINT, signal.SIG_IGN)  # очистку не прерываем
        ok, res = cleanup(root, meta, base, restore=args.restore_sources, systemp=systemp)
        meta.update(finished=True, pending=res["pending"])
        save(runs_dir(root) / f"{rid}.run.json", meta)
        save(runs_dir(root) / f"{rid}.result.json", res)
        telemetry(root, res)
        if not live_runs(root):
            try:
                sweep(root)  # последний завершившийся дочищает отложенное параллельными прогонами
            except Exception as e:  # чужой незавершённый прогон не должен ронять этот
                print(f"run_clean: дочистка чужих прогонов не удалась: {e}")
        prune_history(root)
    return rc if ok else 3


def audit(args) -> int:
    """Сверка тем, кто шаг не запускал: текущее состояние против базы прогона. Ничего не удаляет."""
    root = repo_root()
    rd = runs_dir(root)
    metas = sorted(rd.glob("*.run.json"), key=lambda p: p.stat().st_mtime) if rd.exists() else []
    metas = [m for m in metas if (not args.skill or load(m)["skill"] == args.skill)
             and (not args.run or load(m)["id"] == args.run)]
    if not metas:
        print("AUDIT: FAIL — нет записи прогона через run_clean (шаг запускали без обёртки)")
        return 3
    meta = load(metas[-1])
    if not meta.get("finished") and pid_alive(meta["pid"]):
        print(f"AUDIT: WAIT — прогон {meta['id']} ещё идёт")
        return 2
    if meta.get("pending"):
        print(f"AUDIT: WAIT — очистка прогона {meta['id']} отложена до конца параллельных прогонов")
        return 2
    res_p = rd / f"{meta['id']}.result.json"
    if res_p.exists() and not load(res_p)["ok"]:
        print(f"AUDIT: прогон {meta['id']} сам завершился с CLEAN: FAIL")
    root = Path(meta.get("root", str(root)))
    base = load(rd / f"{meta['id']}.base.json")
    now = snapshot(root, base.get("deep", []))
    d = diff(base, now)
    trk = tracked(root, d["roots"])
    left = [r for r in d["roots"] if not match(r, meta.get("keep", [])) and r not in trk]
    if (root / meta["run_dir"]).exists():
        left.append(meta["run_dir"])
    delta = total_size(now) - base_size(root, base)
    for r in left:
        print(f"AUDIT: лишнее {r} ({dir_size(path_of(root, r)) / MB:.1f} МБ)")
    for p in [q for q in d["changed_src"] if not match(q, meta.get("keep", []))]:
        print(f"AUDIT: изменён отслеживаемый файл {p} — нарушение, если это не правка задачи после прогона")
    ok = not left and delta <= TOLERANCE_MB * MB
    print(f"AUDIT: {'OK' if ok else 'FAIL'} skill={meta['skill']} run={meta['id']} "
          f"прирост с начала прогона={delta / MB:+.1f} МБ (допуск {TOLERANCE_MB} МБ) лишних путей={len(left)}")
    return 0 if ok else 3


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", line_buffering=True)
        except Exception:
            pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="op", required=True)
    e = sub.add_parser("exec")
    e.add_argument("--skill", required=True)
    e.add_argument("--keep", action="append", default=[],
                   help="каталог результата, который остаётся (отчёт), например tests/reports — без *")
    e.add_argument("--timeout-s", type=float, default=None)
    e.add_argument("--restore-sources", action="store_true", help="откатить отслеживаемые файлы, изменённые прогоном")
    e.add_argument("--quiet", action="store_true", help="при успехе печатать только строку CLEAN")
    e.add_argument("cmd", nargs=argparse.REMAINDER)
    sub.add_parser("sweep")
    a = sub.add_parser("audit")
    a.add_argument("--run")
    a.add_argument("--skill")
    args = ap.parse_args()
    if args.op == "exec":
        global QUIET
        QUIET = args.quiet
        if args.cmd and args.cmd[0] == "--":
            args.cmd = args.cmd[1:]
        if not args.cmd:
            ap.error("нужна команда после --")
        return exec_cmd(args)
    if args.op == "sweep":
        return sweep(repo_root())
    return audit(args)


if __name__ == "__main__":
    sys.exit(main())
