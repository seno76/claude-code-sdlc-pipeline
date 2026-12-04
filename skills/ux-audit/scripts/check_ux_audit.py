#!/usr/bin/env python3
"""Проверка docs/05-test-report.md (раздел «UX-аудит»).

Использование: check_ux_audit.py <path/to/05-ux-audit.md>
Печатает file:line: message; exit 1 при ошибках, exit 0 иначе.

Проверяет:
- наличие разделов: Контур проверки, Сценарии (Playwright), Доступность (axe-core), Эвристики Нильсена,
  Core Web Vitals (Lighthouse), UX-метрики, Итог;
- каждый FLOW-NN в сценариях проверен на 3 viewport'ах (mobile, tablet, desktop);
- строка fail содержит F-NNN;
- строка «critical/serious: N» есть; при N > 0 каждая строка axe с impact critical/serious содержит F-NNN;
- в таблице эвристик присутствуют все номера 1–10; находка с серьёзностью ≥ 3 содержит F-NNN;
  находка с серьёзностью ≥ 1 имеет непустые элемент и предложение;
- CWV: LCP > 2.5 с, INP > 200 мс, CLS > 0.1 без F-NNN — ошибка; у каждого экрана есть mobile-строка;
- Итог содержит pass | pass with debt | fail.
"""
import re
import sys

REQUIRED_SECTIONS = [
    "Контур проверки", "Сценарии (Playwright)", "Доступность (axe-core)", "Эвристики Нильсена",
    "Core Web Vitals (Lighthouse)", "UX-метрики", "Итог",
]
VIEWPORTS = ("mobile", "tablet", "desktop")
FID_RE = re.compile(r"\bF-\d{3,}\b")


def cells_of(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def num(s):
    m = re.search(r"(-?\d+(?:[.,]\d+)?)", s)
    return float(m.group(1).replace(",", ".")) if m else None


def main(path):
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError as exc:
        print(f"{path}:0: не удалось прочитать файл: {exc}")
        return 1

    problems = []

    def err(ln, msg):
        problems.append(f"{path}:{ln}: {msg}")

    sections = [(l[3:].strip(), i) for i, l in enumerate(lines) if l.startswith("## ")]

    def body(name):
        for idx, (t, start) in enumerate(sections):
            if t.startswith(name):
                end = sections[idx + 1][1] if idx + 1 < len(sections) else len(lines)
                return start + 1, end
        return None

    for s in REQUIRED_SECTIONS:
        if body(s) is None:
            err(1, f"нет раздела «## {s}»")
    if problems:
        return finish(problems)

    def table_rows(name, first_cell_re):
        s, e = body(name)
        rows = []
        for i in range(s, e):
            if re.match(r"^\|", lines[i]) and not re.match(r"^\|\s*-", lines[i]):
                c = cells_of(lines[i])
                if c and re.match(first_cell_re, c[0]):
                    rows.append((i + 1, c))
        return rows

    # --- сценарии ---
    flows = {}
    for ln, c in table_rows("Сценарии (Playwright)", r"FLOW-\d+"):
        if len(c) < 4:
            err(ln, "строка сценария короче 4 столбцов")
            continue
        flows.setdefault(c[0], set()).add(c[1].lower())
        if c[2].lower().startswith("fail") and not FID_RE.search(" ".join(c)):
            err(ln, f"{c[0]} {c[1]}: fail без findings-ID F-NNN")
    if not flows:
        err(body("Сценарии (Playwright)")[0], "таблица сценариев пуста")
    for f, vps in flows.items():
        missing = [v for v in VIEWPORTS if v not in vps]
        if missing:
            err(body("Сценарии (Playwright)")[0], f"{f}: нет прогона на viewport {', '.join(missing)}")

    # --- axe ---
    s, e = body("Доступность (axe-core)")
    cs_line = next((i for i in range(s, e) if re.search(r"critical/serious\s*:\s*\d+", lines[i])), None)
    if cs_line is None:
        err(s, "нет строки «critical/serious: N»")
    else:
        declared = int(re.search(r"critical/serious\s*:\s*(\d+)", lines[cs_line]).group(1))
        blocking = 0
        for ln, c in table_rows("Доступность (axe-core)", r"SCR-\d+"):
            if len(c) >= 4 and c[3].lower() in ("critical", "serious"):
                blocking += 1
                if not FID_RE.search(" ".join(c)):
                    err(ln, f"{c[0]}: axe {c[3]} «{c[2]}» без findings-ID F-NNN")
        if blocking != declared:
            err(cs_line + 1, f"объявлено critical/serious: {declared}, в таблице строк с таким impact: {blocking}")

    # --- эвристики ---
    seen = set()
    for ln, c in table_rows("Эвристики Нильсена", r"\d+$"):
        n = int(c[0])
        seen.add(n)
        if len(c) < 7:
            err(ln, f"эвристика {n}: меньше 7 столбцов")
            continue
        sev = num(c[5])
        if sev is None:
            err(ln, f"эвристика {n}: серьёзность не число")
            continue
        if sev >= 1 and (c[3] in ("", "—", "-") or c[6] in ("", "—", "-")):
            err(ln, f"эвристика {n}: находка без элемента или без предложения")
        if sev >= 3 and not FID_RE.search(" ".join(c)):
            err(ln, f"эвристика {n}: серьёзность {sev:g} без findings-ID F-NNN")
    for n in range(1, 11):
        if n not in seen:
            err(body("Эвристики Нильсена")[0], f"эвристика №{n} не проверена")

    # --- CWV ---
    screens_vp = {}
    for ln, c in table_rows("Core Web Vitals (Lighthouse)", r"SCR-\d+"):
        if len(c) < 5:
            err(ln, f"{c[0]}: строка CWV короче 5 столбцов")
            continue
        screens_vp.setdefault(c[0], set()).add(c[1].lower())
        lcp, inp, cls = num(c[2]), num(c[3]), num(c[4])
        has_fid = FID_RE.search(" ".join(c))
        if lcp is not None and lcp > 2.5 and not FID_RE.search(c[2]) and not has_fid:
            err(ln, f"{c[0]} {c[1]}: LCP {lcp:g} с > 2.5 с без F-NNN")
        if inp is not None and inp > 200 and not FID_RE.search(c[3]) and not has_fid:
            err(ln, f"{c[0]} {c[1]}: INP {inp:g} мс > 200 мс без F-NNN")
        if cls is not None and cls > 0.1 and not FID_RE.search(c[4]) and not has_fid:
            err(ln, f"{c[0]} {c[1]}: CLS {cls:g} > 0.1 без F-NNN")
    if not screens_vp:
        err(body("Core Web Vitals (Lighthouse)")[0], "таблица CWV пуста")
    for scr, vps in screens_vp.items():
        if "mobile" not in vps:
            err(body("Core Web Vitals (Lighthouse)")[0], f"{scr}: нет мобильного профиля Lighthouse")

    # --- итог ---
    s, e = body("Итог")
    text = "\n".join(lines[s:e]).lower()
    if not re.search(r"\b(pass with debt|pass|fail)\b", text):
        err(s, "в «Итог» нет результата pass | pass with debt | fail")

    return finish(problems)


def finish(problems):
    for p in problems:
        print(p)
    if problems:
        print(f"Найдено проблем: {len(problems)}")
        return 1
    print("OK: 05-ux-audit.md прошёл проверку")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: check_ux_audit.py <05-ux-audit.md>")
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
