#!/usr/bin/env python3
"""Итог задачи для человека: статистика и отметки ✅/❌ по четырём критериям.

  python3 scripts/task_summary.py T-037          # сводка (task_status.py печатает её сам при переводе в done)
  python3 scripts/task_summary.py --record ...   # вызывает check.sh: итог прогона → telemetry (событие check_run)

Критерии и доказательства (генератор себя не оценивает — отметка берётся из результата чужой проверки):
  код написан    — коммиты задачи (ветка task.branch относительно основной или коммиты с ID задачи);
  тесты пройдены — последний полный check.sh на ветке задачи зелёный (событие check_run); для задач до этого
                   механизма — запись «check.sh … exit 0 / зелёный» в разделе Status;
  код-ревью      — статус done (переход in_review → done только после approve reviewer/qa), число раундов;
  оформление     — шаги format и lint (форматтер и линтер профиля стека) прошли в последнем check.sh.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pipeline_lib as pl  # noqa: E402

OK, NO, WAIT = "✅", "❌", "⏳"
SRC_EXTS = {".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".kt", ".kts", ".cs", ".rb",
            ".php", ".swift", ".scala", ".ex", ".exs", ".c", ".cc", ".cpp", ".dart"}
TASK_RE = re.compile(r"\bT-\d{3}\b")


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(pl.ROOT), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace").stdout.strip()


def base_branch() -> str:
    for b in ("main", "master"):
        if git("rev-parse", "--verify", "--quiet", b):
            return b
    return "HEAD"


MODE_NAMES = {"scope": "по задаче", "full": "полный (аудит)", "fast": "быстрый"}
TYPE_NAMES = {"unit": "модульные", "integration": "интеграционные", "doc": "doc-тесты", "all": "все"}

# итоговые строки тест-раннеров — примеры для разных стеков: pytest, jest/vitest, cargo test (Rust)
PYTEST_RE = re.compile(r"=+ (.*\b(?:passed|failed|skipped|errors?)\b.*) in [\d.]+s")
JEST_RE = re.compile(r"^Tests:\s+(.*\d+ total)")
LIBTEST_RE = re.compile(r"test result: \w+\. (\d+) passed; (\d+) failed; (\d+) ignored")


def _count(text: str, word: str) -> int:
    m = re.search(rf"(\d+) {word}\b", text)
    return int(m[1]) if m else 0


def parse_testlog(path: Path) -> dict[str, list[int]]:
    """Лог тестов → {тип: [прошло, упало, пропущено]}. Понимает итоговые строки pytest, jest/vitest и cargo test
    (у последнего — раскладка по разделам Running/Doc-tests); для другого раннера check.sh профиля стека дописывает
    в лог строку `test result: ok. N passed; M failed; K ignored`."""
    res: dict[str, list[int]] = {}
    kind = "unit"
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if s.startswith("Running unittests"):
            kind = "unit"
        elif s.startswith("Running "):
            kind = "integration"
        elif s.startswith("Doc-tests"):
            kind = "doc"
        r = LIBTEST_RE.search(s)
        if r:
            v = res.setdefault(kind, [0, 0, 0])
            v[0] += int(r[1]); v[1] += int(r[2]); v[2] += int(r[3])
            continue
        r = PYTEST_RE.search(s) or JEST_RE.search(s)
        if r:
            v = res.setdefault("all", [0, 0, 0])
            v[0] += _count(r[1], "passed")
            v[1] += _count(r[1], "failed") + _count(r[1], "errors?")
            v[2] += _count(r[1], "skipped")
    return res


def task_tests(tid: str) -> dict:
    """Тесты задачи по исходникам: тесты с префиксом tNNN_ (tdd-cycle: имя = ID задачи + сценарий).
    Объявление — `fn|def|func|function tNNN_…` или `test|it("tNNN_…"`; пометка desktop (нужен рабочий стол) или
    «ручн»/manual — в той же строке или до 6 строк выше."""
    prefix = "t" + tid.split("-")[1]
    fn_re = re.compile(rf"(?:\b(?:fn|def|func|function)\s+|\b(?:test|it)\(\s*[\"'`])({prefix}_\w+)", re.I)
    res = {"unit": 0, "integration": 0, "desktop": 0, "manual": 0, "scenarios": set(), "names": 0}
    for top, kind in (("src", "unit"), ("tests", "integration")):
        for f in (pl.ROOT / top).rglob("*") if (pl.ROOT / top).exists() else []:
            if not f.is_file() or f.suffix.lower() not in SRC_EXTS:
                continue
            lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
            for i, line in enumerate(lines):
                m = fn_re.search(line)
                if not m:
                    continue
                attrs = "\n".join(lines[max(0, i - 6):i + 1])
                res[kind] += 1
                res["names"] += 1
                if re.search(r"desktop", attrs, re.I):
                    res["desktop"] += 1
                elif re.search(r"ручн|manual", attrs, re.I):
                    res["manual"] += 1
                s = re.search(r"_s(\d+)", m[1], re.I)
                if s:
                    res["scenarios"].add(int(s[1]))
    return res


# ---------------------------------------------------------------- запись прогона check.sh
def record(a) -> int:
    branch = git("rev-parse", "--abbrev-ref", "HEAD") or "?"
    m = TASK_RE.search(branch)
    by_type = parse_testlog(Path(a.testlog)) if a.testlog and Path(a.testlog).exists() else {}
    passed = sum(v[0] for v in by_type.values())
    failed = sum(v[1] for v in by_type.values())
    ignored = sum(v[2] for v in by_type.values())
    try:
        pl.log_event("check_run", task=m[0] if m else None, branch=branch, result=a.result,
                     failed_step=a.failed_step or None, passed_steps=a.passed.split(), fast=a.fast, mode=a.mode,
                     tests_passed=passed, tests_failed=failed, tests_ignored=ignored,
                     tests_by_type=by_type or None, run=a.run or None)
    except Exception as e:  # телеметрия не должна ронять проверку
        print(f"task_summary: событие check_run не записано: {e}", file=sys.stderr)
    return 0


# ---------------------------------------------------------------- сводка
def events() -> list[dict]:
    if not pl.TELEMETRY.exists():
        return []
    out = []
    for line in pl.TELEMETRY.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def parse_ts(s) -> datetime | None:
    try:
        return datetime.strptime(str(s), "%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError):
        return None


def hm(sec: float) -> str:
    h, m = divmod(int(sec // 60), 60)
    return f"{h} ч {m} мин" if h else f"{m} мин"


def code_stats(tid: str, branch: str | None) -> tuple[int, str]:
    base = base_branch()
    if branch and git("rev-parse", "--verify", "--quiet", branch):
        n = int(git("rev-list", "--count", f"{base}..{branch}") or 0)
        stat = git("diff", "--shortstat", f"{base}...{branch}")
        if n:
            return n, stat
    merge = git("log", base, "--merges", f"--grep={tid}", "-1", "--format=%h")
    if merge:  # ветка слита merge-коммитом: изменения задачи = merge относительно первого родителя
        n = int(git("rev-list", "--count", f"{merge}^1..{merge}^2") or 0)
        return n, git("diff", "--shortstat", f"{merge}^1", merge)
    log =git("log", base, f"--grep={tid}", "--no-merges", "--shortstat", "--format=tformat:commit %h")
    commits = sum(1 for line in log.splitlines() if line.startswith("commit "))
    files = ins = dels = 0
    for line in log.splitlines():
        r = re.search(r"(\d+) files? changed(?:, (\d+) insertions?\(\+\))?(?:, (\d+) deletions?\(-\))?", line)
        if r:
            files += int(r[1]); ins += int(r[2] or 0); dels += int(r[3] or 0)
    return commits, (f"{files} files changed, {ins} insertions(+), {dels} deletions(-)" if commits else "")


def short_stat(stat: str) -> str:
    r = re.search(r"(\d+) files? changed(?:, (\d+) insertions?\(\+\))?(?:, (\d+) deletions?\(-\))?", stat or "")
    return f"{r[1]} файлов, +{r[2] or 0}/−{r[3] or 0} строк" if r else "нет данных"


IDLE_GAP_S = 45 * 60  # разрыв между событиями задачи длиннее — простой (ночь, ожидание человека), не работа
PHASE_OF = {"in_progress": "код", "in_review": "ревью", "changes_requested": "доработка", "blocked": "блок"}


def time_stats(tid: str) -> dict | None:
    """Активное время задачи по журналу: сумма промежутков между её событиями (статусы, прогоны check.sh),
    промежутки длиннее IDLE_GAP_S отбрасываются; раскладка по этапу, в котором был промежуток."""
    evs = sorted((e for e in events() if e.get("task") == tid and e.get("event") in ("task_update", "check_run")),
                 key=lambda e: e.get("ts", ""))
    if len(evs) < 2:
        return None
    phases: dict[str, float] = {}
    status, active, idle = "in_progress", 0.0, 0.0
    start = done = None
    prev = None
    for e in evs:
        ts = parse_ts(e.get("ts"))
        if ts is None:
            continue
        if prev is not None:
            gap = (ts - prev).total_seconds()
            if gap <= IDLE_GAP_S:
                ph = PHASE_OF.get(status, "код")
                phases[ph] = phases.get(ph, 0.0) + gap
                active += gap
            else:
                idle += gap
        st = e.get("status")
        if st:
            if st == "in_progress" and start is None:
                start = ts
            if st == "done":
                done = ts
            if st == "changes_requested" or (status == "changes_requested" and st == "in_progress"):
                status = "changes_requested"
            else:
                status = st
        prev = ts
    if start is None:
        start = parse_ts(evs[0].get("ts"))
    wall = ((done or prev) - start).total_seconds() if start else 0.0
    return {"active": active, "idle": idle, "wall": wall, "phases": phases}


def time_line(tid: str, est) -> str:
    ts = time_stats(tid)
    if not ts or ts["active"] <= 0:
        return ""
    parts = ", ".join(f"{k} {hm(v)}" for k, v in sorted(ts["phases"].items(), key=lambda x: -x[1]) if v >= 60)
    line = f"Время: активное {hm(ts['active'])}" + (f" ({parts})" if parts else "")
    line += f" · от старта до закрытия {hm(ts['wall'])}"
    if ts["idle"] >= 60:
        line += f", из них простой {hm(ts['idle'])}"
    if est:
        try:
            dev = ts["active"] / 3600 / float(est) - 1
            line += f" · оценка {est} ч ({dev:+.0%})"
        except (TypeError, ValueError):
            pass
    return line


def summary(tid: str) -> str:
    path = pl.TASKS / f"{tid}.md"
    if not path.exists():
        return f"{tid}: задача не найдена"
    t = pl.read_task(path)
    body = path.read_text(encoding="utf-8")
    title = next((l[2:].strip() for l in body.splitlines() if l.startswith("# ")), tid)
    status_sec = body.split("## Status", 1)[1] if "## Status" in body else ""
    status = t.get("status")
    rr = int(t.get("review_rounds") or 0)

    runs = [e for e in events() if e.get("event") == "check_run" and e.get("task") == tid]
    # прогоны, дошедшие до тестов: интеграционный шаг пройден или упали сами тесты (а не lint от нехватки памяти)
    full = [e for e in runs if not e.get("fast") and ({"unit", "integration"} & set(e.get("passed_steps") or [])
                                                     or e.get("failed_step") in ("unit", "integration"))]
    later = [e for e in runs if full and e.get("ts", "") > full[-1].get("ts", "")]

    # статистика
    st, fin = parse_ts(t.get("started")), parse_ts(t.get("finished"))
    dur = hm((fin - st).total_seconds()) if st and fin else "—"
    est = t.get("estimate_h")
    commits, stat = code_stats(tid, t.get("branch"))
    tests_txt = "—"
    if full:
        e = full[-1]
        tests_txt = f"{e.get('tests_passed', 0)} прошло, {e.get('tests_failed', 0)} упало, {e.get('tests_ignored', 0)} пропущено"
    else:
        r = re.search(r"(\d+)\s+тест\w*,\s*(\d+)\s+упало|\((\d+)/(\d+)\)", status_sec)
        if r:
            p, f = (r[1], r[2]) if r[1] else (r[3], r[4])
            tests_txt = f"{p} прошло, {f} упало (по записи в Status)"

    # критерии
    rows = []
    if commits and status not in ("ready",):
        rows.append((OK, "Код написан", f"{commits} коммит(ов), {short_stat(stat)}"))
    else:
        rows.append((NO, "Код написан", "коммитов задачи нет"))

    status_green = re.search(r"check\.sh[^\n;]*(полный[^\n;]*)?(exit 0|зел[её]н)", status_sec)
    # провал модульных тестов, после которого они снова прошли на той же ветке, — нестабильность, а не красный итог
    unit_runs = [e for e in later if e.get("failed_step") == "unit" or "unit" in (e.get("passed_steps") or [])]
    later_unit_fail = [unit_runs[-1]] if unit_runs and unit_runs[-1].get("failed_step") == "unit" else []
    flaky = sum(e.get("failed_step") == "unit" for e in unit_runs) if not later_unit_fail else 0
    tail = ""
    if later:
        ok_later = sum(e.get("result") == "OK" for e in later)
        tail = f"; позже — {len(later)} прогонов без интеграционных (зелёных {ok_later})"
    if flaky:
        tail += f"; ⚠ нестабильность: {flaky} провал(а) модульных тестов, затем зелёные — разобрать в аудите"
    if full and not full[-1].get("failed_step") and not full[-1].get("tests_failed") and not later_unit_fail:
        rows.append((OK, "Тесты пройдены", f"check.sh {MODE_NAMES.get(full[-1].get('mode'), 'полный')} — тесты зелёные "
                                            f"({full[-1].get('ts')}): {tests_txt}{tail}"))
    elif full:
        e = later_unit_fail[-1] if later_unit_fail else full[-1]
        rows.append((NO, "Тесты пройдены", f"check.sh упал на тестах ({e.get('ts')}, шаг {e.get('failed_step')}, "
                                            f"упало {e.get('tests_failed', 0)})"))
    elif status_green:
        rows.append((OK, "Тесты пройдены", "check.sh зелёный — по записи в Status (до учёта прогонов в телеметрии)"))
    else:
        rows.append((NO, "Тесты пройдены", "нет полного зелёного прогона check.sh"))

    if status == "done":
        rows.append((OK, "Код-ревью", f"принято (approve), раундов ревью: {rr}"))
    elif status == "in_review":
        rows.append((WAIT, "Код-ревью", f"на ревью, раунд {rr + 1}"))
    elif status == "changes_requested":
        rows.append((NO, "Код-ревью", f"запрошены изменения, раундов: {rr}"))
    else:
        rows.append((NO, "Код-ревью", f"не пройдено (статус {status})"))

    last = runs[-1] if runs else None
    if last and {"format", "lint"} <= set(last.get("passed_steps") or []):
        rows.append((OK, "Оформление по канонам языка", "форматтер и линтер профиля стека без замечаний"))
    elif last and last.get("failed_step") in ("format", "lint"):
        rows.append((NO, "Оформление по канонам языка", f"check.sh упал на шаге {last.get('failed_step')}"))
    elif status_green:
        rows.append((OK, "Оформление по канонам языка", "format и lint — в составе зелёного check.sh (по Status)"))
    else:
        rows.append((NO, "Оформление по канонам языка", "нет прогона format/lint"))

    done = sum(r[0] == OK for r in rows)
    tl = time_line(tid, est)
    out = [f"── {title} ──",
           f"Статус: {status}" + ("" if tl else f" · время: {dur}" + (f" (оценка {est} ч)" if est else "")) +
           f" · раундов ревью: {rr} · код: {short_stat(stat)} · тесты: {tests_txt}"]
    if tl:
        out.append(tl)
    # тесты: количество и типы
    tt = task_tests(tid)
    if tt["names"]:
        sc = ", ".join(f"S{n}" for n in sorted(tt["scenarios"])) or "—"
        out.append(f"Тесты задачи: {tt['names']} (модульные {tt['unit']}, интеграционные {tt['integration']}"
                   f"; из них desktop — нужен рабочий стол: {tt['desktop']}, ручные: {tt['manual']}) · сценарии: {sc}")
    else:
        out.append("Тесты задачи: не найдено функций с префиксом "
                   f"t{tid.split('-')[1]}_ в src/ и tests/")
    bt = (full[-1] if full else (runs[-1] if runs else {})).get("tests_by_type") or {}
    if bt:
        parts = [f"{TYPE_NAMES.get(k, k)} {v[0]}" + (f" (упало {v[1]})" if v[1] else "") for k, v in bt.items()]
        mode = MODE_NAMES.get((full[-1] if full else runs[-1]).get("mode"), "полный" if full else "быстрый")
        out.append(f"Тесты в последнем check.sh ({mode}): " + ", ".join(parts))
    out += [f"{mark} {name} — {why}" for mark, name, why in rows]
    out.append(f"Итог: {done}/4 {OK if done == 4 else NO}")
    return "\n".join(out)


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("task", nargs="?")
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--result", choices=["OK", "FAIL"])
    ap.add_argument("--failed-step", default="")
    ap.add_argument("--passed", default="")
    ap.add_argument("--fast", action="store_true")
    ap.add_argument("--mode", choices=["fast", "scope", "full"])
    ap.add_argument("--testlog")
    ap.add_argument("--run")
    a = ap.parse_args()
    if a.record:
        return record(a)
    if not a.task:
        ap.error("нужен ID задачи")
    print(summary(a.task))
    return 0


if __name__ == "__main__":
    sys.exit(main())
