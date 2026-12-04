#!/usr/bin/env python3
"""Проверка: новые зависимости и конфиги в diff упомянуты в ADR.

Использование:
    adr_guard.py [--base <ref>] [--from-file <unified diff>] <каталог docs/decisions/>

Источник diff: `git diff <base>...HEAD` (по умолчанию base = origin/main, затем main) или файл.
Ищет:
  * новые зависимости — добавленные строки в go.mod (require), requirements*.txt, pyproject.toml
    ([project].dependencies / [tool.poetry.dependencies]), package.json (dependencies/devDependencies);
  * новые конфиги — файлы, добавленные целиком (`new file mode`) с расширениями
    .yml .yaml .toml .ini .json .env.example, Dockerfile*, а также любые новые файлы в infra/ и .github/.
Находка считается покрытой, если её имя (пакет без версии; для файла — имя файла или путь) встречается
хотя бы в одном docs/decisions/ADR-*.md.

Пропускаются: lock-файлы, бинарные файлы, артефакты прогонов tests/reports/**. Вывод git и файл diff
читаются как UTF-8 с заменой недекодируемых байтов (логи тестов в cp1251/UTF-16 не роняют проверку).

Печатает `file:line: message`; exit 1 при непокрытых находках, exit 2 при ошибке входа (нет base, файл
не читается), exit 0 иначе; пустой diff — exit 0 с явной строкой.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

DEP_FILES = re.compile(r"(^|/)(go\.mod|requirements[^/]*\.txt|pyproject\.toml|package\.json|Cargo\.toml|pom\.xml|build\.gradle(\.kts)?|Gemfile|composer\.json|[^/]+\.csproj)$")
CONFIG_EXT = re.compile(r"\.(ya?ml|toml|ini|json|env\.example)$|(^|/)Dockerfile[^/]*$", re.IGNORECASE)
CONFIG_DIRS = ("infra/", ".github/")
IGNORE_FILES = re.compile(r"(^|/)(package-lock\.json|go\.sum|poetry\.lock|uv\.lock|yarn\.lock|pnpm-lock\.yaml|Cargo\.lock)$")
# Артефакты прогонов (логи, отчёты) — не зависимости и не конфиги; их кодировка произвольна.
SKIP_PATHSPECS = ("tests/reports/**",)
SKIP_PATHS = re.compile(r"^tests/reports/")


def git_diff(base):
    """Diff `<ref>...HEAD`, декодированный как UTF-8 с заменой (логи тестов бывают в cp1251/UTF-16).

    Пути из SKIP_PATHS исключаются pathspec-ом, бинарные файлы git сводит к строке
    `Binary files ... differ` (в parse_diff они пропускаются).
    """
    refs = [base] if base else ["origin/main", "main"]
    excludes = [f":(exclude){p}" for p in SKIP_PATHSPECS]
    last_err = ""
    for ref in refs:
        r = subprocess.run(
            ["git", "-c", "core.quotepath=off", "diff", f"{ref}...HEAD", "--", ".", *excludes],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        if r.returncode == 0:
            return r.stdout or ""
        last_err = (r.stderr or "").strip().splitlines()[:1]
    print(f"git:0: не удалось получить diff {'/'.join(refs)}...HEAD (нет base-ветки?) {last_err}")
    sys.exit(2)


def parse_diff(text):
    """Возвращает список файлов: (path, is_new, [(line_no, added_line)])."""
    files = []
    cur = None
    new_line_no = 0
    for raw in text.splitlines():
        if raw.startswith("diff --git"):
            m = re.match(r"diff --git a/(.+?) b/(.+)$", raw)
            path = m.group(2) if m else raw
            if SKIP_PATHS.search(path):
                cur = None  # артефакт прогона — пропускается целиком
                continue
            cur = {"path": path, "new": False, "added": [], "binary": False}
            files.append(cur)
        elif cur is None:
            continue
        elif raw.startswith("new file mode"):
            cur["new"] = True
        elif raw.startswith(("Binary files ", "GIT binary patch")):
            cur["binary"] = True
        elif raw.startswith("@@"):
            m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", raw)
            new_line_no = int(m.group(1)) - 1 if m else 0
        elif raw.startswith("+") and not raw.startswith("+++"):
            new_line_no += 1
            cur["added"].append((new_line_no, raw[1:]))
        elif raw.startswith("-") and not raw.startswith("---"):
            pass
        else:
            new_line_no += 1
    return [f for f in files if not f["binary"]]


def deps_from(path, added):
    """Имена новых зависимостей из добавленных строк файла зависимостей."""
    deps = []
    name = path.rsplit("/", 1)[-1]
    for ln, line in added:
        s = line.strip()
        if not s or s.startswith(("#", "//")):
            continue
        if name == "go.mod":
            m = re.match(r"(?:require\s+)?([\w.\-]+\.[\w.\-]+/[\w./\-]+)\s+v", s)
            if m:
                deps.append((ln, m.group(1)))
        elif name.startswith("requirements"):
            m = re.match(r"([A-Za-z0-9][A-Za-z0-9._\-]*)", s)
            if m and not s.startswith("-"):
                deps.append((ln, m.group(1)))
        elif name == "pyproject.toml":
            m = re.match(r'"?([A-Za-z0-9][A-Za-z0-9._\-]*)\s*[><=!~\[]', s) or re.match(r'"([A-Za-z0-9][A-Za-z0-9._\-]*)"\s*,?$', s)
            if m and m.group(1).lower() not in {"python", "name", "version", "requires", "build-backend"}:
                deps.append((ln, m.group(1)))
            m2 = re.match(r"([A-Za-z0-9][A-Za-z0-9._\-]*)\s*=\s*[\"^~>=<\d{]", s)
            if m2 and m2.group(1).lower() not in {"python", "name", "version", "description", "readme", "authors"}:
                deps.append((ln, m2.group(1)))
        elif name == "Cargo.toml":
            m = re.match(r"([A-Za-z0-9][A-Za-z0-9_\-]*)\s*=\s*[\"{]", s)
            if m and m.group(1) not in {"name", "version", "edition", "authors", "description", "license", "rust-version", "resolver", "members"}:
                deps.append((ln, m.group(1)))
        elif name == "pom.xml":
            m = re.search(r"<artifactId>([^<]+)</artifactId>", s)
            if m:
                deps.append((ln, m.group(1)))
        elif name.startswith("build.gradle"):
            m = re.match(r"(?:implementation|api|compileOnly|runtimeOnly|testImplementation)\s*\(?\s*[\"']([^\"':]+:[^\"':]+)", s)
            if m:
                deps.append((ln, m.group(1)))
        elif name == "Gemfile":
            m = re.match(r"gem\s+[\"']([^\"']+)", s)
            if m:
                deps.append((ln, m.group(1)))
        elif name.endswith(".csproj"):
            m = re.search(r'<PackageReference\s+Include="([^"]+)"', s)
            if m:
                deps.append((ln, m.group(1)))
        elif name in ("package.json", "composer.json"):
            m = re.match(r'"((?:@[\w.\-]+/)?[\w.\-]+)"\s*:\s*"[^"]*"\s*,?$', s)
            if m and m.group(1) not in {"name", "version", "description", "main", "type", "license", "private", "author", "scripts"}:
                deps.append((ln, m.group(1)))
    return deps


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base")
    ap.add_argument("--from-file")
    ap.add_argument("decisions", nargs="?", default="docs/decisions")
    args = ap.parse_args(argv[1:])
    if hasattr(sys.stdout, "reconfigure"):  # консоль Windows (cp1251/cp866) не должна ломать вывод
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    adr_dir = Path(args.decisions)
    adr_text = ""
    if adr_dir.is_dir():
        adr_text = "\n".join(f.read_text(encoding="utf-8") for f in sorted(adr_dir.glob("ADR-*.md")))
    else:
        print(f"{adr_dir}:0: каталог ADR не найден — любая находка будет ошибкой")

    if args.from_file:
        try:
            diff = Path(args.from_file).read_bytes().decode("utf-8", errors="replace")
        except OSError as e:
            print(f"{args.from_file}:0: не удалось прочитать diff: {e}")
            return 2
    else:
        diff = git_diff(args.base)
    if not diff.strip():
        print("diff:0: пустой diff — новых зависимостей и конфигов нет")
        print("\nНаходок: 0; без ADR: 0")
        return 0
    files = parse_diff(diff)

    findings = []  # (file, line, kind, name)
    for f in files:
        path = f["path"]
        if IGNORE_FILES.search(path):
            continue
        if DEP_FILES.search(path):
            for ln, dep in deps_from(path, f["added"]):
                findings.append((path, ln, "зависимость", dep))
        if f["new"] and (CONFIG_EXT.search(path) or path.startswith(CONFIG_DIRS)):
            if not DEP_FILES.search(path):
                findings.append((path, 1, "конфиг", path))

    errors = 0
    for path, ln, kind, name in findings:
        base = name.rsplit("/", 1)[-1]
        covered = re.search(re.escape(name), adr_text) or (kind == "конфиг" and re.search(re.escape(base), adr_text))
        if covered:
            print(f"{path}:{ln}: {kind} {name} — покрыт ADR [OK]")
        else:
            print(f"{path}:{ln}: {kind} {name} не упомянут ни в одном docs/decisions/ADR-*.md [ERROR]")
            errors += 1
    print(f"\nНаходок: {len(findings)}; без ADR: {errors}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
