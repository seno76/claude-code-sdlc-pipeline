#!/usr/bin/env python3
"""Пора ли полный аудит тестов: сколько задач закрыто после последнего зелёного `check.sh --full`.

  python3 scripts/full_test_due.py            # строка для человека + последняя строка FULL_TEST: not_due|due|required

Правило (скилл full-test-audit): полный аудит — после блока из 10–12 закрытых задач.
  < 10  not_due   — достаточно проверок «по задаче»;
  10–11 due       — запустить в ближайшей паузе (нет задач in_progress/in_review);
  ≥ 12  required  — новые задачи не раздаются, пока аудит не пройден.
Счётчик обнуляет только зелёный полный прогон (событие check_run mode=full result=OK в telemetry/events.jsonl).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pipeline_lib as pl  # noqa: E402

DUE, REQUIRED = 10, 12


def status() -> tuple[str, list[str], str | None]:
    ev = []
    if pl.TELEMETRY.exists():
        for line in pl.TELEMETRY.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                ev.append(json.loads(line))
            except ValueError:
                pass
    last_full = None
    for e in ev:
        if e.get("event") == "check_run" and e.get("mode") == "full" and e.get("result") == "OK":
            last_full = e.get("ts")
        elif e.get("event") == "full_test_baseline":  # точка отсчёта без прогона (см. note события)
            last_full = e.get("ts")
    done = []
    for e in ev:
        if e.get("event") == "task_update" and e.get("status") == "done" and (not last_full or e.get("ts", "") > last_full):
            if e.get("task") and e["task"] not in done:
                done.append(e["task"])
    n = len(done)
    st = "required" if n >= REQUIRED else "due" if n >= DUE else "not_due"
    return st, done, last_full


def line() -> str:
    st, done, last = status()
    since = f"с последнего полного аудита ({last})" if last else "без полного аудита в телеметрии"
    word = {"not_due": f"рано, аудит после {DUE}–{REQUIRED}",
            "due": "пора полного аудита — в ближайшей паузе между задачами",
            "required": "полный аудит обязателен — новые задачи не раздаются"}[st]
    return f"Закрыто задач {since}: {len(done)}" + (f" ({', '.join(done)})" if done else "") + f" → {word}"


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    print(line())
    print(f"FULL_TEST: {status()[0]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
