#!/usr/bin/env python3
"""Поиск «магических чисел» и цветов вне файла токенов.

Использование:
  check_magic_numbers.py <file-or-dir> [--tokens <path> ...] [--ext css,scss,tsx,jsx,vue,svelte,html]

Ищет в css/scss/tsx/jsx/vue/svelte/html:
  - размеры с единицами px/rem/em (кроме 0, 1px, 100%, значений внутри var()/calc с токенами);
  - hex-цвета (#abc, #aabbcc, #aabbccdd), rgb()/rgba()/hsl()/hsla();
  - max-width медиазапросы (десктоп-first).
Файлы, указанные в --tokens (и файлы с именем, содержащим «tokens»), пропускаются.
Печатает file:line: message. exit 1 при находках, exit 0 иначе.
Нет ни одного веб-файла (нативный UI) — печатает «N/A: not applicable: no web UI files» и exit 0.
"""
import argparse
import os
import re
import sys

DEFAULT_EXT = ("css", "scss", "sass", "less", "tsx", "jsx", "vue", "svelte", "html")

HEX_RE = re.compile(r"(?<![\w&])#(?:[0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})\b")
FUNC_COLOR_RE = re.compile(r"\b(?:rgba?|hsla?)\s*\(")
UNIT_RE = re.compile(r"(?<![\w.\-])(-?\d*\.?\d+)(px|rem|em)\b")
MAX_WIDTH_MQ_RE = re.compile(r"@media[^{]*\(\s*max-width\s*:")
URL_RE = re.compile(r"url\([^)]*\)")
VAR_RE = re.compile(r"var\(--[^)]*\)")
IMPORT_RE = re.compile(r"^\s*(import|export)\b|^\s*//|^\s*\*|^\s*/\*")
ALLOWED_VALUES = {("0", "px"), ("0", "rem"), ("0", "em"), ("1", "px"), ("-1", "px")}
# в tsx/jsx/vue размеры ищем только в строковых литералах и style-объектах, чтобы не ловить "1em" в прозе редко;
# практически: проверяем все строки, кроме комментариев/импортов.


def is_token_file(path, token_paths):
    ap = os.path.abspath(path)
    if any(ap == os.path.abspath(t) for t in token_paths):
        return True
    name = os.path.basename(path).lower()
    return "tokens" in name or "token." in name


def strip_safe(line):
    """Убирает фрагменты, где литералы допустимы: url(), var(--x), комментарии."""
    line = URL_RE.sub("url()", line)
    line = VAR_RE.sub("var()", line)
    line = re.sub(r"/\*.*?\*/", "", line)
    return line


def check_file(path, problems):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()
    except OSError as exc:
        problems.append(f"{path}:0: не удалось прочитать: {exc}")
        return
    in_block_comment = False
    for i, raw in enumerate(lines, 1):
        line = raw
        if in_block_comment:
            if "*/" in line:
                line = line.split("*/", 1)[1]
                in_block_comment = False
            else:
                continue
        if "/*" in line and "*/" not in line:
            line = line.split("/*", 1)[0]
            in_block_comment = True
        if IMPORT_RE.match(line):
            continue
        safe = strip_safe(line)
        if MAX_WIDTH_MQ_RE.search(safe):
            problems.append(f"{path}:{i}: max-width медиазапрос (десктоп-first); используй min-width с токеном брейкпоинта")
        for m in HEX_RE.finditer(safe):
            # исключаем якоря в href="#id" и селекторы по id в CSS: #id без hex-формы отфильтрованы regex'ом частично
            before = safe[max(0, m.start() - 6):m.start()]
            if 'href="' in before or "href='" in before:
                continue
            problems.append(f"{path}:{i}: hex-цвет {m.group(0)} вне файла токенов")
        for m in FUNC_COLOR_RE.finditer(safe):
            problems.append(f"{path}:{i}: цвет {m.group(0).strip()}) вне файла токенов")
        for m in UNIT_RE.finditer(safe):
            num, unit = m.group(1), m.group(2)
            if (num, unit) in ALLOWED_VALUES:
                continue
            problems.append(f"{path}:{i}: размер {num}{unit} вне файла токенов (используй var(--space-*) / токен)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", help="файл или каталог")
    ap.add_argument("--tokens", action="append", default=[], help="файл(ы) токенов, где литералы разрешены")
    ap.add_argument("--ext", default=",".join(DEFAULT_EXT), help="расширения через запятую")
    args = ap.parse_args()

    exts = tuple("." + e.strip().lstrip(".") for e in args.ext.split(",") if e.strip())
    files = []
    if os.path.isfile(args.target):
        files = [args.target]
    elif os.path.isdir(args.target):
        for root, dirs, names in os.walk(args.target):
            dirs[:] = [d for d in dirs if d not in ("node_modules", "dist", "build", ".git", "coverage")]
            for n in sorted(names):
                if n.endswith(exts):
                    files.append(os.path.join(root, n))
    else:
        print(f"{args.target}:0: путь не найден")
        return 1

    problems = []
    checked = 0
    for f in files:
        if is_token_file(f, args.tokens):
            continue
        checked += 1
        check_file(f, problems)

    if not files:
        print(f"N/A: not applicable: no web UI files ({', '.join(exts)}) in {args.target} — "
              "не применимо; для нативного UI литералы проверяет линтер из stack-profile")
        return 0

    for p in problems:
        print(p)
    if problems:
        print(f"Найдено проблем: {len(problems)} (проверено файлов: {checked})")
        return 1
    print(f"OK: магических чисел не найдено (проверено файлов: {checked})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
