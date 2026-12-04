#!/usr/bin/env python3
"""Заморозка объёма итерации: пишет status: frozen и sha256 списка задач в docs/04-plan.md.

Использование:
  freeze.py <docs/04-plan.md> <tasks/> [--refreeze --reason CR-NNN] [--telemetry telemetry/events.jsonl] [--dry-run]

Печатает проблемы file:line: message; exit 1 при ошибках (ничего не записывается), exit 0 при успехе.
Также содержит функции нормализации и хэширования, которые использует freeze_check.py.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import sys

MUTABLE_FIELDS = {"status", "progress", "review_rounds", "owner", "branch", "pr", "started", "finished", "updated"}
MUTABLE_SECTIONS = {"questions", "status"}


# ---------- разбор задач ----------

def read_text(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read().replace("\r\n", "\n")


def split_frontmatter(text):
    """Возвращает (fm_lines, body_lines, body_offset). body_offset — номер первой строки тела (1-based)."""
    lines = text.split("\n")
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                return lines[1:i], lines[i + 1:], i + 2
    return [], lines, 1


def fm_get(fm_lines, key):
    for line in fm_lines:
        m = re.match(rf"^{re.escape(key)}:\s*(.*)$", line)
        if m:
            return m.group(1).split("#")[0].strip()
    return None


def fm_list(value):
    if value is None:
        return []
    m = re.fullmatch(r"\[(.*)\]", value.strip())
    inner = m.group(1) if m else value
    return [x.strip().strip("'\"") for x in inner.split(",") if x.strip()]


def normalize_task(text):
    """Возвращает (normalized_text, [(orig_line_no, line, label)]) — список строк с меткой раздела/поля."""
    fm_lines, body_lines, body_offset = split_frontmatter(text)
    kept = []  # (orig_line_no, text, label)
    skip_block = False
    for i, line in enumerate(fm_lines):
        m = re.match(r"^([A-Za-z_][\w-]*):", line)
        if m:
            skip_block = m.group(1) in MUTABLE_FIELDS
            if skip_block:
                continue
            kept.append((i + 2, line.rstrip(), f"поле «{m.group(1)}»"))
        elif skip_block and re.match(r"^\s+", line):
            continue  # продолжение многострочного изменяемого поля
        else:
            kept.append((i + 2, line.rstrip(), "frontmatter"))
    kept.append((body_offset - 1, "---", "frontmatter"))
    skipping = False
    label = "тело"
    for j, line in enumerate(body_lines):
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            name = m.group(1).strip().lower()
            skipping = name in MUTABLE_SECTIONS
            label = f"раздел «## {m.group(1).strip()}»"
            if skipping:
                continue
        if skipping:
            continue
        kept.append((body_offset + j, line.rstrip(), label))
    while kept and kept[-1][1] == "":
        kept.pop()
    normalized = "\n".join(k[1] for k in kept)
    return normalized, kept


def load_tasks(tasks_dir):
    """Возвращает {task_id: {path, text, fm, iteration, hotfix}} по всем tasks/T-*.md."""
    tasks = {}
    if not os.path.isdir(tasks_dir):
        return tasks
    for name in sorted(os.listdir(tasks_dir)):
        if not re.match(r"T-\d+\.md$", name):
            continue
        path = os.path.join(tasks_dir, name)
        text = read_text(path)
        fm, _, _ = split_frontmatter(text)
        tid = fm_get(fm, "id") or name[:-3]
        tasks[tid] = {
            "path": path,
            "text": text,
            "fm": fm,
            "iteration": fm_get(fm, "iteration"),
            "hotfix": fm_get(fm, "hotfix"),
        }
    return tasks


def task_sort_key(tid):
    m = re.search(r"(\d+)", tid)
    return (int(m.group(1)) if m else 0, tid)


def compute_hash(tasks, task_ids):
    h = hashlib.sha256()
    for tid in sorted(task_ids, key=task_sort_key):
        norm, _ = normalize_task(tasks[tid]["text"])
        h.update(f"<<{tid}>>\n{norm}\n".encode("utf-8"))
    return h.hexdigest()


# ---------- план ----------

def plan_tasks(plan_text):
    """ID задач из раздела ## Задачи плана (строки таблицы или списка, содержащие T-NNN)."""
    _, body, offset = split_frontmatter(plan_text)
    ids, in_section = [], False
    for line in body:
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            in_section = m.group(1).strip().lower().startswith("задачи")
            continue
        if in_section:
            for t in re.findall(r"\bT-\d+\b", line):
                if t not in ids:
                    ids.append(t)
    return ids


def set_fm_fields(plan_text, fields):
    """Перезаписывает/добавляет поля frontmatter плана; возвращает новый текст."""
    lines = plan_text.split("\n")
    if not lines or lines[0].strip() != "---":
        fm = [f"{k}: {v}" for k, v in fields.items()]
        return "\n".join(["---", *fm, "---", *lines])
    end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    fm = lines[1:end]
    done = set()
    out = []
    for line in fm:
        m = re.match(r"^([A-Za-z_][\w-]*):", line)
        if m and m.group(1) in fields:
            out.append(f"{m.group(1)}: {fields[m.group(1)]}")
            done.add(m.group(1))
        else:
            out.append(line)
    for k, v in fields.items():
        if k not in done:
            out.append(f"{k}: {v}")
    return "\n".join(["---", *out, "---", *lines[end + 1:]])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan")
    ap.add_argument("tasks_dir")
    ap.add_argument("--refreeze", action="store_true", help="перезаморозка после принятого CR/hotfix")
    ap.add_argument("--reason", default="", help="CR-NNN для перезаморозки")
    ap.add_argument("--telemetry", default=None, help="путь к events.jsonl (по умолчанию telemetry/events.jsonl рядом с docs/)")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    problems = []
    try:
        plan_text = read_text(args.plan)
    except OSError as exc:
        print(f"{args.plan}:0: не удалось прочитать: {exc}")
        return 1
    fm, _, _ = split_frontmatter(plan_text)
    iteration = fm_get(fm, "iteration")
    status = fm_get(fm, "status")
    if iteration is None:
        problems.append(f"{args.plan}:1: во frontmatter нет поля iteration")
    if status == "frozen" and not args.refreeze:
        problems.append(f"{args.plan}:1: план уже frozen; для перезаморозки используй --refreeze --reason CR-NNN")
    if args.refreeze and not re.fullmatch(r"CR-\d{3,}", args.reason):
        problems.append(f"{args.plan}:1: --refreeze требует --reason CR-NNN")

    ids = plan_tasks(plan_text)
    if not ids:
        problems.append(f"{args.plan}:1: в разделе «## Задачи» нет ни одного T-NNN")
    tasks = load_tasks(args.tasks_dir)
    for tid in ids:
        if tid not in tasks:
            problems.append(f"{args.tasks_dir}:0: задача {tid} из плана не найдена в каталоге")
        elif iteration is not None and tasks[tid]["iteration"] not in (None, iteration):
            problems.append(f"{tasks[tid]['path']}:1: iteration={tasks[tid]['iteration']} не совпадает с планом ({iteration})")
    for tid, t in tasks.items():
        if t["iteration"] == iteration and tid not in ids and not t["hotfix"]:
            problems.append(f"{t['path']}:1: задача {tid} итерации {iteration} отсутствует в «## Задачи» плана")
    if problems:
        for p in problems:
            print(p)
        print(f"Заморозка не выполнена: {len(problems)} проблем")
        return 1

    frozen_ids = [t for t in ids if not tasks[t]["hotfix"]]
    digest = compute_hash(tasks, frozen_ids)
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    fields = {
        "status": "frozen",
        "frozen_at": now,
        "frozen_tasks": "[" + ", ".join(sorted(frozen_ids, key=task_sort_key)) + "]",
        "scope_sha256": digest,
    }
    if args.refreeze:
        fields["refreeze_reason"] = args.reason
    new_text = set_fm_fields(plan_text, fields)
    event = {
        "event": "scope_refrozen" if args.refreeze else "scope_frozen",
        "ts": now,
        "iteration": int(iteration) if str(iteration).isdigit() else iteration,
        "sha256": digest,
        "tasks": len(frozen_ids),
    }
    if args.refreeze:
        event["reason"] = args.reason
    if args.dry_run:
        print(f"[dry-run] sha256={digest} tasks={len(frozen_ids)}")
        return 0
    with open(args.plan, "w", encoding="utf-8") as fh:
        fh.write(new_text)
    # снимки нормализованного текста — чтобы freeze_check.py мог назвать изменённый раздел
    snap_dir = os.path.join(os.path.dirname(os.path.abspath(args.plan)), ".scope-snapshot")
    os.makedirs(snap_dir, exist_ok=True)
    for old in os.listdir(snap_dir):
        if old.endswith(".norm"):
            os.remove(os.path.join(snap_dir, old))
    for tid in frozen_ids:
        norm, _ = normalize_task(tasks[tid]["text"])
        with open(os.path.join(snap_dir, f"{tid}.norm"), "w", encoding="utf-8") as fh:
            fh.write(norm)
    tele = args.telemetry
    if tele is None:
        root = os.path.dirname(os.path.dirname(os.path.abspath(args.plan)))
        tele = os.path.join(root, "telemetry", "events.jsonl")
    try:
        os.makedirs(os.path.dirname(tele), exist_ok=True)
        with open(tele, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")
    except OSError as exc:
        print(f"{tele}:0: предупреждение: не удалось записать телеметрию: {exc}")
    print(f"OK: {args.plan} frozen, tasks={len(frozen_ids)}, sha256={digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
