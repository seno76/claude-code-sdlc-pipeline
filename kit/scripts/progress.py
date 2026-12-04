#!/usr/bin/env python3
"""Строка прогресса для консоли и статус-бара Claude Code.

  progress.py            → одна строка
  progress.py --full     → подробная сводка по задачам

Пример: [4 Реализация] итерация 2 · задачи 6/10 (60%) ▓▓▓▓▓▓░░░░ · T-014 in_review 100% (ревью 2/3) · осталось ~4 задач, ~16 ч · ждём: —
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pipeline_lib as pl  # noqa: E402

BAR = 10
STAGE_WEIGHT = {0: 5, 1: 10, 2: 15, 3: 10, 4: 35, 5: 10, 6: 10, 7: 5}  # вклад этапа в общий прогресс итерации


def bar(p: float) -> str:
    n = round(p / 100 * BAR)
    return "▓" * n + "░" * (BAR - n)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", action="store_true")
    a = ap.parse_args()

    st = pl.read_state()
    stage = int(st.get("stage") or 0)
    tasks = pl.all_tasks()
    active = [t for t in tasks if t["status"] not in ("superseded",)]
    done = [t for t in active if t["status"] == "done"]
    cur = [t for t in active if t["status"] in ("in_progress", "in_review", "changes_requested")]
    blocked = [t for t in active if t["status"] == "blocked"]

    # прогресс задач: done = 100, остальные — по полю progress
    if active:
        task_pct = sum(100 if t["status"] == "done" else int(t.get("progress") or 0) for t in active) / len(active)
    else:
        task_pct = 0.0
    # общий прогресс итерации: завершённые этапы + доля текущего
    total = sum(STAGE_WEIGHT[s] for s in range(stage))
    if stage in (4, 5):
        total += (STAGE_WEIGHT[4] + STAGE_WEIGHT[5]) * task_pct / 100
    elif stage < 8:
        total += STAGE_WEIGHT[stage] * 0.5
    total = min(100.0, total)

    remaining = [t for t in active if t["status"] not in ("done",)]
    rem_h = sum(float(t.get("estimate_h") or 4) * (1 - (int(t.get("progress") or 0) / 100)) for t in remaining)

    cur_str = ", ".join(
        f"{t['id']} {t['status']} {t.get('progress', 0)}%" + (f" (ревью {t['review_rounds']}/3)" if t.get("review_rounds") else "")
        for t in cur[:3]
    ) or "—"
    waiting = st.get("waiting_for") or "—"
    name = pl.STAGE_NAMES.get(stage, "?")

    line = (
        f"[{stage} {name}] итерация {st.get('iteration', 1)} · "
        f"итерация {total:.0f}% {bar(total)} · "
        f"задачи {len(done)}/{len(active)} ({task_pct:.0f}%) {bar(task_pct)} · "
        f"{cur_str} · осталось ~{len(remaining)} задач, ~{rem_h:.0f} ч"
        + (f" · blocked: {len(blocked)}" if blocked else "")
        + f" · ждём: {waiting}"
    )
    print(line)
    if a.full:
        print()
        for t in active:
            print(f"  {t['id']:<7} {t['status']:<18} {bar(100 if t['status']=='done' else int(t.get('progress') or 0))} "
                  f"{(100 if t['status']=='done' else t.get('progress', 0)):>3}%  ревью {t.get('review_rounds', 0)}  {t.get('owner') or ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
