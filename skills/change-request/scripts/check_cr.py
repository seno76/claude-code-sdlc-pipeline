#!/usr/bin/env python3
"""Проверка docs/changes/CR-NNN.md.

Использование: check_cr.py <path/to/CR-NNN.md | docs/changes/>
Печатает file:line: message; exit 1 при ошибках, exit 0 иначе.

Проверяет:
- frontmatter: id (CR-NNN, совпадает с именем файла), status ∈ {proposed, accepted, rejected, deferred, hotfix},
  created (YYYY-MM-DD), source ∈ допустимых, urgency ∈ {normal, hotfix}, estimate ∈ {S, M, L},
  affects — непустой список ID (FR/NFR/US/UX-NNN) или [new], iteration_review — целое;
- разделы: Что, Зачем, Какое требование затрагивает, Оценка, Срочность, Источник, Решение;
- «## Что» — один абзац (одно изменение): нет маркированных списков из ≥ 2 пунктов и нет «и ещё/также/заодно»;
- urgency: hotfix ⇔ status: hotfix; при hotfix в «## Срочность» названо одно из трёх исключений
  (уязвимость / потеря данных / Must-сценарий) и есть ссылка на подтверждение (F-NNN, CVE, ASVS, telemetry);
- «## Зачем» непустой и не состоит из общих слов («удобнее», «лучше», «красивее») без ссылки на свидетельство.
"""
import os
import re
import sys

STATUSES = {"proposed", "accepted", "rejected", "deferred", "hotfix"}
SOURCES = {"human", "orchestrator", "analyst", "architect", "implementer", "reviewer", "qa", "acceptance", "ops", "ux-audit"}
SECTIONS = ["Что", "Зачем", "Какое требование затрагивает", "Оценка", "Срочность", "Источник", "Решение"]
ID_RE = re.compile(r"^(FR|NFR|US|UX)-\d{3,}$")
HOTFIX_WORDS = re.compile(r"уязвим|потер[яи] данных|порч[аи] данных|must", re.I)
EVIDENCE_RE = re.compile(r"\bF-\d{3,}\b|CVE-\d{4}-\d+|ASVS|telemetry|S-\d{2,}", re.I)
VAGUE_RE = re.compile(r"удобн|лучше|красив|современн|приятн", re.I)


def parse_frontmatter(lines):
    if not lines or lines[0].strip() != "---":
        return None, 0
    fm = {}
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return fm, i + 1
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", lines[i])
        if m:
            fm[m.group(1)] = (m.group(2).split("#")[0].strip(), i + 1)
    return None, 0


def check_file(path, problems):
    def err(ln, msg):
        problems.append(f"{path}:{ln}: {msg}")

    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError as exc:
        err(0, f"не удалось прочитать: {exc}")
        return

    fm, body_start = parse_frontmatter(lines)
    if fm is None:
        err(1, "нет frontmatter (--- … ---)")
        return

    def val(key):
        return fm.get(key, ("", 0))[0]

    def ln(key):
        return fm.get(key, ("", 1))[1]

    for key in ("id", "status", "created", "source", "urgency", "estimate", "affects", "iteration_review"):
        if key not in fm:
            err(1, f"frontmatter: нет поля «{key}»")

    cr_id = val("id")
    if cr_id and not re.fullmatch(r"CR-\d{3,}", cr_id):
        err(ln("id"), f"id «{cr_id}» не соответствует CR-NNN")
    base = os.path.splitext(os.path.basename(path))[0]
    if cr_id and base != cr_id and base != "CR-NNN":
        err(ln("id"), f"id «{cr_id}» не совпадает с именем файла «{base}»")
    if val("status") and val("status") not in STATUSES:
        err(ln("status"), f"status «{val('status')}» вне {sorted(STATUSES)}")
    if val("created") and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", val("created")):
        err(ln("created"), "created не в формате YYYY-MM-DD")
    if val("source") and val("source") not in SOURCES:
        err(ln("source"), f"source «{val('source')}» вне {sorted(SOURCES)}")
    if val("urgency") and val("urgency") not in ("normal", "hotfix"):
        err(ln("urgency"), "urgency должен быть normal | hotfix")
    if val("estimate") and val("estimate") not in ("S", "M", "L"):
        err(ln("estimate"), "estimate должен быть S | M | L")
    if val("iteration_review") and not re.fullmatch(r"\d+", val("iteration_review")):
        err(ln("iteration_review"), "iteration_review должен быть целым числом")

    affects = val("affects")
    if affects:
        m = re.fullmatch(r"\[(.*)\]", affects)
        items = [x.strip() for x in (m.group(1) if m else affects).split(",") if x.strip()]
        if not items:
            err(ln("affects"), "affects пуст; укажи ID требований или [new]")
        for it in items:
            if it != "new" and not ID_RE.match(it):
                err(ln("affects"), f"affects: «{it}» не ID вида FR/NFR/US/UX-NNN и не «new»")

    # разделы
    sec_pos = {}
    for i in range(body_start, len(lines)):
        m = re.match(r"^## (.+?)\s*$", lines[i])
        if m:
            sec_pos[m.group(1)] = i
    for s in SECTIONS:
        if s not in sec_pos:
            err(body_start + 1, f"нет раздела «## {s}»")

    def section_text(name):
        if name not in sec_pos:
            return "", 0
        start = sec_pos[name] + 1
        later = [p for p in sec_pos.values() if p > sec_pos[name]]
        end = min(later) if later else len(lines)
        return "\n".join(lines[start:end]).strip(), start + 1

    what, what_ln = section_text("Что")
    if "Что" in sec_pos:
        if not what:
            err(what_ln, "«## Что» пуст")
        bullets = re.findall(r"^\s*[-*]\s+", what, re.M)
        if len(bullets) >= 2:
            err(what_ln, f"«## Что» содержит {len(bullets)} пунктов — один CR = одно изменение")
        if re.search(r"\b(и ещё|а также|заодно|также)\b", what, re.I):
            err(what_ln, "«## Что» содержит «и ещё/также/заодно» — раздели на отдельные CR")

    why, why_ln = section_text("Зачем")
    if "Зачем" in sec_pos:
        if not why:
            err(why_ln, "«## Зачем» пуст")
        elif VAGUE_RE.search(why) and not EVIDENCE_RE.search(why) and not re.search(r"\d", why):
            err(why_ln, "«## Зачем» — общие слова без свидетельства (F-NNN, S-NN, telemetry, число)")

    aff_text, aff_ln = section_text("Какое требование затрагивает")
    if "Какое требование затрагивает" in sec_pos and not (ID_RE.pattern and re.search(r"(FR|NFR|US|UX)-\d{3,}|\[new\]", aff_text)):
        err(aff_ln, "в разделе нет ни одного ID требования и нет [new]")

    # hotfix
    urg, st = val("urgency"), val("status")
    if (urg == "hotfix") != (st == "hotfix"):
        err(ln("urgency"), "urgency: hotfix и status: hotfix должны идти вместе")
    if urg == "hotfix":
        urg_text, urg_ln = section_text("Срочность")
        if not HOTFIX_WORDS.search(urg_text):
            err(urg_ln, "hotfix: в «## Срочность» не названо исключение (уязвимость / потеря данных / Must-сценарий)")
        if not EVIDENCE_RE.search(urg_text):
            err(urg_ln, "hotfix: нет ссылки на подтверждение (F-NNN, CVE, ASVS, telemetry)")
        if not re.search(r"approvals\.md", "\n".join(lines)):
            err(urg_ln, "hotfix: нет ссылки на запись в docs/approvals.md")


def main(target):
    problems = []
    if os.path.isdir(target):
        files = sorted(os.path.join(target, f) for f in os.listdir(target) if re.match(r"CR-\d+\.md$", f))
        if not files:
            print(f"{target}:0: в каталоге нет файлов CR-NNN.md")
            return 1
    else:
        files = [target]
    for f in files:
        check_file(f, problems)
    for p in problems:
        print(p)
    if problems:
        print(f"Найдено проблем: {len(problems)}")
        return 1
    print(f"OK: проверено CR: {len(files)}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: check_cr.py <CR-NNN.md | docs/changes/>")
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
