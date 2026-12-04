#!/usr/bin/env python3
"""Ворота этапа: проверяет артефакты этапа скриптами скиллов и структурой.

  validate_artifact.py <0..7>        → exit 0 = ворота пройдены (остаётся вердикт рецензента / человека)
  validate_artifact.py <stage> --quiet

Форма проверяется здесь, смысл — агентом-рецензентом и teamlead. Пустой раздел (заголовок без текста) считается ошибкой.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pipeline_lib as pl  # noqa: E402

R = pl.ROOT


class _Skills:
    """Путь к файлу скилла: сначала проект (.claude/skills — там профиль стека), затем скиллы плагина
    (PIPELINE_SKILLS_DIR, CLAUDE_PLUGIN_ROOT/skills, kit/../skills в репозитории плагина)."""

    def __init__(self) -> None:
        import os
        cands = [R / ".claude" / "skills", os.environ.get("PIPELINE_SKILLS_DIR"),
                 os.environ.get("CLAUDE_PLUGIN_ROOT") and Path(os.environ["CLAUDE_PLUGIN_ROOT"]) / "skills",
                 Path(__file__).resolve().parents[2] / "skills"]
        # Плагин, установленный через /plugin: Bash-команды агентов не видят CLAUDE_PLUGIN_ROOT,
        # поэтому ищем самую свежую копию sdlc-pipeline в кэше плагинов Claude Code.
        home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "plugins"
        if home.is_dir():
            pats = ("cache/*/sdlc-pipeline/*/skills/artifact-contract/SKILL.md",
                    "marketplaces/*/skills/artifact-contract/SKILL.md")
            found = [p.parents[1] for pat in pats for p in home.glob(pat) if "sdlc-pipeline" in str(p)]
            if found:
                cands.append(max(found, key=lambda p: p.stat().st_mtime))
        self.bases = [Path(c) for c in cands if c]

    def __truediv__(self, rel: str) -> Path:
        for b in self.bases:
            if (b / rel).exists():
                return b / rel
        return self.bases[0] / rel


S = _Skills()
D = R / "docs"

# этап → (обязательные файлы, скрипты скиллов [cmd...], обязательные заголовки {file: [regex...]})
GATES: dict[int, dict] = {
    0: {
        "files": [D / "00-intake.md", D / "risks.md"],
        "scripts": [
            [S / "go-no-go/scripts/check_intake.py", D / "00-intake.md"],
            [S / "risk-assessment/scripts/check_risks.py", D / "risks.md"],
            [S / "doc-style/scripts/doc_style_check.py", D / "00-intake.md"],
        ],
        "headings": {D / "00-intake.md": [r"Problem|Проблема", r"Market|Рынок", r"Risk|Риск", r"Estimate|Оценка", r"Decision|Решение", r"Success|Метрика"]},
        "human": True,
    },
    1: {
        "files": [D / "02-requirements.md", D / "02-traceability.csv"],
        "scripts": [
            [S / "requirements-lint/scripts/requirements_lint.py", D / "02-requirements.md"],
            [S / "traceability-matrix/scripts/trace_check.py", D / "02-requirements.md", D / "02-traceability.csv", D / "02-stories"],
            [S / "acceptance-tolerances/scripts/check_tolerances.py", D / "02-requirements.md"],
            [S / "doc-style/scripts/doc_style_check.py", D / "02-requirements.md"],
            # эпики: проверка запускается, только если каталог docs/02-epics есть
            [S / "user-stories/scripts/check_epics.py", D / "02-epics", D / "02-stories"],
        ],
        "headings": {D / "02-requirements.md": [r"Глоссарий|Термины", r"Функциональные", r"Нефункциональные", r"Ограничения|Constraints", r"Допуски|Tolerances"]},
        "glob_min": (D / "02-stories", "US-*.md", 1),
    },
    2: {
        "files": [D / "03-complexity.md", D / "03-architecture.md", S / "stack-profile/SKILL.md", S / "stack-profile/scripts/check.sh", S / "stack-profile/references/testing.md"],
        "scripts": [
            [S / "complexity-profile/scripts/check_complexity.py", D / "03-complexity.md"],
            [S / "nfr-coverage/scripts/nfr_coverage.py", D / "02-requirements.md", D / "03-architecture.md"],
            [S / "doc-style/scripts/doc_style_check.py", D / "03-architecture.md"],
        ],
        "headings": {D / "03-architecture.md": [r"Контекст", r"Строительные блоки|Building", r"Развёртывание|Deployment", r"Решения|ADR", r"Качество|NFR", r"Угроз|STRIDE|Безопасност"]},
        "glob_min": (D / "decisions", "ADR-*.md", 1),
        "each": [(D / "decisions", "ADR-*.md", [S / "adr-writer/scripts/check_adr.py"])],
        "mermaid": [D / "03-architecture.md"],
        "human": True,
    },
    3: {
        "files": [D / "04-plan.md", R / "api"],
        "scripts": [
            [S / "dependency-graph/scripts/dep_graph.py", R / "tasks"],
            [S / "doc-style/scripts/doc_style_check.py", D / "04-plan.md"],
            # планы следующих итераций — отдельные файлы, план итерации 1 заморожен
            *[[S / "doc-style/scripts/doc_style_check.py", p] for p in sorted(D.glob("04-plan-iter*.md"))],
        ],
        "glob_min": (R / "tasks", "T-*.md", 1),
        "each": [(R / "tasks", "T-*.md", [S / "task-spec/scripts/check_task.py"])],
        "mermaid": [D / "04-plan.md", *sorted(D.glob("04-plan-iter*.md"))],
    },
    4: {"files": [], "scripts": [], "note": "ворота этапа 4 — на уровне задачи: check.sh профиля стека + diff_guard.py, проверяются reviewer/qa"},
    5: {
        "files": [D / "05-test-report.md"],
        "scripts": [],
        "headings": {D / "05-test-report.md": [r"Сводка|Summary", r"требован|Requirements", r"Дефект|Defects"]},
        "tasks_all_done": True,
    },
    6: {
        "files": [D / "06-acceptance-report.md", D / "06-pipeline-metrics.md", R / "CHANGELOG.md", D / "next-iteration.md"],
        "scripts": [
            [S / "traceability-audit/scripts/trace_audit.py", D / "02-requirements.md", D / "02-traceability.csv"],
            [S / "doc-style/scripts/doc_style_check.py", D / "06-acceptance-report.md"],
        ],
        "headings": {D / "06-acceptance-report.md": [r"Coverage", r"System", r"Fit", r"Drift", r"Decisions"]},
        "human": True,
    },
    7: {
        "files": [D / "07-ops.md", R / "infra", R / ".github/workflows"],
        "scripts": [[S / "doc-style/scripts/doc_style_check.py", D / "07-ops.md"]],
        "headings": {D / "07-ops.md": [r"Откат|Rollback", r"Наблюдаемост|Observability", r"Симптом|Alert"]},
        "human": True,
    },
}


def empty_sections(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8", errors="replace")
    parts = re.split(r"^(#{2,3}\s+.+)$", text, flags=re.M)
    out = []
    for i in range(1, len(parts) - 1, 2):
        body = parts[i + 1].strip()
        level = len(parts[i]) - len(parts[i].lstrip("#"))
        nxt = parts[i + 2] if i + 2 < len(parts) else ""
        if not body and nxt.startswith("#" * (level + 1) + " "):
            continue  # раздел с подразделами: текст лежит в них, их проверяют отдельно
        if len(re.sub(r"[\s|\-:]", "", body)) < 15:
            out.append(parts[i].strip("# ").strip())
    return out


def run(cmd: list, quiet: bool) -> bool:
    cmd = [str(c) for c in cmd]
    if not Path(cmd[0]).exists():
        # Ворота не пропускают проверку молча: нет скрипта — нет вердикта.
        print(f"  [FAIL] скрипт проверки не найден: {cmd[0]} — установлен ли плагин sdlc-pipeline? "
              "Укажите каталог скиллов в PIPELINE_SKILLS_DIR")
        return False
    p = subprocess.run([sys.executable, *cmd] if cmd[0].endswith(".py") else ["bash", *cmd], capture_output=True, text=True, cwd=R)
    ok = p.returncode == 0
    tag = "ok " if ok else "FAIL"
    print(f"  [{tag}] {Path(cmd[0]).name} {' '.join(Path(c).name for c in cmd[1:])}")
    if not ok or not quiet:
        out = (p.stdout + p.stderr).strip()
        if out:
            print("      " + out.replace("\n", "\n      ")[:4000])
    return ok


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", type=int, choices=range(0, 8))
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    g = GATES[a.stage]
    print(f"Ворота этапа {a.stage} — {pl.STAGE_NAMES[a.stage]}")
    errors = 0
    if g.get("note"):
        print("  " + g["note"])
    for f in g["files"]:
        if not f.exists():
            print(f"  [FAIL] нет файла/каталога: {f.relative_to(R)}")
            errors += 1
    if "glob_min" in g:
        d, pat, n = g["glob_min"]
        cnt = len(list(d.glob(pat))) if d.exists() else 0
        if cnt < n:
            print(f"  [FAIL] {d.relative_to(R)}/{pat}: нужно ≥ {n}, найдено {cnt}")
            errors += 1
    for f, pats in g.get("headings", {}).items():
        if f.exists():
            txt = f.read_text(encoding="utf-8", errors="replace")
            for pat in pats:
                if not re.search(r"^#{1,3}\s+.*(" + pat + ")", txt, re.M | re.I):
                    print(f"  [FAIL] {f.name}: нет раздела /{pat}/")
                    errors += 1
            es = empty_sections(f)
            if es:
                print(f"  [FAIL] {f.name}: пустые разделы: {', '.join(es[:6])}")
                errors += 1
    for f in g.get("mermaid", []):
        if f.exists() and "```mermaid" not in f.read_text(encoding="utf-8", errors="replace"):
            print(f"  [FAIL] {f.name}: нет ни одной Mermaid-диаграммы (doc-style)")
            errors += 1
    for cmd in g["scripts"]:
        if all(Path(str(c)).exists() for c in cmd[1:] if str(c).startswith(str(R))):
            if not run(cmd, a.quiet):
                errors += 1
    for d, pat, script in g.get("each", []):
        for f in sorted(d.glob(pat)) if d.exists() else []:
            if not run([*script, f], a.quiet):
                errors += 1
    if g.get("tasks_all_done"):
        st = pl.read_state()
        open_tasks = [t["id"] for t in pl.all_tasks() if t["status"] not in ("done", "superseded")]
        if open_tasks:
            print(f"  [FAIL] незакрытые задачи итерации: {', '.join(open_tasks)}")
            errors += 1
    pl.log_event("gate", stage=a.stage, gate_result="fail" if errors else "pass", note=f"{errors} ошибок")
    if errors:
        print(f"Итог: {errors} ошибок — ворота не пройдены")
        return 1
    print("Итог: форма в порядке." + (" Дальше — вердикт рецензента и подтверждение человека." if g.get("human") else " Дальше — вердикт рецензента."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
