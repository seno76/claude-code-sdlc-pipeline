#!/usr/bin/env python3
"""Проверка границ задачи перед сдачей.

Использование: diff_guard.py <tasks/T-NNN.md> [--base main] [--diff-file <file>] [--root <dir>]

1. Сравнивает `git diff --name-only <base>...HEAD` со списком из раздела «## Файлы» задачи
   (разрешены также tests/** и docs/02-traceability.csv).
2. В изменённых файлах ищет //nolint, # noqa, eslint-disable, @ts-ignore без комментария-причины
   в той же строке.
3. Ищет TODO/FIXME, упоминающие тесты.
4. Временное не коммитится (scripts/tmp_mark.py): отказ, если в diff есть добавленный путь с
   `.agtmp` или добавленная строка с маркером временного файла (слово AGENT-TMP или ключ JSON _agent_tmp).
   Файлы самого соглашения (скрипты, правила, скиллы, агенты) упоминают маркер текстом — исключены из проверки строк.

--diff-file: взять список изменённых файлов из файла (по одному в строке) вместо git — для
самопроверки скрипта без репозитория. --root: корень репозитория (по умолчанию cwd).
Печатает проблемы `file:line: message`; exit 1 при наличии проблем.
"""
import fnmatch
import os
import re
import subprocess
import sys

ALWAYS_ALLOWED = ["tests/**", "docs/02-traceability.csv"]
TEXT_EXT = {".go", ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".vue", ".svelte", ".rs",
            ".java", ".kt", ".cs", ".rb", ".php", ".sh", ".yaml", ".yml", ".toml", ".json", ".md"}

SUPPRESS_PATTERNS = [
    # (regex подавления, regex «есть причина» применительно к остатку строки после подавления)
    (re.compile(r"//\s*nolint(?::[\w,]+)?"), re.compile(r"//\s*\S.{3,}")),
    (re.compile(r"#\s*noqa(?::\s*[\w,]+)?"), re.compile(r"#\s*\S.{3,}")),
    (re.compile(r"eslint-disable(?:-next-line|-line)?(?:\s+[\w@/\-,\s]+)?"), re.compile(r"--\s*\S.{3,}")),
    (re.compile(r"@ts-ignore"), re.compile(r"\S.{3,}")),
]
TODO_TEST_RE = re.compile(r"(TODO|FIXME|XXX)[^\n]*?(тест|test)", re.IGNORECASE)
AGTMP_NAME_RE = re.compile(r"\.agtmp(?=\.|/|$)", re.IGNORECASE)
TMP_LINE_RE = re.compile(r"AGENT-TMP|\"_agent_tmp\"\s*:")
# файлы соглашения о временных файлах: маркер в них — текст правила, а не пометка
TMP_CONVENTION_RE = re.compile(
    r"^(scripts/tmp_mark\.py|scripts/run_clean\.py|"
    r"\.claude/skills/self-check/scripts/diff_guard\.py|CLAUDE\.md|docs/approvals\.md|"
    r"\.claude/skills/.+/references/temp-files\.md|\.claude/skills/.+/SKILL\.md|\.claude/agents/[^/]+\.md)$")


def parse_files_section(task_path: str) -> list[str]:
    with open(task_path, encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    patterns: list[str] = []
    in_section = False
    in_code = False
    for ln in lines:
        stripped = ln.strip()
        if stripped.startswith("## "):
            if in_section:
                break
            in_section = stripped.lstrip("# ").lower().startswith("файлы")
            continue
        if not in_section:
            continue
        if stripped.startswith("```"):
            in_code = not in_code
            continue
        if not stripped or stripped.startswith("<!--"):
            continue
        item = stripped
        if not in_code:
            if not re.match(r"^[-*]\s+|^\d+\.\s+", item):
                continue
            item = re.sub(r"^[-*]\s+|^\d+\.\s+", "", item)
        item = item.strip("`").split(" — ")[0].split(" (")[0].strip().strip("`")
        if item:
            patterns.append(item)
    return patterns


def match(path: str, pattern: str) -> bool:
    if path == pattern:
        return True
    if pattern.endswith("/**"):
        return path.startswith(pattern[:-3] + "/")
    if pattern.endswith("/"):
        return path.startswith(pattern)
    return fnmatch.fnmatch(path, pattern)


def changed_files(base: str, root: str, diff_file: str | None) -> list[str]:
    if diff_file:
        with open(diff_file, encoding="utf-8") as fh:
            return [ln.strip() for ln in fh if ln.strip()]
    res = subprocess.run(
        ["git", "diff", "--name-only", f"{base}...HEAD"],
        cwd=root, capture_output=True, text=True,
    )
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or "git diff завершился с ошибкой")
    return [ln.strip() for ln in res.stdout.splitlines() if ln.strip()]


def _git_diff(args: list[str], root: str) -> str:
    res = subprocess.run(["git", "diff", *args], cwd=root, capture_output=True, text=True,
                         encoding="utf-8", errors="replace")
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or "git diff завершился с ошибкой")
    return res.stdout


def added_tmp_lines(base: str, root: str) -> list[str]:
    """Добавленные строки с маркером временного файла (кроме файлов соглашения)."""
    problems: list[str] = []
    path, no = None, 0
    for ln in _git_diff(["-U0", "--no-color", "--no-ext-diff", f"{base}...HEAD"], root).splitlines():
        if ln.startswith("+++ "):
            path = ln[6:] if ln.startswith("+++ b/") else None
            continue
        m = re.match(r"^@@ -\S+ \+(\d+)", ln)
        if m:
            no = int(m.group(1))
            continue
        if ln.startswith("+") and path:
            if not TMP_CONVENTION_RE.match(path) and TMP_LINE_RE.search(ln):
                problems.append(f"{path}:{no}: строка-маркер временного файла (AGENT-TMP) в коммите — временное "
                                f"не коммитится: удалите файл/строку или перенесите данные `tmp_mark.py promote`")
            no += 1
    return problems


def tmp_problems(changed: list[str], base: str, root: str, diff_file: str | None) -> list[str]:
    """Помеченное временное (.agtmp в имени, маркер внутри) не попадает в коммит."""
    if diff_file:
        paths = changed
    else:  # без удалённых: удаление временного файла из ветки — исправление, а не нарушение
        paths = [ln.strip() for ln in _git_diff(["--name-only", "--diff-filter=d", f"{base}...HEAD"], root).splitlines()
                 if ln.strip()]
    problems = [f"{p}:0: временный файл (.agtmp) в diff — временное не коммитится: удалите "
                f"(`python3 scripts/tmp_mark.py clean --task T-NNN`) или перенесите `tmp_mark.py promote`"
                for p in paths if AGTMP_NAME_RE.search(p)]
    if not diff_file:
        problems += added_tmp_lines(base, root)
    return problems


def scan_file(path: str, root: str) -> list[str]:
    problems: list[str] = []
    full = os.path.join(root, path)
    if not os.path.isfile(full) or os.path.splitext(path)[1] not in TEXT_EXT:
        return problems
    try:
        with open(full, encoding="utf-8", errors="replace") as fh:
            for no, ln in enumerate(fh, start=1):
                for sup_re, reason_re in SUPPRESS_PATTERNS:
                    m = sup_re.search(ln)
                    if m:
                        rest = ln[m.end():]
                        if not reason_re.search(rest):
                            problems.append(
                                f"{path}:{no}: подавление линтера без причины: {m.group(0).strip()}"
                            )
                if TODO_TEST_RE.search(ln):
                    problems.append(f"{path}:{no}: TODO про тест — напиши тест или вынеси в docs/tech-debt.md")
    except OSError as exc:
        problems.append(f"{path}:0: не удалось прочитать: {exc}")
    return problems


def main(argv: list[str]) -> int:
    for s in (sys.stdout, sys.stderr):  # консоль Windows cp1251: вывод в utf-8
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    args = argv[1:]
    if not args:
        print(__doc__, file=sys.stderr)
        return 2
    task_path = args[0]
    base, diff_file, root = "main", None, os.getcwd()
    i = 1
    while i < len(args):
        if args[i] == "--base" and i + 1 < len(args):
            base = args[i + 1]; i += 2
        elif args[i] == "--diff-file" and i + 1 < len(args):
            diff_file = args[i + 1]; i += 2
        elif args[i] == "--root" and i + 1 < len(args):
            root = args[i + 1]; i += 2
        else:
            print(f"неизвестный аргумент: {args[i]}", file=sys.stderr)
            return 2

    task_id_m = re.search(r"T-\d{3}", os.path.basename(task_path))
    task_id = task_id_m.group(0) if task_id_m else os.path.basename(task_path)

    problems: list[str] = []
    allowed = parse_files_section(task_path)
    if not allowed:
        problems.append(f"{task_path}:0: раздел «## Файлы» пуст или не найден")
    allowed_all = allowed + ALWAYS_ALLOWED

    try:
        changed = changed_files(base, root, diff_file)
    except RuntimeError as exc:
        print(f"{task_path}:0: {exc}")
        return 1

    for f in changed:
        if not any(match(f, p) for p in allowed_all):
            problems.append(f"{f}:0: файл изменён, но не входит в раздел «Файлы» задачи {task_id}")
        problems.extend(scan_file(f, root))
    try:
        problems.extend(tmp_problems(changed, base, root, diff_file))
    except RuntimeError as exc:
        problems.append(f"{task_path}:0: проверка временных файлов: {exc}")

    for p in problems:
        print(p)
    if problems:
        return 1
    print(f"{task_path}: OK ({len(changed)} файлов в diff)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
