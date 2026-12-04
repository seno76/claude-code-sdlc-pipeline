#!/usr/bin/env python3
"""Единственный способ менять статус и прогресс задачи. Агенты не правят frontmatter текстом.

  task_status.py T-014 --status in_progress --progress 5
  task_status.py T-014 --progress 60 --note "реализация готова"
  task_status.py T-014 --review-rounds +1 --status changes_requested
  task_status.py --event stage_done --stage 3        # событие телеметрии без задачи
  task_status.py T-014 --show

--status done сначала удаляет временные файлы задачи (scripts/tmp_mark.py clean): без TMP-CLEAN: OK
задача не закрывается; --skip-tmp-clean — аварийный обход с предупреждением.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pipeline_lib as pl  # noqa: E402

ALLOWED = {
    "ready": {"in_progress", "superseded", "blocked"},
    "in_progress": {"in_review", "blocked", "superseded", "ready"},
    "in_review": {"changes_requested", "done", "blocked"},
    "changes_requested": {"in_progress", "blocked", "superseded"},
    "blocked": {"ready", "in_progress", "superseded"},
    "done": set(),
    "superseded": set(),
}
MAX_REVIEW_ROUNDS = 3


def tmp_clean_for_done(task: str, root: Path | None = None, skip: bool = False) -> bool:
    """Перед done — удалить всё помеченное задачей (scripts/tmp_mark.py clean --until task
    --system-temp --pipeline-tmp) в корне репозитория и worktree .claude/worktrees/<task>. False — TMP-CLEAN: FAIL."""
    if skip:
        print(f"{task}: ВНИМАНИЕ — --skip-tmp-clean: временные файлы задачи не удалены; "
              f"дочистите: python3 scripts/tmp_mark.py clean --task {task} --system-temp --pipeline-tmp")
        return True
    import tmp_mark  # noqa: E402  # импорт после sys.path.insert: соседний скрипт
    base = root or pl.ROOT
    roots = tmp_mark.default_roots(task, start=base)
    main = tmp_mark.main_root(base)
    return tmp_mark.clean(task, until="task", roots=roots, system_temp=True, pipeline_tmp=True, journal_root=main) == 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("task", nargs="?")
    ap.add_argument("--status", choices=pl.STATUSES)
    ap.add_argument("--progress", type=int)
    ap.add_argument("--review-rounds", help="число или +1")
    ap.add_argument("--owner")
    ap.add_argument("--branch")
    ap.add_argument("--pr", type=int)
    ap.add_argument("--note")
    ap.add_argument("--event", help="только событие телеметрии")
    ap.add_argument("--stage", type=int)
    ap.add_argument("--agent")
    ap.add_argument("--show", action="store_true")
    ap.add_argument("--force", action="store_true", help="обойти проверку переходов (только teamlead/orchestrator)")
    ap.add_argument("--skip-tmp-clean", action="store_true",
                    help="аварийно: done без удаления временных файлов задачи, с предупреждением")
    a = ap.parse_args()

    if a.event and not a.task:
        pl.log_event(a.event, stage=a.stage, agent=a.agent, note=a.note)
        return 0
    if not a.task:
        ap.error("нужен ID задачи или --event")

    path = pl.TASKS / f"{a.task}.md"
    if not path.exists():
        pl.die(f"{path}: задача не найдена")
    t = pl.read_task(path)
    if a.show:
        print({k: v for k, v in t.items() if not k.startswith("_")})
        return 0

    old = t["status"]
    changed = {}
    if a.status and a.status != old:
        if not a.force and a.status not in ALLOWED.get(old, set()):
            pl.die(f"{a.task}: переход {old} → {a.status} запрещён (разрешены: {sorted(ALLOWED.get(old, set()))})")
        if a.status == "done" and not a.force:
            if t.get("review_rounds", 0) == 0:
                pl.die(f"{a.task}: done без единого раунда ревью невозможен; вердикт reviewer/qa обязателен")
        if a.status == "done" and not tmp_clean_for_done(a.task, skip=a.skip_tmp_clean):
            pl.die(f"{a.task}: временные файлы задачи не удалены (TMP-CLEAN: FAIL) — done невозможен; "
                   f"освободите файлы или --skip-tmp-clean (аварийно)")
        t["status"] = a.status
        changed["status"] = a.status
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        if a.status == "in_progress" and not t.get("started"):
            t["started"] = now
        if a.status in ("done", "superseded"):
            t["finished"] = now
            t["progress"] = 100 if a.status == "done" else t.get("progress", 0)
    if a.progress is not None:
        if not 0 <= a.progress <= 100:
            pl.die("progress должен быть 0..100")
        t["progress"] = a.progress
        changed["progress"] = a.progress
    if a.review_rounds:
        rr = t.get("review_rounds", 0) or 0
        rr = rr + int(a.review_rounds[1:]) if a.review_rounds.startswith("+") else int(a.review_rounds)
        t["review_rounds"] = rr
        changed["review_rounds"] = rr
        if rr >= MAX_REVIEW_ROUNDS and t["status"] == "changes_requested":
            t["status"] = "blocked"
            changed["status"] = "blocked"
            print(f"{a.task}: достигнут лимит {MAX_REVIEW_ROUNDS} раундов ревью → blocked, требуется teamlead/эскалация")
    for k in ("owner", "branch", "pr"):
        v = getattr(a, k)
        if v is not None:
            t[k] = v
            changed[k] = v

    if not changed:
        print(f"{a.task}: без изменений (status={old}, progress={t.get('progress')})")
        return 0

    pl.write_task(t)
    if a.note:
        fm, raw, body = pl.split_frontmatter(path.read_text(encoding="utf-8"))
        marker = "## Status"
        line = f"- {time.strftime('%Y-%m-%d %H:%M')} [{t['status']} {t.get('progress')}%] {a.note}"
        if marker in body:
            body = body.replace(marker, f"{marker}\n{line}", 1)
        else:
            body = body.rstrip() + f"\n\n{marker}\n{line}\n"
        path.write_text("---\n" + raw + "\n---\n" + body, encoding="utf-8")
    pl.log_event("task_update", task=a.task, agent=a.agent, **changed, note=a.note)
    print(f"{a.task}: " + ", ".join(f"{k}={v}" for k, v in changed.items()))
    if changed.get("status") == "done":  # итог для человека: статистика и ✅/❌ (scripts/task_summary.py)
        try:
            import task_summary  # noqa: E402
            print()
            print(task_summary.summary(a.task))
        except Exception as e:
            print(f"сводка не построена: {e} — python3 scripts/task_summary.py {a.task}")
        try:
            import full_test_due  # noqa: E402  блок 10–12 задач → полный аудит (full-test-audit)
            print(full_test_due.line())
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
