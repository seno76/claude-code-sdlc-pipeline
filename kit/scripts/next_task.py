#!/usr/bin/env python3
"""Следующая задача по DAG: ready, все depends_on done, не пересекается по файлам с in_progress.

  next_task.py              → одна задача (ID) или пусто
  next_task.py --all-ready  → все задачи, которые можно запускать параллельно прямо сейчас
  next_task.py --summary    → сводка по статусам и критический путь
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pipeline_lib as pl  # noqa: E402


def runnable(tasks: list[dict]) -> list[dict]:
    by_id = {t["id"]: t for t in tasks}
    busy_files: set[str] = set()
    for t in tasks:
        if t["status"] in ("in_progress", "in_review", "changes_requested"):
            busy_files.update(t["_files"])
    out = []
    taken: set[str] = set(busy_files)
    for t in tasks:
        if t["status"] != "ready":
            continue
        deps_ok = all(by_id.get(d, {}).get("status") == "done" for d in t["depends_on"])
        if not deps_ok:
            continue
        if set(t["_files"]) & taken:
            continue
        out.append(t)
        taken.update(t["_files"])
    return out


def critical_path(tasks: list[dict]) -> list[str]:
    by_id = {t["id"]: t for t in tasks}
    memo: dict[str, tuple[float, list[str]]] = {}

    def longest(tid: str) -> tuple[float, list[str]]:
        if tid in memo:
            return memo[tid]
        t = by_id.get(tid)
        if not t:
            return 0.0, []
        est = float(t.get("estimate_h") or 4)
        best: tuple[float, list[str]] = (0.0, [])
        for d in t["depends_on"]:
            cand = longest(d)
            if cand[0] > best[0]:
                best = cand
        memo[tid] = (best[0] + est, best[1] + [tid])
        return memo[tid]

    best: tuple[float, list[str]] = (0.0, [])
    for t in tasks:
        if t["status"] in ("done", "superseded"):
            continue
        c = longest(t["id"])
        if c[0] > best[0]:
            best = c
    return best[1]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all-ready", action="store_true")
    ap.add_argument("--summary", action="store_true")
    a = ap.parse_args()
    tasks = pl.all_tasks()
    if not tasks:
        print("tasks/ пуст", file=sys.stderr)
        return 1
    if a.summary:
        counts = {s: 0 for s in pl.STATUSES}
        for t in tasks:
            counts[t["status"]] = counts.get(t["status"], 0) + 1
        print("Статусы: " + ", ".join(f"{k}={v}" for k, v in counts.items() if v))
        print("Критический путь: " + " → ".join(critical_path(tasks)))
        print("Можно запускать сейчас: " + ", ".join(t["id"] for t in runnable(tasks)) or "—")
        return 0
    r = runnable(tasks)
    if a.all_ready:
        print("\n".join(t["id"] for t in r))
    elif r:
        print(r[0]["id"])
        if len(r) > 1:  # одна строка в stdout для скриптов, подсказка о параллели — в stderr
            rest = ", ".join(t["id"] for t in r[1:])
            print(f"ещё ready без пересечения по файлам: {rest} — держи в работе 2 задачи (--all-ready)",
                  file=sys.stderr)
    return 0 if r or a.summary else 2


if __name__ == "__main__":
    sys.exit(main())
