#!/usr/bin/env python3
"""Отчёт по telemetry/events.jsonl → docs/06-pipeline-metrics.md (или stdout с --stdout).

События пишут хуки и task_status.py. Поля: ts, iteration, stage, event, agent, task, duration_s,
tokens_in, tokens_out, tool_calls, gate_result, review_round, category, note.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pipeline_lib as pl  # noqa: E402

THRESHOLDS = {
    "stage_share": ("доля времени этапа при сложности ≤ 2", 0.25, "сократить скиллы этапа (меньше вопросов, короче шаблон)"),
    "gate_fail": ("доля возвратов на воротах", 0.40, "уточнить входной артефакт этапа (artifact-contract)"),
    "review_rounds": ("среднее число раундов ревью", 1.5, "добавить правило в stack-profile / review-checklist"),
    "false_claim": ("ложные заявки о готовности", 0, "усилить self-check, увеличить выборку teamlead"),
    "human_wait": ("доля времени ожидания человека", 0.30, "копить вопросы и задавать пакетом"),
    "estimate_err": ("отклонение факта от оценки", 0.5, "калибровать effort-estimate по категории задач"),
    "disk_leak": ("прогоны, не вернувшие диск к базе (CLEAN: FAIL)", 0, "разобрать лишние пути из вывода run_clean, дописать .gitignore или «Очистку» скилла"),
}


def load() -> list[dict]:
    if not pl.TELEMETRY.exists():
        return []
    out = []
    for line in pl.TELEMETRY.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return out


def ts(e: dict) -> datetime | None:
    try:
        return datetime.strptime(e["ts"], "%Y-%m-%dT%H:%M:%SZ")
    except Exception:
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stdout", action="store_true")
    ap.add_argument("--iteration", type=int)
    a = ap.parse_args()
    ev = load()
    if a.iteration:
        ev = [e for e in ev if e.get("iteration") == a.iteration]
    if not ev:
        print("telemetry/events.jsonl пуст", file=sys.stderr)
        return 1
    state = pl.read_state()
    complexity = state.get("complexity")

    # время и токены по этапу
    stage_dur = defaultdict(float)
    stage_tok = defaultdict(int)
    for e in ev:
        s = e.get("stage")
        stage_dur[s] += float(e.get("duration_s") or 0)
        stage_tok[s] += int(e.get("tokens_in") or 0) + int(e.get("tokens_out") or 0)
    total_dur = sum(stage_dur.values()) or 1.0

    # ворота
    gates = [e for e in ev if e.get("event") == "gate"]
    gate_fail = sum(1 for e in gates if e.get("gate_result") == "fail") / len(gates) if gates else 0.0

    # раунды ревью и категории
    rr = defaultdict(int)
    cats = defaultdict(int)
    for e in ev:
        if e.get("event") == "task_update" and "review_rounds" in e:
            rr[e.get("task")] = max(rr[e.get("task")], int(e["review_rounds"]))
        if e.get("category"):
            cats[e["category"]] += 1
    avg_rr = sum(rr.values()) / len(rr) if rr else 0.0

    false_claims = [e for e in ev if e.get("event") == "false_claim"]

    # ожидание человека: от события waiting_human до следующего события approvals
    wait = 0.0
    start = None
    for e in sorted(ev, key=lambda x: x.get("ts", "")):
        if e.get("event") == "waiting_human":
            start = ts(e)
        elif e.get("event") == "human_answered" and start:
            t2 = ts(e)
            if t2:
                wait += (t2 - start).total_seconds()
            start = None
    human_share = wait / total_dur if total_dur else 0.0

    # оценка vs факт
    est_err = []
    for t in pl.all_tasks():
        if t["status"] == "done" and t.get("started") and t.get("finished") and t.get("estimate_h"):
            try:
                s = datetime.strptime(t["started"], "%Y-%m-%dT%H:%M:%SZ")
                f = datetime.strptime(t["finished"], "%Y-%m-%dT%H:%M:%SZ")
                fact = (f - s).total_seconds() / 3600
                est_err.append(abs(fact - float(t["estimate_h"])) / float(t["estimate_h"]))
            except Exception:
                pass
    est = sum(est_err) / len(est_err) if est_err else 0.0

    crs = [e for e in ev if e.get("event") == "change_request"]

    lines = []
    lines.append(f"# Метрики конвейера — итерация {a.iteration or state.get('iteration')}")
    lines.append("")
    lines.append(f"Сложность проекта: {complexity if complexity is not None else 'не задана'}; событий: {len(ev)}; общее время: {total_dur/3600:.1f} ч.")
    lines.append("")
    lines.append("## Время и токены по этапам")
    lines.append("")
    lines.append("| Этап | Время, ч | Доля | Токены | Сигнал |")
    lines.append("| --- | --- | --- | --- | --- |")
    flags = []
    for s in sorted(k for k in stage_dur if k is not None):
        share = stage_dur[s] / total_dur
        sig = ""
        if complexity is not None and int(complexity) <= 2 and s in (0, 1, 2) and share > THRESHOLDS["stage_share"][1]:
            sig = "⚠ перерасход на лёгком проекте"
            flags.append(f"Этап {s} ({pl.STAGE_NAMES.get(s)}): {share:.0%} времени при сложности {complexity} → {THRESHOLDS['stage_share'][2]}")
        lines.append(f"| {s} {pl.STAGE_NAMES.get(s, '')} | {stage_dur[s]/3600:.1f} | {share:.0%} | {stage_tok[s]} | {sig} |")
    lines.append("")
    lines.append("## Показатели качества процесса")
    lines.append("")
    lines.append("| Метрика | Значение | Порог | Статус |")
    lines.append("| --- | --- | --- | --- |")

    def row(key, val, fmt):
        name, thr, fix = THRESHOLDS[key]
        bad = val > thr
        if bad:
            flags.append(f"{name}: {fmt.format(val)} > {fmt.format(thr)} → {fix}")
        lines.append(f"| {name} | {fmt.format(val)} | ≤ {fmt.format(thr)} | {'⚠' if bad else 'ok'} |")

    row("gate_fail", gate_fail, "{:.0%}")
    row("review_rounds", avg_rr, "{:.2f}")
    row("false_claim", len(false_claims), "{:.0f}")
    row("human_wait", human_share, "{:.0%}")
    row("estimate_err", est, "{:.0%}")
    cleanups = [e for e in ev if e.get("event") in ("cleanup", "cleanup_sweep")]
    leaks = [e for e in cleanups if not e.get("ok")]
    row("disk_leak", len(leaks), "{:.0f}")
    if cleanups:
        lines.append(f"| прогонов под run_clean / дочищено после обрыва | {len(cleanups)} / "
                     f"{sum(e.get('event') == 'cleanup_sweep' for e in cleanups)} | — | ok |")
    lines.append(f"| CR за итерацию | {len(crs)} | — | {'⚠ проверить этап 1' if len(crs) > 5 else 'ok'} |")
    if cats:
        lines.append("")
        lines.append("## Причины возвратов с ревью")
        lines.append("")
        lines.append("| Категория | Число |")
        lines.append("| --- | --- |")
        for c, n in sorted(cats.items(), key=lambda x: -x[1]):
            lines.append(f"| {c} | {n} |")
        top = max(cats.values()) / sum(cats.values())
        if top > 0.5:
            flags.append("Одна категория возвратов > 50 % → добавить правило в stack-profile или чек-лист ревью")
    if false_claims:
        lines.append("")
        lines.append("## Ложные заявки о готовности")
        lines.append("")
        for e in false_claims:
            lines.append(f"- {e.get('ts')} {e.get('agent')} {e.get('task') or ''}: {e.get('note') or ''}")
    lines.append("")
    lines.append("## Что менять в конвейере")
    lines.append("")
    if flags:
        for f in flags:
            lines.append(f"- {f}")
    else:
        lines.append("- Порогов не превышено. Правок скиллов не требуется.")
    text = "\n".join(lines) + "\n"
    if a.stdout:
        print(text)
    else:
        out = pl.ROOT / "docs" / "06-pipeline-metrics.md"
        out.write_text(text, encoding="utf-8")
        print(f"записано {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
