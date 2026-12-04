#!/usr/bin/env python3
"""Поиск endpoint из api/openapi.yaml, не описанных в SRS.

Использование:
    drift_check.py api/openapi.yaml docs/02-requirements.md [docs/decisions/]

Разбирает раздел `paths:` OpenAPI построчно (без внешних библиотек): пути, HTTP-методы, operationId.
Операция считается описанной, если в SRS встречается её путь (с нормализацией `{id}` → любой параметр)
или её operationId. Третий аргумент (каталог ADR) необязателен: операции, упомянутые в ADR, печатаются
как [ADR] и ошибкой не считаются.

Печатает `file:line: message`. exit 1 — есть неописанные операции; exit 0 — иначе.
"""
import re
import sys
from pathlib import Path

METHODS = {"get", "post", "put", "patch", "delete", "head", "options", "trace"}
PARAM = re.compile(r"\{[^}]+\}")


def indent(s: str) -> int:
    return len(s) - len(s.lstrip(" "))


def parse_openapi(path: Path):
    """Возвращает список (line_no, method, path, operationId|None)."""
    ops = []
    lines = path.read_text(encoding="utf-8").splitlines()
    in_paths = False
    paths_indent = None
    cur_path = None
    cur_path_indent = None
    cur_method = None
    cur_method_indent = None
    cur_method_line = None
    cur_op_id = None

    def flush():
        nonlocal cur_method, cur_op_id, cur_method_line
        if cur_path and cur_method:
            ops.append((cur_method_line, cur_method, cur_path, cur_op_id))
        cur_method, cur_op_id, cur_method_line = None, None, None

    for n, raw in enumerate(lines, 1):
        line = raw.split("#", 1)[0].rstrip() if not raw.lstrip().startswith("#") else ""
        if not line.strip():
            continue
        ind = indent(line)
        key = line.strip()
        if not in_paths:
            if key == "paths:" and ind == 0:
                in_paths = True
                paths_indent = 0
            continue
        if ind <= paths_indent and not key.startswith("/"):
            flush()
            break  # раздел paths закончился
        if key.startswith("/") and key.endswith(":"):
            flush()
            cur_path = key[:-1].strip("'\"")
            cur_path_indent = ind
            continue
        if cur_path is not None and cur_path_indent is not None and ind > cur_path_indent:
            name = key.rstrip(":").lower()
            if key.endswith(":") and name in METHODS and (cur_method_indent is None or ind == cur_method_indent):
                flush()
                cur_method, cur_method_indent, cur_method_line = name, ind, n
                continue
            if cur_method and key.startswith("operationId:"):
                cur_op_id = key.split(":", 1)[1].strip().strip("'\"")
    flush()
    return ops


def path_regex(p: str) -> re.Pattern:
    """`/users/{id}/orders` → regex, допускающий любой параметр в фигурных скобках или `:id`."""
    parts = PARAM.split(p)
    pattern = r"(?:\{[^}]+\}|:\w+|<[^>]+>)".join(re.escape(x) for x in parts)
    return re.compile(pattern + r"(?![\w/])")


def mentioned(text: str, method: str, path: str, op_id):
    if op_id and re.search(r"\b" + re.escape(op_id) + r"\b", text):
        return True
    rx = path_regex(path)
    for m in rx.finditer(text):
        # если в SRS указан метод рядом с путём — он должен совпасть; если метода нет — путь считается покрытым
        window = text[max(0, m.start() - 12):m.start()].upper()
        found_methods = [mm for mm in METHODS if mm.upper() in window]
        if not found_methods or method.upper() in window:
            return True
    return False


def main(argv):
    if len(argv) not in (3, 4):
        print(__doc__)
        return 2
    spec, srs = Path(argv[1]), Path(argv[2])
    for p in (spec, srs):
        if not p.is_file():
            print(f"{p}:0: файл не найден")
            return 1
    adr_text = ""
    if len(argv) == 4 and Path(argv[3]).is_dir():
        adr_text = "\n".join(f.read_text(encoding="utf-8") for f in sorted(Path(argv[3]).glob("ADR-*.md")))

    ops = parse_openapi(spec)
    if not ops:
        print(f"{spec}:0: не найден раздел paths или в нём нет операций")
        return 1
    srs_text = srs.read_text(encoding="utf-8")

    errors = 0
    rows = []
    for line, method, path, op_id in ops:
        in_srs = mentioned(srs_text, method, path, op_id)
        in_adr = bool(adr_text) and mentioned(adr_text, method, path, op_id)
        if in_srs:
            status = "SRS"
        elif in_adr:
            status = "ADR"
            print(f"{spec}:{line}: {method.upper()} {path} ({op_id or '—'}) не в SRS, покрыт ADR [ADR]")
        else:
            status = "НЕТ"
            errors += 1
            print(f"{spec}:{line}: {method.upper()} {path} ({op_id or '—'}) не описан в SRS [ERROR]")
        rows.append((method.upper(), path, op_id or "—", status))

    print()
    print("| Метод | Путь | operationId | В SRS |")
    print("|---|---|---|---|")
    for r in rows:
        print("| " + " | ".join(r) + " |")
    print()
    print(f"Операций: {len(ops)}; не описано: {errors}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
