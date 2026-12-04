#!/usr/bin/env python3
"""Аудит тестов: ищет тесты без утверждений, пустые тесты и тесты с замоканным тестируемым объектом.

Использование: test_audit.py <tests-dir | file> [...]
Поддержка по расширению: .go (_test.go), .py (test_*.py, *_test.py), .ts/.tsx/.js/.jsx (*.test.*, *.spec.*).
Печатает `file:line: message`; exit 1 при наличии проблем, иначе exit 0.
Другой стек: если поддерживаемых тестов нет, а есть исходники другого языка (.rs .java .kt .cs .rb .php .swift
.cpp .c …), печатает `UNSUPPORTED: <ext>` и выходит с exit 3. Переопределение: если в текущем каталоге есть
.claude/skills/stack-profile/test_audit.sh, он запускается после встроенной проверки с теми же путями
(UNSUPPORTED тогда не печатается); итог — exit 1 при проблемах встроенной проверки, иначе exit скрипта профиля.

Эвристика «замокан тестируемый объект»:
  Python — patch("a.b.func") и прямой вызов func(...) в том же тесте, либо patch модуля,
           из которого тестовый файл импортирует вызываемую функцию;
  TS/JS  — jest.mock/vi.mock(модуль) и прямой вызов импортированного из него имени в тесте;
  Go     — Mock<Ident>/mock<Pkg> где <Ident> вызывается как <pkg>.<Ident> в том же тесте
           или совпадает с именем тестируемого пакета.
"""
import os
import re
import shutil
import subprocess
import sys

EXIT_UNSUPPORTED = 3
OVERRIDE = os.path.join(".claude", "skills", "stack-profile", "test_audit.sh")
OTHER_SRC_EXT = {".rs", ".java", ".kt", ".kts", ".cs", ".fs", ".rb", ".php", ".swift", ".cpp", ".cc", ".cxx",
                 ".hpp", ".c", ".h", ".m", ".scala", ".dart", ".ex", ".exs", ".erl", ".hs", ".clj", ".lua", ".zig"}
SKIP_DIRS = {"node_modules", ".git", "__pycache__", "vendor", ".venv", "venv", "target", "build", "dist", "bin",
             "obj", ".gradle", ".pipeline-tmp"}

PY_ASSERT = re.compile(r"\bassert\b|\.assert_|\bpytest\.raises\b|\bself\.assert|\bexpect\(|\bassertRaises")
GO_ASSERT = re.compile(r"\bt\.(Error|Errorf|Fatal|Fatalf|Fail|FailNow)\b|\b(assert|require)\.\w+\(|\bis\.\w+\(|\bExpect\(")
TS_ASSERT = re.compile(r"\bexpect\(|\bassert\.\w+\(|\bassert\(|\bshould\b")

PY_SKIP = re.compile(r"pytest\.skip\(|@pytest\.mark\.skip\b|unittest\.skip|self\.skipTest")
GO_SKIP = re.compile(r"\bt\.(Skip|Skipf|SkipNow)\(")
TS_SKIP = re.compile(r"\b(test|it|describe)\.skip\(|\bxit\(|\bxtest\(|\bxdescribe\(")


def rel(path: str) -> str:
    return os.path.relpath(path) if os.path.isabs(path) else path


# ---------------------------------------------------------------- Python
def py_imports(text: str) -> dict[str, str]:
    """имя → модуль для `from mod import name` и `import mod`."""
    names: dict[str, str] = {}
    for m in re.finditer(r"^from\s+([\w.]+)\s+import\s+(.+)$", text, re.M):
        mod, imported = m.group(1), m.group(2)
        imported = imported.strip("()\\ ")
        for part in imported.split(","):
            part = part.strip()
            if not part:
                continue
            alias = part.split(" as ")[-1].strip()
            names[alias] = mod
    for m in re.finditer(r"^import\s+([\w.]+)(?:\s+as\s+(\w+))?$", text, re.M):
        mod, alias = m.group(1), m.group(2)
        names[alias or mod.split(".")[0]] = mod
    return names


def audit_python(path: str, text: str) -> list[str]:
    problems: list[str] = []
    lines = text.splitlines()
    imports = py_imports(text)
    i = 0
    while i < len(lines):
        m = re.match(r"^(\s*)(?:async\s+)?def\s+(test\w*)\s*\(", lines[i])
        if not m:
            i += 1
            continue
        indent, name, start = len(m.group(1)), m.group(2), i
        j = i + 1
        body: list[str] = []
        while j < len(lines):
            ln = lines[j]
            if ln.strip() and (len(ln) - len(ln.lstrip())) <= indent and not ln.lstrip().startswith(")"):
                break
            body.append(ln)
            j += 1
        # отрезаем многострочную сигнатуру до ':'
        sig_end = 0
        depth = lines[i].count("(") - lines[i].count(")")
        while depth > 0 and sig_end < len(body):
            depth += body[sig_end].count("(") - body[sig_end].count(")")
            sig_end += 1
        body = body[sig_end:]
        code = [b for b in body if b.strip() and not b.strip().startswith("#")]
        code_text = "\n".join(code)
        # докстринг
        stripped_code = re.sub(r'^\s*("""|\'\'\')[\s\S]*?\1\s*', "", code_text, count=1, flags=re.M)
        statements = [c for c in stripped_code.splitlines() if c.strip() and c.strip() not in ("pass", "...", "return")]
        loc = f"{rel(path)}:{start + 1}"
        deco = "\n".join(lines[max(0, start - 3):start])
        if not statements or PY_SKIP.search(stripped_code) or PY_SKIP.search(deco):
            if not statements:
                problems.append(f"{loc}: пустой тест {name}")
            else:
                problems.append(f"{loc}: тест {name} пропускается (skip) — нужна причина и ссылка на задачу")
        elif not PY_ASSERT.search(stripped_code):
            problems.append(f"{loc}: тест {name} без assert/expect")
        # мок тестируемого объекта
        for pm in re.finditer(r"patch(?:\.object)?\(\s*[\"']([\w.]+)[\"']", code_text):
            target = pm.group(1)
            func = target.split(".")[-1]
            module = ".".join(target.split(".")[:-1])
            called = re.search(rf"(?<![\w.]){re.escape(func)}\s*\(", stripped_code)
            imported_from_module = any(
                mod == module or mod == target for mod in imports.values()
            ) and any(
                re.search(rf"(?<![\w.]){re.escape(alias)}\s*\(", stripped_code)
                for alias, mod in imports.items() if mod in (module, target)
            )
            if called or imported_from_module:
                problems.append(
                    f"{loc}: тест {name} мокает тестируемый объект: patch(\"{target}\") и прямой вызов в том же тесте"
                )
        i = j
    return problems


# ---------------------------------------------------------------- Go
def go_funcs(text: str):
    """Итератор (name, start_line, body_text) по func TestXxx(t *testing.T)."""
    for m in re.finditer(r"^func\s+(Test\w*)\s*\([^)]*\*testing\.T\)\s*\{", text, re.M):
        start = text[: m.start()].count("\n")
        depth, k = 1, m.end()
        while k < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[k], 0)
            k += 1
        yield m.group(1), start, text[m.end():k - 1]


def audit_go(path: str, text: str) -> list[str]:
    problems: list[str] = []
    pkg_m = re.search(r"^package\s+(\w+)", text, re.M)
    pkg = pkg_m.group(1).removesuffix("_test") if pkg_m else ""
    for name, start, body in go_funcs(text):
        loc = f"{rel(path)}:{start + 1}"
        code = "\n".join(l for l in body.splitlines() if l.strip() and not l.strip().startswith("//"))
        if not code.strip():
            problems.append(f"{loc}: пустой тест {name}")
            continue
        if GO_SKIP.search(code) and len(code.splitlines()) <= 2:
            problems.append(f"{loc}: тест {name} пропускается (t.Skip) — нужна причина и ссылка на задачу")
            continue
        if not GO_ASSERT.search(code):
            problems.append(f"{loc}: тест {name} без t.Error/t.Fatal/assert/require")
        mocked = set()
        if pkg and re.search(rf"(?i)\bmock_?{re.escape(pkg)}\w*\b", code):
            mocked.add(pkg)
        for mm in re.finditer(r"\b(?:New)?[Mm]ock([A-Z]\w*)\b", code):
            ident = mm.group(1)
            if re.search(rf"\b{re.escape(pkg)}\.{re.escape(ident)}\b", code) if pkg else False:
                mocked.add(ident)
        for ident in sorted(mocked):
            problems.append(f"{loc}: тест {name} мокает тестируемый объект: Mock{ident} из пакета {pkg}")
    return problems


# ---------------------------------------------------------------- TS/JS
def ts_imports(text: str) -> dict[str, list[str]]:
    """модуль → список импортированных имён."""
    res: dict[str, list[str]] = {}
    for m in re.finditer(r"^import\s+(.+?)\s+from\s+[\"']([^\"']+)[\"']", text, re.M):
        spec, mod = m.group(1), m.group(2)
        names = []
        spec = spec.replace("type ", "")
        inner = re.search(r"\{([^}]*)\}", spec)
        if inner:
            for part in inner.group(1).split(","):
                part = part.strip()
                if part:
                    names.append(part.split(" as ")[-1].strip())
        rest = re.sub(r"\{[^}]*\}", "", spec).replace(",", " ").split()
        for r in rest:
            if r not in ("*", "as"):
                names.append(r)
        res.setdefault(mod, []).extend(names)
    for m in re.finditer(r"(?:const|let|var)\s+(?:\{([^}]*)\}|(\w+))\s*=\s*require\(\s*[\"']([^\"']+)[\"']\s*\)", text):
        names = []
        if m.group(1):
            names = [p.strip().split(":")[-1].strip() for p in m.group(1).split(",") if p.strip()]
        elif m.group(2):
            names = [m.group(2)]
        res.setdefault(m.group(3), []).extend(names)
    return res


def ts_tests(text: str):
    for m in re.finditer(r"\b(?:test|it)(?:\.(?:only|skip|each\([^)]*\)))?\s*\(\s*([\"'`])(.+?)\1\s*,", text):
        start = text[: m.start()].count("\n")
        # ищем начало тела: первая '{' после '=>' или 'function'
        k = m.end()
        body_start = text.find("{", k)
        arrow = text.find("=>", k)
        if arrow != -1 and arrow < body_start and text[arrow + 2:body_start].strip():
            # стрелочная функция без фигурных скобок — тело до закрывающей ')'
            yield m.group(2), start, text[arrow + 2: text.find(")", arrow)]
            continue
        if body_start == -1:
            continue
        depth, j = 1, body_start + 1
        while j < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[j], 0)
            j += 1
        yield m.group(2), start, text[body_start + 1: j - 1]


def audit_ts(path: str, text: str) -> list[str]:
    problems: list[str] = []
    imports = ts_imports(text)
    mocked_mods = set(re.findall(r"\b(?:jest|vi)\.mock\(\s*[\"']([^\"']+)[\"']", text))
    base = re.sub(r"\.(test|spec)\.(ts|tsx|js|jsx|mjs)$", "", os.path.basename(path))
    for name, start, body in ts_tests(text):
        loc = f"{rel(path)}:{start + 1}"
        code = "\n".join(l for l in body.splitlines() if l.strip() and not l.strip().startswith("//"))
        if not code.strip():
            problems.append(f"{loc}: пустой тест \"{name}\"")
            continue
        if not TS_ASSERT.search(code):
            problems.append(f"{loc}: тест \"{name}\" без expect/assert")
        for mod in mocked_mods:
            names = imports.get(mod, [])
            same_basename = os.path.basename(mod) == base
            called = [n for n in names if re.search(rf"(?<![\w.]){re.escape(n)}\s*\(", code)]
            used = [n for n in names if re.search(rf"\b{re.escape(n)}\b", code)]
            if called or (same_basename and used):
                problems.append(
                    f"{loc}: тест \"{name}\" мокает тестируемый модуль {mod} и вызывает из него: {', '.join(called) or ', '.join(used)}"
                )
    for m in TS_SKIP.finditer(text):
        line = text[: m.start()].count("\n") + 1
        problems.append(f"{rel(path)}:{line}: пропущенный тест ({m.group(0).strip('(')}) — нужна причина и ссылка на задачу")
    return problems


# ---------------------------------------------------------------- main
def is_test_file(path: str) -> str | None:
    b = os.path.basename(path)
    if b.endswith("_test.go"):
        return "go"
    if b.endswith(".py") and (b.startswith("test_") or b.endswith("_test.py")):
        return "py"
    if re.search(r"\.(test|spec)\.(ts|tsx|js|jsx|mjs)$", b):
        return "ts"
    return None


def collect(paths: list[str]) -> list[str]:
    files: list[str] = []
    for p in paths:
        if os.path.isfile(p):
            files.append(p)
        else:
            for root, dirs, names in os.walk(p):
                dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
                for n in sorted(names):
                    files.append(os.path.join(root, n))
    return files


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: test_audit.py <tests-dir|file> [...]", file=sys.stderr)
        return 2
    problems: list[str] = []
    checked = 0
    for f in collect(argv[1:]):
        kind = is_test_file(f)
        if not kind:
            continue
        try:
            with open(f, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError as exc:
            problems.append(f"{rel(f)}:0: не удалось прочитать: {exc}")
            continue
        checked += 1
        problems.extend({"py": audit_python, "go": audit_go, "ts": audit_ts}[kind](f, text))
    for p in problems:
        print(p)
    if os.path.isfile(OVERRIDE):
        print(f"== {OVERRIDE} (stack-profile) ==", flush=True)
        rc = subprocess.call([shutil.which("bash") or "bash", OVERRIDE, *argv[1:]])
        if problems:
            return 1
        print(f"{'OK' if rc == 0 else 'FAIL'}: встроенная проверка — {checked} файлов без проблем; {OVERRIDE} — exit {rc}")
        return rc
    if problems:
        return 1
    if checked == 0:
        other = other_languages(argv[1:])
        if other:
            print(f"UNSUPPORTED: {' '.join(other)} — задайте команды в .claude/skills/stack-profile "
                  f"(test_audit.sh); встроенная проверка знает только Go/Python/TS/JS")
            return EXIT_UNSUPPORTED
    print(f"OK: проверено тестовых файлов — {checked}, проблем нет")
    return 0


def other_languages(paths: list[str]) -> list[str]:
    """Расширения исходников неподдерживаемых языков в переданных путях и в текущем каталоге (корне)."""
    found: set[str] = set()
    for f in collect([*paths, "."]):
        ext = os.path.splitext(f)[1].lower()
        if ext in OTHER_SRC_EXT:
            found.add(ext)
    return sorted(found)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
