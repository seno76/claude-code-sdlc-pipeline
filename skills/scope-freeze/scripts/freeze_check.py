#!/usr/bin/env python3
"""Проверка заморозки: сравнивает текущие tasks/T-*.md итерации с scope_sha256 из docs/04-plan.md.

Использование: freeze_check.py <docs/04-plan.md> <tasks/>

Игнорирует разделы ## Questions / ## Status и поля status, progress, review_rounds, owner, branch, pr,
started, finished, updated. Задачи с hotfix: CR-NNN не учитываются.
Печатает file:line: message; exit 1 при изменении содержимого, добавлении или удалении задач; exit 0 иначе.
Если план не заморожен (status != frozen) — exit 0 с предупреждением (проверять нечего).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from freeze import (compute_hash, fm_get, fm_list, load_tasks, normalize_task,  # noqa: E402
                    read_text, split_frontmatter, task_sort_key)

SNAPSHOT_DIRNAME = ".scope-snapshot"


def snapshot_path(plan_path, tid):
    root = os.path.dirname(os.path.abspath(plan_path))
    return os.path.join(root, SNAPSHOT_DIRNAME, f"{tid}.norm")


def main(plan_path, tasks_dir):
    try:
        plan_text = read_text(plan_path)
    except OSError as exc:
        print(f"{plan_path}:0: не удалось прочитать: {exc}")
        return 1
    fm, _, _ = split_frontmatter(plan_text)
    if fm_get(fm, "status") != "frozen":
        print(f"{plan_path}:1: предупреждение: план не заморожен (status != frozen), проверка пропущена")
        return 0
    expected = fm_get(fm, "scope_sha256")
    frozen = fm_list(fm_get(fm, "frozen_tasks"))
    iteration = fm_get(fm, "iteration")
    problems = []
    if not expected or len(expected) != 64:
        problems.append(f"{plan_path}:1: scope_sha256 отсутствует или повреждён")
    if not frozen:
        problems.append(f"{plan_path}:1: frozen_tasks пуст")
    if problems:
        return finish(problems)

    tasks = load_tasks(tasks_dir)
    present = []
    for tid in frozen:
        if tid not in tasks:
            problems.append(f"{os.path.join(tasks_dir, tid + '.md')}:0: задача {tid} удалена из итерации (была в frozen_tasks)")
        else:
            present.append(tid)
    for tid, t in tasks.items():
        if t["iteration"] == iteration and tid not in frozen and not t["hotfix"]:
            problems.append(f"{t['path']}:1: задача {tid} добавлена в итерацию {iteration} после заморозки")

    actual = compute_hash(tasks, present) if present else ""
    if actual != expected:
        # пытаемся локализовать изменение по снимкам нормализованного текста (если есть)
        localized = False
        for tid in present:
            snap = snapshot_path(plan_path, tid)
            if not os.path.isfile(snap):
                continue
            norm, kept = normalize_task(tasks[tid]["text"])
            with open(snap, encoding="utf-8") as fh:
                old = fh.read().split("\n")
            new = norm.split("\n")
            for idx in range(max(len(old), len(new))):
                o = old[idx] if idx < len(old) else None
                n = new[idx] if idx < len(new) else None
                if o != n:
                    line_no, _, label = kept[min(idx, len(kept) - 1)] if kept else (1, "", "тело")
                    problems.append(f"{tasks[tid]['path']}:{line_no}: {label} изменён после заморозки")
                    localized = True
                    break
        if not localized and not problems:
            problems.append(f"{plan_path}:1: содержимое задач изменено: sha256 {actual[:12]}… != {expected[:12]}… (снимков нет, см. git diff tasks/)")
        elif not localized:
            problems.append(f"{plan_path}:1: sha256 не совпадает: {actual[:12]}… != {expected[:12]}…")
    return finish(problems)


def finish(problems):
    for p in problems:
        print(p)
    if problems:
        print(f"Заморозка нарушена: {len(problems)} проблем. Верни задачи к зафиксированному тексту и подай change-request.")
        return 1
    print("OK: объём итерации не изменён")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("usage: freeze_check.py <docs/04-plan.md> <tasks/>")
        sys.exit(2)
    sys.exit(main(sys.argv[1], sys.argv[2]))
