#!/usr/bin/env python3
"""Проверка каталога компонентов: документ ↔ живой каталог ↔ ссылки в требованиях, задачах и коде.

  python3 check_components.py [--root .] [--doc docs/ux/components.md]
                              [--require-accepted] [--task tasks/T-NNN.md] [--print-hashes]

Ошибка — строка «файл:строка: сообщение»; exit 1 при ошибках, 2 — нет документа.
  1. Реестр: артикулы CMP-NN уникальны; тип, варианты, состояния, статус заполнены; интерактивный компонент
     перечисляет default, hover, focus, active, disabled или помечает неприменимое «-<состояние> (почему)»;
     «Не из прототипа» и «Состоит из» ссылаются на свои состояния и существующие компоненты.
  2. Живой каталог (поле catalog): раздел id="CMP-NN" с data-type, равным типу из документа; образец на каждую
     пару вариант × состояние; переключатель [data-state-switch] содержит ровно состояния из реестра; в каталоге
     нет компонентов, вариантов и состояний вне реестра; снятые не показаны; нет приёмов из forbidden_css.
  3. Подтверждение — по компоненту: «принят» требует в колонке «Подтверждение» запись «approvals №N · sha:XXXXXXXX»,
     где хэш совпадает с текущим разделом каталога (изменили после подтверждения — снова на подтверждение).
     --print-hashes печатает текущие хэши разделов для записи после ответа человека.
  4. Ссылки CMP-NN[.вариант][:состояние] в docs/02-*, tasks, docs/ux, docs/changes и в исходном коде (каталоги из
     поля code, по умолчанию src) ведут на существующие компонент, вариант, состояние; на «снят» ссылаться нельзя.
  5. Идентификаторы в колонках «Требования» (FR/NFR/CR/UC) и «Где (SCR)» существуют в документах проекта.
  6. --require-accepted: все компоненты (или с --task — только упомянутые в задаче) приняты; задача с --task,
     в которой нет ни одной ссылки CMP-NN, — ошибка (задача с UI обязана назвать свои компоненты).
Стандартная библиотека Python ≥ 3.10.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

BASE_STATES = ["default", "hover", "focus", "active", "disabled"]  # минимум интерактивного (WCAG 2.2: 2.4.7, 1.4.11)
STATUSES = {"предложен", "принят", "снят"}
TYPES = {"интерактивный": "interactive", "статичный": "static"}
REF = re.compile(r"\bCMP-(\d{2,3})(?:\.([a-z0-9][a-z0-9-]*))?(?::([a-z][a-z0-9-]*))?")
REQ_ID = re.compile(r"\b(?:FR|NFR|CR|UC)-\d{2,3}(?:\.\d+)?\b")
SCR_ID = re.compile(r"\bSCR-\d{2,3}\b")
DOC_DIRS = ["docs/02-requirements.md", "docs/02-epics", "docs/02-stories", "tasks", "docs/ux", "docs/changes"]
CODE_EXT = {".rs", ".ts", ".tsx", ".js", ".jsx", ".vue", ".svelte", ".py", ".kt", ".swift", ".cs", ".go", ".dart", ".html"}
ACCEPT = re.compile(r"approvals\s*№\s*(\d+)\s*·\s*sha:([0-9a-f]{8})")

errors: list[str] = []


def err(where: str, msg: str) -> None:
    errors.append(f"{where}: {msg}")


def ticks(cell: str) -> list[str]:
    return re.findall(r"`([^`]+)`", cell)


def parse_doc(path: Path) -> tuple[dict, dict]:
    text = path.read_text(encoding="utf-8")
    fm: dict[str, str] = {}
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if m:
        for ln in m.group(1).splitlines():
            k, _, v = ln.partition(":")
            fm[k.strip()] = v.split("#", 1)[0].strip()
    comps: dict[str, dict] = {}
    header: list[str] | None = None
    for i, ln in enumerate(text.splitlines(), 1):
        if not ln.startswith("|"):
            header = None  # любая строка вне таблицы закрывает таблицу
            continue
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if "Артикул" in cells:
            header = cells
            continue
        if header is None or set(ln) <= set("|-: "):
            continue
        row = dict(zip(header, cells))
        art = row.get("Артикул", "")
        if not re.fullmatch(r"CMP-\d{2,3}", art):
            continue
        where = f"{path.as_posix()}:{i}"
        if art in comps:
            err(where, f"артикул {art} повторяется (первый — строка {comps[art]['line']})")
            continue
        states_raw = ticks(row.get("Состояния", ""))
        na = []
        for s in (x for x in states_raw if x.startswith("-")):
            mm = re.fullmatch(r"-([a-z][a-z0-9-]*) \((.+)\)", s)
            if mm:
                na.append(mm.group(1))
            else:
                err(where, f"{art}: «{s}» — неприменимое состояние пишется как `-<состояние> (почему)`")
        comps[art] = {
            "line": i, "where": where, "name": row.get("Компонент", ""),
            "type": row.get("Тип", ""), "status": row.get("Статус", ""),
            "variants": ticks(row.get("Варианты", "")),
            "states": [s for s in states_raw if not s.startswith("-")], "na": na,
            "new": ticks(row.get("Не из прототипа", "")),
            "parts": REF.findall(row.get("Состоит из", "")),
            "reqs": REQ_ID.findall(row.get("Требования", "")),
            "scr": SCR_ID.findall(row.get("Где (SCR)", "")),
            "accept": row.get("Подтверждение", ""),
        }
    return fm, comps


def check_registry(comps: dict, doc: Path) -> None:
    if not comps:
        err(doc.as_posix(), "в реестре нет ни одного артикула CMP-NN (таблица с колонкой «Артикул»)")
    for art, c in comps.items():
        w = c["where"]
        if c["type"] not in TYPES:
            err(w, f"{art}: тип «{c['type']}» — нужен «интерактивный» или «статичный»")
        if c["status"] not in STATUSES:
            err(w, f"{art}: статус «{c['status']}» — нужен один из {sorted(STATUSES)}")
        if not c["variants"]:
            err(w, f"{art}: нет вариантов (хотя бы один, например `default`)")
        if "default" not in c["states"]:
            err(w, f"{art}: нет состояния `default`")
        if c["type"] == "интерактивный":
            miss = [s for s in BASE_STATES if s not in c["states"] and s not in c["na"]]
            if miss:
                err(w, f"{art}: интерактивному не хватает состояний {miss} — добавьте или пометьте «-<состояние> (почему)»")
        for s in c["new"]:
            if s not in c["states"] and s not in c["variants"]:
                err(w, f"{art}: «Не из прототипа» называет `{s}`, которого нет среди вариантов и состояний")
        for num, v, s in c["parts"]:
            part = comps.get(f"CMP-{num}")
            if part is None:
                err(w, f"{art}: «Состоит из» ссылается на несуществующий CMP-{num}")
            elif f"CMP-{num}" == art:
                err(w, f"{art}: компонент не может состоять из самого себя")
            elif v and v not in part["variants"]:
                err(w, f"{art}: «Состоит из» CMP-{num}.{v} — такого варианта нет")


class Catalog(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.types: dict[str, str] = {}
        self.na: dict[str, set[str]] = {}
        self.cells: dict[tuple[str, str, str], int] = {}
        self.switch: dict[str, list[str]] = {}
        self._in_switch: str | None = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "section" and a.get("id", "").startswith("CMP-"):
            self.types[a["id"]] = a.get("data-type", "")
            self.na[a["id"]] = set((a.get("data-na") or "").split())
        if "data-cmp" in a and "data-state" in a:
            self.cells[(a["data-cmp"], a.get("data-variant", ""), a["data-state"])] = self.getpos()[0]
        if "data-state-switch" in a:
            self._in_switch = a["data-state-switch"]
            self.switch[self._in_switch] = []
        if tag == "option" and self._in_switch:
            # без value браузер берёт текст пункта — его допишем в handle_data
            self._opt_text = "value" not in a
            self.switch[self._in_switch].append(a.get("value", ""))

    def handle_data(self, data):
        if getattr(self, "_opt_text", False) and self._in_switch and data.strip():
            self.switch[self._in_switch][-1] += data.strip()

    def handle_endtag(self, tag):
        if tag == "option":
            self._opt_text = False
        if tag == "select":
            self._in_switch = None


def section_hashes(html: str) -> dict[str, str]:
    """Отпечаток раздела: sha256 разметки <section id="CMP-NN">…</section> без пробельных различий."""
    out = {}
    for m in re.finditer(r'<section\b[^>]*\bid="(CMP-\d{2,3})"[^>]*>.*?</section>', html, re.S):
        out[m.group(1)] = hashlib.sha256(re.sub(r"\s+", " ", m.group(0)).encode()).hexdigest()[:8]
    return out


def check_catalog(fm: dict, comps: dict, path: Path) -> dict[str, str]:
    if not path.exists():
        err(path.as_posix(), "живой каталог не найден — укажите путь в поле catalog")
        return {}
    html = path.read_text(encoding="utf-8")
    p = Catalog()
    p.feed(html)
    cat = path.as_posix()
    for art, c in comps.items():
        if c["status"] == "снят":
            if art in p.types:
                err(cat, f"{art} снят, но показан в каталоге")
            continue
        if art not in p.types:
            err(cat, f"нет раздела <section id=\"{art}\"> ({c['name']})")
            continue
        if p.na.get(art, set()) != set(c["na"]):
            err(cat, f"{art}: data-na=\"{' '.join(sorted(p.na.get(art, set())))}\", а в реестре неприменимы {sorted(c['na'])}")
        if p.types[art] != TYPES.get(c["type"], "?"):
            err(cat, f"{art}: data-type=\"{p.types[art]}\", а в документе тип «{c['type']}» ({TYPES.get(c['type'])})")
        for v in c["variants"]:
            for s in c["states"]:
                if (art, v, s) not in p.cells:
                    err(cat, f"нет живого образца {art}.{v}:{s} (data-cmp/data-variant/data-state)")
        opts = p.switch.get(art)
        if opts is None:
            err(cat, f"{art}: нет переключателя [data-state-switch=\"{art}\"]")
        else:
            got = {o for o in opts if o}
            if "" not in opts:
                err(cat, f"{art}: в переключателе нет пункта «—» (value=\"\") для живого поведения")
            if got != set(c["states"]):
                err(cat, f"{art}: переключатель не совпадает с реестром — нет {sorted(set(c['states']) - got)}, лишние {sorted(got - set(c['states']))}")
    for (art, v, s), line in sorted(p.cells.items(), key=lambda kv: kv[1]):
        c = comps.get(art)
        if c is None:
            err(f"{cat}:{line}", f"{art} нет в реестре — компонент вне каталога")
        elif v not in c["variants"]:
            err(f"{cat}:{line}", f"{art}: вариант `{v}` не описан в реестре")
        elif s not in c["states"]:
            err(f"{cat}:{line}", f"{art}: состояние `{s}` не описано в реестре")
    for bad in [x.strip() for x in fm.get("forbidden_css", "").split(",") if x.strip()]:
        for i, ln in enumerate(html.splitlines(), 1):
            if bad in ln:
                err(f"{cat}:{i}", f"«{bad}» запрещён (forbidden_css): движок продукта так не рисует")
    return section_hashes(html)


def check_acceptance(comps: dict, hashes: dict) -> None:
    for art, c in comps.items():
        if c["status"] != "принят":
            continue
        m = ACCEPT.search(c["accept"])
        if not m:
            err(c["where"], f"{art}: «принят» без записи «approvals №N · sha:XXXXXXXX» в колонке «Подтверждение»")
        elif hashes.get(art) and hashes[art] != m.group(2):
            err(c["where"], f"{art}: раздел каталога изменён после подтверждения (sha {m.group(2)} → {hashes[art]}) — снова на подтверждение человека")


def check_ids(comps: dict, root: Path) -> None:
    known_req: set[str] = set()
    for f in [root / "docs/02-requirements.md", *sorted((root / "docs/changes").glob("*.md"))] if (root / "docs").exists() else []:
        if f.exists():
            known_req |= set(REQ_ID.findall(f.read_text(encoding="utf-8", errors="replace")))
            mm = re.match(r"(CR-\d{2,3})", f.name)
            if mm:
                known_req.add(mm.group(1))
    flows = root / "docs/ux/flows.md"
    known_scr = set(SCR_ID.findall(flows.read_text(encoding="utf-8", errors="replace"))) if flows.exists() else set()
    for art, c in comps.items():
        if known_req:
            for r in c["reqs"]:
                base = r.split(".")[0]
                has_sub = any(k.startswith(base + ".") for k in known_req)
                # подпункт FR-069.3 засчитывается, только если он есть; ссылка на базу FR-069 — если есть база или подпункты
                ok = r in known_req if r != base else (base in known_req or has_sub)
                if not ok:
                    err(c["where"], f"{art}: {r} нет ни в docs/02-requirements.md, ни в docs/changes")
        if known_scr:
            for s in c["scr"]:
                if s not in known_scr:
                    err(c["where"], f"{art}: {s} нет в docs/ux/flows.md")


def iter_ref_files(root: Path, code_dirs: list[str]):
    for d in DOC_DIRS:
        p = root / d
        yield from ([p] if p.is_file() else sorted(p.rglob("*.md")) if p.is_dir() else [])
    for d in code_dirs:
        p = root / d
        if p.is_dir():
            yield from (f for f in sorted(p.rglob("*")) if f.suffix in CODE_EXT and f.is_file())


def check_refs(comps: dict, root: Path, doc: Path, code_dirs: list[str], need: str | None) -> tuple[int, set[str]]:
    n, used = 0, set()
    for f in iter_ref_files(root, code_dirs):
        if f.resolve() == doc.resolve():
            continue
        for i, ln in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            for m in REF.finditer(ln):
                n += 1
                art = f"CMP-{m.group(1)}"
                used.add(art)
                w = f"{f.relative_to(root).as_posix()}:{i}"
                c = comps.get(art)
                if c is None:
                    err(w, f"ссылка на {art} — такого компонента нет в каталоге")
                    continue
                if c["status"] == "снят":
                    err(w, f"ссылка на снятый {art}")
                if m.group(2) and m.group(2) not in c["variants"]:
                    err(w, f"{art}: варианта `{m.group(2)}` нет в каталоге")
                if m.group(3) and m.group(3) not in c["states"]:
                    err(w, f"{art}: состояния `{m.group(3)}` нет в каталоге")
    return n, used


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".")
    ap.add_argument("--doc", default="docs/ux/components.md")
    ap.add_argument("--require-accepted", action="store_true")
    ap.add_argument("--task", help="проверять принятие только компонентов, упомянутых в этой задаче")
    ap.add_argument("--print-hashes", action="store_true")
    a = ap.parse_args()
    root = Path(a.root)
    doc = root / a.doc
    if not doc.exists():
        print(f"{doc.as_posix()}: каталога компонентов нет — создайте по assets/components.md скилла design-system")
        return 2
    fm, comps = parse_doc(doc)
    check_registry(comps, doc)
    hashes = check_catalog(fm, comps, root / (fm.get("catalog") or "design/components/index.html"))
    if a.print_hashes:
        for art in sorted(hashes):
            print(f"{art}\tsha:{hashes[art]}")
    check_acceptance(comps, hashes)
    check_ids(comps, root)
    code_dirs = [x.strip() for x in (fm.get("code") or "src").split(",") if x.strip()]
    refs, used = check_refs(comps, root, doc, code_dirs, a.task)
    if a.require_accepted:
        scope = comps.keys()
        if a.task:
            tp = root / a.task
            ttext = tp.read_text(encoding="utf-8") if tp.exists() else ""
            scope = {f"CMP-{m.group(1)}" for m in REF.finditer(ttext)}
            if not scope:
                err(a.task, "задача не называет ни одного компонента CMP-NN — для задачи с UI это обязательно")
        for art in sorted(scope):
            c = comps.get(art)
            if c and c["status"] != "принят":
                err(c["where"], f"{art} ещё не принят человеком (статус «{c['status']}») — задачи с UI на нём не начинаются")
    for e in errors:
        print(e)
    live = [c for c in comps.values() if c["status"] != "снят"]
    pairs = sum(len(c["variants"]) * len(c["states"]) for c in live)
    new = sum(len(c["new"]) for c in live)
    acc = sum(c["status"] == "принят" for c in comps.values())
    print(f"компонентов: {len(comps)} (принято {acc}), образцов вариант × состояние: {pairs}, "
          f"не из прототипа: {new}, ссылок: {refs}, ошибок: {len(errors)}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
