#!/usr/bin/env python3
"""Проверка раздела ## Tolerances в SRS (docs/02-requirements.md) или отдельного файла с таблицей.

Использование: check_tolerances.py <path/to/02-requirements.md | tolerances.md>
Печатает file:line: message; exit 1 при ошибках, exit 0 иначе.

Проверяет:
- раздел «## Tolerances» существует, под ним таблица с 5 столбцами;
- присутствуют все обязательные области: NFR, Покрытие, UI, Should, ревью (замечания), раунды, Must, Безопасность, UX-метрики;
- NFR и UX-метрики: допуск содержит процент (по умолчанию ±20 %);
- Покрытие: содержит «80» и «100»;
- Should: содержит «30»;
- Раунды: содержит «3»;
- Must и Безопасность: допуск содержит «нет допуска»;
- у каждой строки непустой столбец «Куда записывается отклонение» и «Кто решает»;
- над таблицей есть строка «Утверждено:» (кто и когда).
"""
import re
import sys

REQUIRED = {
    "nfr": (re.compile(r"^NFR\b", re.I), lambda tol: bool(re.search(r"\d+\s*%", tol))),
    "coverage": (re.compile(r"покрыти", re.I), lambda tol: "80" in tol and "100" in tol),
    "ui": (re.compile(r"^UI", re.I), lambda tol: bool(tol.strip())),
    "should": (re.compile(r"should", re.I), lambda tol: "30" in tol),
    "rounds": (re.compile(r"раунд", re.I), lambda tol: bool(re.search(r"\b3\b", tol))),
    "review": (re.compile(r"замечани|ревью", re.I), lambda tol: bool(re.search(r"suggestion|предложени", tol, re.I))),
    "must": (re.compile(r"must", re.I), lambda tol: "нет допуска" in tol.lower()),
    "security": (re.compile(r"безопасност", re.I), lambda tol: "нет допуска" in tol.lower()),
    "ux": (re.compile(r"UX-метрик", re.I), lambda tol: bool(re.search(r"\d+\s*%", tol))),
}
LABELS = {
    "nfr": "NFR", "coverage": "Покрытие тестами", "ui": "UI-отличия", "should": "Объём Should",
    "review": "Замечания ревью", "rounds": "Раунды ревью", "must": "Must-истории", "security": "Безопасность",
    "ux": "UX-метрики",
}
EXPECT = {
    "nfr": "процент допуска (±20 %)", "coverage": "«80» и «100»", "ui": "непустой допуск", "should": "«30»",
    "review": "«suggestion не блокирует»", "rounds": "«3»", "must": "«нет допуска»", "security": "«нет допуска»",
    "ux": "процент допуска",
}


def main(path):
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError as exc:
        print(f"{path}:0: не удалось прочитать: {exc}")
        return 1
    problems = []

    def err(ln, msg):
        problems.append(f"{path}:{ln}: {msg}")

    start = next((i for i, l in enumerate(lines) if re.match(r"^##\s+Tolerances\s*$", l)), None)
    if start is None:
        err(1, "нет раздела «## Tolerances»")
        return finish(problems)
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"^##\s", lines[i])), len(lines))
    block = lines[start + 1:end]

    if not any(re.search(r"Утверждено\s*:", l) for l in block):
        err(start + 1, "нет строки «Утверждено: <кто>, <дата>» — таблица не утверждена на воротах")

    rows = []
    for j, l in enumerate(block):
        if l.startswith("|") and not re.match(r"^\|\s*-", l):
            cells = [c.strip() for c in l.strip().strip("|").split("|")]
            if cells and cells[0].lower().startswith("область"):
                if len(cells) < 5:
                    err(start + 2 + j, f"в заголовке таблицы {len(cells)} столбцов, нужно 5")
                continue
            rows.append((start + 2 + j, cells))
    if not rows:
        err(start + 1, "таблица допусков пуста")
        return finish(problems)

    found = {}
    for ln, c in rows:
        if len(c) < 5:
            err(ln, f"строка «{c[0]}»: {len(c)} столбцов, нужно 5")
            continue
        area, _req, tol, where, who = c[:5]
        if not where or where in ("—", "-"):
            err(ln, f"«{area}»: не указано, куда записывается отклонение")
        if not who or who in ("—", "-"):
            err(ln, f"«{area}»: не указано, кто решает")
        for key, (rx, ok) in REQUIRED.items():
            if key in found:
                continue
            if rx.search(area):
                found[key] = ln
                if not ok(tol):
                    err(ln, f"«{area}»: допуск «{tol}» не содержит {EXPECT[key]}")
                break
    for key in REQUIRED:
        if key not in found:
            err(start + 1, f"нет строки для области «{LABELS[key]}»")
    return finish(problems)


def finish(problems):
    for p in problems:
        print(p)
    if problems:
        print(f"Найдено проблем: {len(problems)}")
        return 1
    print("OK: таблица допусков полная")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: check_tolerances.py <02-requirements.md | tolerances.md>")
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
