#!/usr/bin/env python3
"""Проверка design/tokens.json.

Использование: check_tokens.py <path/to/tokens.json>
Печатает проблемы в формате file:line: message (line = 0, т.к. JSON). exit 1 при ошибках, exit 0 иначе.

Проверяет:
- обязательные группы: color, typography, space, radius, breakpoint;
- семантические цвета (color.bg/fg/accent/danger/success/warning/border) имеют значения light и dark;
- все ссылки {path.to.token} разрешаются;
- space: все значения кратны meta.spaceBase (по умолчанию 8), кроме половинного шага (base/2) и 0;
- breakpoint: ≥ 3 значений, возрастающие;
- typography.size: ≥ 5 размеров;
- контраст WCAG 2.2 для пар из meta.contrastPairs в обеих темах ≥ min.
"""
import json
import re
import sys

SEMANTIC_COLOR_GROUPS = ("bg", "fg", "accent", "danger", "success", "warning", "border")
REF_RE = re.compile(r"^\{([a-zA-Z0-9_.\-]+)\}$")


def get_path(tree, path):
    node = tree
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def token_value(tree, path, theme=None, depth=0):
    """Возвращает конечное значение токена для темы (строка цвета) или None."""
    if depth > 10:
        return None
    node = get_path(tree, path)
    if node is None:
        return None
    if isinstance(node, dict) and "$value" in node:
        val = node["$value"]
    else:
        val = node
    if isinstance(val, dict) and theme is not None and theme in val:
        val = val[theme]
    if isinstance(val, str):
        m = REF_RE.match(val)
        if m:
            return token_value(tree, m.group(1), theme, depth + 1)
        return val
    return None


def hex_to_rgb(value):
    v = value.strip().lstrip("#")
    if len(v) == 3:
        v = "".join(ch * 2 for ch in v)
    if len(v) != 6 or not re.fullmatch(r"[0-9a-fA-F]{6}", v):
        return None
    return tuple(int(v[i:i + 2], 16) / 255 for i in (0, 2, 4))


def luminance(rgb):
    def lin(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(hex_a, hex_b):
    a, b = hex_to_rgb(hex_a), hex_to_rgb(hex_b)
    if a is None or b is None:
        return None
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def parse_px(value):
    if isinstance(value, (int, float)):
        return float(value)
    m = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*(px|pt)?\s*", str(value))
    return float(m.group(1)) if m else None


def walk_tokens(node, prefix=""):
    """Итерирует (path, token_dict) по всем узлам с $value."""
    if not isinstance(node, dict):
        return
    if "$value" in node:
        yield prefix, node
        return
    for k, v in node.items():
        if k.startswith("$"):
            continue
        yield from walk_tokens(v, f"{prefix}.{k}" if prefix else k)


def main(path):
    problems = []

    def err(msg):
        problems.append(f"{path}:0: {msg}")

    try:
        with open(path, encoding="utf-8") as fh:
            tree = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"{path}:0: не удалось прочитать JSON: {exc}")
        return 1

    meta = tree.get("meta", {}) if isinstance(tree.get("meta"), dict) else {}
    themes = meta.get("themes", ["light", "dark"])
    base = meta.get("spaceBase", 8)

    for group in ("color", "typography", "space", "radius", "breakpoint"):
        if group not in tree:
            err(f"нет обязательной группы «{group}»")

    # ссылки
    for tpath, tok in walk_tokens({k: v for k, v in tree.items() if k not in ("meta", "$schema")}):
        val = tok.get("$value")
        candidates = []
        if isinstance(val, str):
            candidates.append(val)
        elif isinstance(val, dict):
            candidates.extend(v for v in val.values() if isinstance(v, str))
        for c in candidates:
            m = REF_RE.match(c)
            if m and get_path(tree, m.group(1)) is None:
                err(f"{tpath}: ссылка {c} не разрешается")

    # семантические цвета: обе темы
    color = tree.get("color", {})
    if isinstance(color, dict):
        for group in SEMANTIC_COLOR_GROUPS:
            if group not in color:
                err(f"color.{group}: отсутствует семантическая роль")
                continue
            for tpath, tok in walk_tokens(color[group], f"color.{group}"):
                val = tok.get("$value")
                if not isinstance(val, dict):
                    err(f"{tpath}: цвет задан одним значением; нужны {themes}")
                    continue
                for th in themes:
                    if th not in val:
                        err(f"{tpath}: нет значения для темы «{th}»")
                    elif token_value(tree, tpath, th) is None or hex_to_rgb(token_value(tree, tpath, th)) is None:
                        err(f"{tpath}: значение для «{th}» не является hex-цветом")

    # space: шкала 8pt
    space = tree.get("space", {})
    if isinstance(space, dict):
        for tpath, tok in walk_tokens(space, "space"):
            px = parse_px(tok.get("$value"))
            if px is None:
                err(f"{tpath}: значение не в px")
                continue
            if px != 0 and px % base != 0 and px != base / 2:
                err(f"{tpath}: {px}px вне шкалы {base}pt (допустимы кратные {base} и половинный шаг {base / 2:g})")

    # breakpoint
    bps = tree.get("breakpoint", {})
    if isinstance(bps, dict):
        vals = []
        for tpath, tok in walk_tokens(bps, "breakpoint"):
            px = parse_px(tok.get("$value"))
            if px is None:
                err(f"{tpath}: значение не в px")
            else:
                vals.append(px)
        if len(vals) < 3:
            err(f"breakpoint: {len(vals)} значений, нужно ≥ 3")
        if vals != sorted(vals):
            err("breakpoint: значения должны возрастать в порядке объявления")

    # typography.size
    sizes = get_path(tree, "typography.size")
    if sizes is None:
        err("typography.size: отсутствует шкала размеров")
    elif len([k for k in sizes if not k.startswith("$")]) < 5:
        err("typography.size: меньше 5 размеров")

    # контраст
    pairs = meta.get("contrastPairs", [])
    if not pairs:
        err("meta.contrastPairs: список пар для проверки контраста пуст")
    for pair in pairs:
        fg, bg, mn = pair.get("fg"), pair.get("bg"), float(pair.get("min", 4.5))
        for th in themes:
            fgv, bgv = token_value(tree, fg, th), token_value(tree, bg, th)
            if fgv is None or bgv is None:
                err(f"контраст {fg}/{bg} [{th}]: не удалось получить значения")
                continue
            ratio = contrast(fgv, bgv)
            if ratio is None:
                err(f"контраст {fg}/{bg} [{th}]: значения не hex")
            elif ratio < mn:
                err(f"контраст {fg}/{bg} [{th}]: {ratio:.2f}:1 < {mn}:1 (WCAG 2.2 AA)")

    for p in problems:
        print(p)
    if problems:
        print(f"Найдено проблем: {len(problems)}")
        return 1
    print("OK: tokens.json прошёл проверку")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: check_tokens.py <tokens.json>")
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
