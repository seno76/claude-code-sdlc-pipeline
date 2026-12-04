#!/usr/bin/env python3
"""Definition of Ready для tasks/T-NNN.md.

Использование: check_task.py <tasks/T-NNN.md | tasks/> [--srs docs/02-requirements.md]
Проверяет frontmatter (12 ключей, типы, допустимые значения), порядок разделов,
непустые requirements / «Не входит» / Файлы (≥1 путь), Gherkin в приёмке, ссылку на FR/NFR в Цели.
Если указан --srs или рядом есть docs/02-requirements.md — проверяет существование FR/NFR-ID.
Эпик → история → задача: задача с номером больше LEGACY_LAST обязана иметь `story: US-NNN`
(и `epic: EP-NN`, если у истории есть эпик) и строку «Закрывает: US-NNN сц. 1, 3» в «Приёмке»;
у старых задач отсутствие — предупреждение, exit не меняется.
Вывод: file:line: message; exit 1 при ошибках, иначе 0.
"""
import os
import re
import sys

KEYS = ["id", "status", "owner", "requirements", "depends_on", "branch", "pr",
        "review_rounds", "started", "finished", "estimate_h", "progress"]
STATUSES = {"ready", "in_progress", "in_review", "changes_requested", "done", "blocked", "superseded"}
OWNERS = {"orchestrator", "analyst", "architect", "implementer", "reviewer", "qa", "acceptance", "ops"}
SECTIONS = ["## Цель", "## Контракт", "## Файлы", "## Приёмка", "## Не входит", "## Зависит от",
            "## Questions", "## MCP-инструменты"]
OPTIONAL_KEYS = ["story", "epic"]
LEGACY_LAST = 0  # номер последней задачи, написанной до правила «эпик → история → задача»; 0 — правило для всех
STORY_RE = re.compile(r"^US-\d{3,}$")
EPIC_RE = re.compile(r"^EP-\d{2,}$")
CLOSES_RE = re.compile(r"Закрывает:\s*(US-\d{3,})\s+сц\.?\s*(\d[\d, ]*)")
STORY_EST_H = 1.5  # история крупнее — дробится на несколько задач
REQ_RE = re.compile(r"^(FR|NFR)-\d{3,}$")
TASK_RE = re.compile(r"^T-\d{3,}$")
GHERKIN_KW = {
    "scenario": re.compile(r"^\s*(Сценарий|Scenario)\b", re.I),
    "given": re.compile(r"^\s*(Дано|Given)\b", re.I),
    "when": re.compile(r"^\s*(Когда|When)\b", re.I),
    "then": re.compile(r"^\s*(Тогда|Then)\b", re.I),
}
PLACEHOLDERS = {"", "—", "-", "–", "tbd", "todo", "нет", "n/a", "…", "..."}


def parse_list(val):
    val = val.strip()
    if val in ("", "[]", "null", "~"):
        return []
    if val.startswith("[") and val.endswith("]"):
        inner = val[1:-1].strip()
        return [x.strip().strip("'\"") for x in inner.split(",") if x.strip()]
    return [val.strip("'\"")]


def parse_frontmatter(lines, path):
    errors = []
    if not lines or lines[0].strip() != "---":
        return None, 0, [f"{path}:1: файл должен начинаться с `---` (frontmatter)"]
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        return None, 0, [f"{path}:1: frontmatter не закрыт `---`"]
    fm = {}
    for i in range(1, end):
        l = lines[i]
        if not l.strip():
            continue
        m = re.match(r"^([a-z_]+):\s*(.*)$", l)
        if not m:
            errors.append(f"{path}:{i + 1}: строка frontmatter не вида `key: value`")
            continue
        fm[m.group(1)] = (m.group(2).strip(), i + 1)
    return fm, end, errors


def load_srs_ids(srs_path):
    ids = set()
    try:
        with open(srs_path, encoding="utf-8") as f:
            for l in f:
                ids.update(re.findall(r"\b(?:FR|NFR)-\d{3,}\b", l))
    except OSError:
        return None
    return ids or None


def section_bodies(lines, start):
    """{header: (line_no, [body lines])} для разделов `## ` после frontmatter."""
    out = {}
    order = []
    cur = None
    for i in range(start, len(lines)):
        l = lines[i]
        if l.startswith("## "):
            cur = l.strip()
            out[cur] = (i + 1, [])
            order.append(cur)
        elif cur:
            out[cur][1].append(l)
    return out, order


def items(body):
    return [re.sub(r"^\s*[-*]\s+", "", l).strip() for l in body if re.match(r"^\s*[-*]\s+\S", l)]


def story_info(stories_dir, sid):
    """(путь, epic, номера сценариев) истории или None, если файла нет."""
    if not stories_dir:
        return None
    p = os.path.join(stories_dir, sid + ".md")
    if not os.path.isfile(p):
        return None
    with open(p, encoding="utf-8") as f:
        text = f.read()
    m = re.search(r"^epic:\s*(\S+)", text, re.M)
    nums = {int(n) for n in re.findall(r"^#{2,4}\s*Сценарий\s+(\d+)", text, re.M)}
    return p, (m.group(1) if m else None), nums


def check_story(path, tid, fm, secs, stories_dir, warnings):
    """Связь задачи с историей: ошибки для новых задач, предупреждения для старых."""
    errors = []
    m = TASK_RE.match(tid) and re.search(r"\d+", tid)
    legacy = not m or int(m.group()) <= LEGACY_LAST
    sink = warnings if legacy else errors
    tag = "предупреждение: " if legacy else ""
    story, sl = fm.get("story", ("", 1))
    epic, el = fm.get("epic", ("", 1))
    if not story:
        sink.append(f"{path}:1: {tag}нет `story: US-NNN` — задача закрывает часть истории")
        return errors
    if not STORY_RE.match(story):
        errors.append(f"{path}:{sl}: story «{story}» не вида US-NNN")
        return errors
    if epic and not EPIC_RE.match(epic):
        errors.append(f"{path}:{el}: epic «{epic}» не вида EP-NN")
    info = story_info(stories_dir, story)
    if stories_dir and info is None:
        sink.append(f"{path}:{sl}: {tag}история {story} не найдена в {stories_dir}")
    if info and info[1] and epic != info[1]:
        sink.append(f"{path}:{el}: {tag}epic «{epic or '—'}» не совпадает с эпиком истории {story} ({info[1]})")
    l0, body = secs.get("## Приёмка", (0, []))
    closes = [c for c in CLOSES_RE.finditer(chr(10).join(body))]
    if not closes:
        sink.append(f"{path}:{l0}: {tag}в «Приёмке» нет строки «Закрывает: {story} сц. N, M»")
    for c in closes:
        if c.group(1) != story:
            sink.append(f"{path}:{l0}: {tag}«Закрывает: {c.group(1)}» — не история задачи ({story})")
            continue
        nums = {int(n) for n in re.findall(r"\d+", c.group(2))}
        if info and info[2] and nums - info[2]:
            sink.append(f"{path}:{l0}: {tag}в {story} нет сценариев {sorted(nums - info[2])}")
    try:
        if not legacy and float(fm.get("estimate_h", ("0", 1))[0]) > STORY_EST_H:
            warnings.append(f"{path}:{fm['estimate_h'][1]}: предупреждение: estimate_h > {STORY_EST_H} — дроби историю на задачи по сценариям")
    except ValueError:
        pass
    return errors


def check_file(path, srs_ids, stories_dir=None, warnings=None):
    errors = []
    warnings = [] if warnings is None else warnings
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError as e:
        return [f"{path}:0: cannot read: {e}"]

    fm, end, errs = parse_frontmatter(lines, path)
    errors += errs
    if fm is None:
        return errors

    for k in KEYS:
        if k not in fm:
            errors.append(f"{path}:1: в frontmatter нет ключа `{k}`")
    extra = [k for k in fm if k not in KEYS + OPTIONAL_KEYS]
    for k in extra:
        errors.append(f"{path}:{fm[k][1]}: лишний ключ frontmatter `{k}`")

    def val(k):
        return fm[k][0] if k in fm else ""

    def ln(k):
        return fm[k][1] if k in fm else 1

    tid = val("id")
    if not TASK_RE.match(tid):
        errors.append(f"{path}:{ln('id')}: id «{tid}» не вида T-NNN")
    else:
        base = os.path.basename(path)
        if not base.startswith(tid):
            errors.append(f"{path}:{ln('id')}: имя файла «{base}» не начинается с id {tid}")
        title = next((l for l in lines[end + 1:] if l.startswith("# ")), "")
        if not title.startswith(f"# {tid}:"):
            errors.append(f"{path}:{end + 2}: заголовок должен быть `# {tid}: <название>`")

    if val("status") not in STATUSES:
        errors.append(f"{path}:{ln('status')}: status «{val('status')}» не из {sorted(STATUSES)}")
    if val("owner") not in OWNERS:
        errors.append(f"{path}:{ln('owner')}: owner «{val('owner')}» не из списка агентов")

    reqs = parse_list(val("requirements"))
    if not reqs:
        errors.append(f"{path}:{ln('requirements')}: requirements пуст — задача без FR/NFR удаляется")
    for r in reqs:
        if not REQ_RE.match(r):
            errors.append(f"{path}:{ln('requirements')}: requirements содержит «{r}» — не FR-NNN/NFR-NNN")
        elif srs_ids is not None and r not in srs_ids:
            errors.append(f"{path}:{ln('requirements')}: {r} отсутствует в SRS")

    deps = parse_list(val("depends_on"))
    for d in deps:
        if not TASK_RE.match(d):
            errors.append(f"{path}:{ln('depends_on')}: depends_on содержит «{d}» — не T-NNN")
        if d == tid:
            errors.append(f"{path}:{ln('depends_on')}: задача зависит от себя")
    if tid == "T-000" and deps:
        errors.append(f"{path}:{ln('depends_on')}: T-000 (контракты) не может зависеть от других задач")

    try:
        est = float(val("estimate_h"))
        if not (0 < est <= 8):
            errors.append(f"{path}:{ln('estimate_h')}: estimate_h={est} вне (0, 8] — режь задачу")
    except ValueError:
        errors.append(f"{path}:{ln('estimate_h')}: estimate_h «{val('estimate_h')}» не число")

    rr = val("review_rounds")
    if not re.fullmatch(r"[0-3]", rr):
        errors.append(f"{path}:{ln('review_rounds')}: review_rounds «{rr}» должен быть целым 0–3")
    if not (re.fullmatch(r"\d+", val("progress")) and 0 <= int(val("progress")) <= 100):
        errors.append(f"{path}:{ln('progress')}: progress «{val('progress')}» не целое 0–100")
    if val("branch") not in ("null", "~", "") and not re.fullmatch(r"[\w./-]+", val("branch")):
        errors.append(f"{path}:{ln('branch')}: branch содержит недопустимые символы")

    secs, order = section_bodies(lines, end + 1)
    present = [s for s in SECTIONS if s in secs]
    for s in SECTIONS:
        if s not in secs:
            errors.append(f"{path}:0: отсутствует раздел «{s}»")
    if [s for s in order if s in SECTIONS] != present:
        errors.append(f"{path}:0: разделы идут не в заданном порядке")

    if "## Цель" in secs:
        l0, body = secs["## Цель"]
        text = " ".join(body)
        if not re.search(r"\b(FR|NFR)-\d{3,}\b", text):
            errors.append(f"{path}:{l0}: «Цель» не ссылается на FR/NFR-ID")

    if "## Файлы" in secs:
        l0, body = secs["## Файлы"]
        files = items(body)
        paths = [f for f in files if re.search(r"[\w-]+\.[\w]+|/[\w-]+", f.split("(")[0])]
        if not paths:
            errors.append(f"{path}:{l0}: «Файлы» — нужен ≥ 1 пункт с путём к файлу")
        for f in files:
            p = f.split("(")[0].strip()
            if p.endswith("/") or ("." not in os.path.basename(p) and p):
                errors.append(f"{path}:{l0}: «Файлы»: «{p}» — каталог, нужен файл")

    if "## Не входит" in secs:
        l0, body = secs["## Не входит"]
        its = [x for x in items(body) if x.lower().strip(".") not in PLACEHOLDERS and len(x) > 3]
        if not its:
            errors.append(f"{path}:{l0}: «Не входит» пуст или содержит только заглушку")

    if "## Приёмка" in secs:
        l0, body = secs["## Приёмка"]
        found = {k: any(rx.match(l) for l in body) for k, rx in GHERKIN_KW.items()}
        missing = [k for k, v in found.items() if not v]
        if missing:
            errors.append(f"{path}:{l0}: «Приёмка» без полного Gherkin-сценария (нет: {', '.join(missing)})")

    errors += check_story(path, tid, fm, secs, stories_dir, warnings)
    return errors


def main():
    args = [a for a in sys.argv[1:]]
    srs = None
    if "--srs" in args:
        i = args.index("--srs")
        srs = args[i + 1]
        del args[i:i + 2]
    if len(args) != 1:
        print("usage: check_task.py <T-NNN.md | tasks/> [--srs docs/02-requirements.md]")
        return 2
    target = args[0]
    if srs is None:
        guess = os.path.join(os.path.dirname(os.path.abspath(target.rstrip("/"))), "..", "docs", "02-requirements.md")
        if os.path.isfile(guess):
            srs = guess
    srs_ids = load_srs_ids(srs) if srs else None
    stories = os.path.join(os.path.dirname(os.path.abspath(target.rstrip("/"))), "..", "docs", "02-stories")
    if os.path.isdir(target):
        stories = os.path.join(os.path.abspath(target), "..", "docs", "02-stories")
    stories = os.path.normpath(stories) if os.path.isdir(stories) else None

    files = []
    if os.path.isdir(target):
        for n in sorted(os.listdir(target)):
            if re.match(r"^T-\d{3,}.*\.md$", n):
                files.append(os.path.join(target, n))
        if not files:
            print(f"{target}:0: нет файлов T-NNN*.md")
            return 1
    else:
        files = [target]

    errors, warnings = [], []
    for f in files:
        errors += check_file(f, srs_ids, stories, warnings)
    for w in warnings:
        print(w)
    for e in errors:
        print(e)
    if errors:
        print(f"{len(errors)} problem(s) in {len(files)} task(s)")
        return 1
    print(f"OK: {len(files)} task(s) ready")
    return 0


if __name__ == "__main__":
    sys.exit(main())
