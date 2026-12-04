#!/usr/bin/env python3
"""Сравнение NFR-ID из SRS с таблицей покрытия в архитектурном документе.

Использование: nfr_coverage.py <docs/02-requirements.md> <docs/03-architecture.md>
Проверяет:
  - каждый NFR-NNN из SRS присутствует в таблице раздела «## 10. Требования к качеству» архитектуры;
  - столбец «Архитектурный элемент» непустой и не из стоп-списка («вся система», «см. выше» …);
  - элемент ссылается на имя контейнера/компонента из раздела 5 либо на подраздел раздела 8;
  - в таблице нет NFR-ID, которых нет в SRS;
  - NFR не дублируется в таблице.
Вывод: file:line: message; exit 1 при ошибках, 0 иначе.
"""
import re
import sys

NFR_RE = re.compile(r"\bNFR-\d{3,}\b")
VAGUE = ["вся система", "общая архитектура", "см. выше", "все компоненты", "везде", "n/a", "tbd", "—", "-"]


def read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().splitlines()
    except OSError as e:
        print(f"{path}:0: cannot read: {e}")
        sys.exit(1)


def section(lines, start_pat, stop_pat=r"^## "):
    """Строки раздела (с номерами) от заголовка по regex до следующего `## `."""
    out = []
    inside = False
    for i, l in enumerate(lines, 1):
        if re.match(start_pat, l):
            inside = True
            continue
        if inside and re.match(stop_pat, l):
            break
        if inside:
            out.append((i, l))
    return out


def split_top_level(text):
    """Разбивает по запятым вне круглых скобок: «api (stateless, 2 экз.), db» → [«api (stateless, 2 экз.)», «db»]."""
    parts, depth, cur = [], 0, ""
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur)
    return parts


def main():
    if len(sys.argv) != 3:
        print("usage: nfr_coverage.py <02-requirements.md> <03-architecture.md>")
        return 2
    req_path, arch_path = sys.argv[1], sys.argv[2]
    req = read(req_path)
    arch = read(arch_path)
    errors = []

    # NFR из SRS: ID в начале строки таблицы или заголовка/пункта
    srs_ids = {}
    for i, l in enumerate(req, 1):
        m = re.match(r"^\s*(?:\|?\s*|[-*]\s+|#+\s+)?(NFR-\d{3,})\b", l)
        if m:
            srs_ids.setdefault(m.group(1), i)
    if not srs_ids:
        errors.append(f"{req_path}:0: в SRS не найдено ни одного NFR-NNN (ожидается ID в начале строки таблицы/пункта/заголовка)")

    # имена элементов из раздела 5 (таблица контейнеров и компонентов) и подразделы раздела 8
    sec5 = section(arch, r"^## 5\.")
    elements = set()
    for _, l in sec5:
        if l.startswith("|"):
            cells = [c.strip() for c in l.strip().strip("|").split("|")]
            if cells and cells[0] and not set(cells[0]) <= set("-: ") and cells[0] not in ("Контейнер", "Компонент"):
                elements.add(cells[0].lower())
        m = re.search(r"\b(Container|ContainerDb|ContainerQueue|Component)\((\w+),", l)
        if m:
            elements.add(m.group(2).lower())
    sec8 = section(arch, r"^## 8\.")
    sub8 = set()
    for _, l in sec8:
        m = re.match(r"^### (8\.\d+)\s+(.+)", l)
        if m:
            sub8.add(m.group(1))
            sub8.add(m.group(2).strip().lower())
    # узлы развёртывания из раздела 7 (таблица «Узел | ...»)
    for _, l in section(arch, r"^## 7\."):
        if l.startswith("|"):
            cells = [c.strip() for c in l.strip().strip("|").split("|")]
            if cells and cells[0] and not set(cells[0]) <= set("-: ") and cells[0] != "Узел":
                elements.add(cells[0].lower())
    if not sec5:
        errors.append(f"{arch_path}:0: не найден раздел «## 5.» (строительные блоки) — нет списка элементов")

    # таблица раздела 10
    sec10 = section(arch, r"^## 10\.")
    if not sec10:
        errors.append(f"{arch_path}:0: не найден раздел «## 10.» (требования к качеству)")
    covered = {}
    for i, l in sec10:
        if not l.startswith("|"):
            continue
        cells = [c.strip() for c in l.strip().strip("|").split("|")]
        if len(cells) < 3:
            continue
        ids = NFR_RE.findall(cells[0])
        if not ids:
            continue
        nfr = ids[0]
        element = cells[-1]
        if nfr in covered:
            errors.append(f"{arch_path}:{i}: {nfr} дублируется в таблице (первый раз — строка {covered[nfr]})")
            continue
        covered[nfr] = i
        if nfr not in srs_ids:
            errors.append(f"{arch_path}:{i}: unknown NFR in architecture: {nfr} отсутствует в {req_path}")
        if not element or element.lower() in VAGUE:
            errors.append(f"{arch_path}:{i}: {nfr}: архитектурный элемент пустой или неконкретный («{element}»)")
            continue
        # каждый элемент через запятую должен совпадать с именем из раздела 5 или подразделом раздела 8
        for raw in split_top_level(element):
            name = raw.strip()
            base = re.split(r"[\s(/]", name, maxsplit=1)[0].lower()
            full = name.lower()
            ok = (
                base in elements
                or full in elements
                or any(full.startswith(s) or base == s for s in sub8)
                or re.match(r"^8\.\d+", name) is not None and re.match(r"^8\.\d+", name).group(0) in sub8
                or re.match(r"^раздел\s+\d", full) is not None
            )
            if not ok:
                errors.append(f"{arch_path}:{i}: {nfr}: element not found in section 5/8: «{name}»")

    for nfr, ln in sorted(srs_ids.items()):
        if nfr not in covered:
            errors.append(f"{req_path}:{ln}: NFR not covered: {nfr} отсутствует в таблице раздела 10 {arch_path}")

    for e in errors:
        print(e)
    if errors:
        print(f"{len(errors)} problem(s); covered {len(covered)}/{len(srs_ids)} NFR")
        return 1
    print(f"OK: covered {len(covered)}/{len(srs_ids)} NFR")
    return 0


if __name__ == "__main__":
    sys.exit(main())
