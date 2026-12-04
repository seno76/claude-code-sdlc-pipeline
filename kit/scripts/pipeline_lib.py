#!/usr/bin/env python3
"""Общие функции конвейера: чтение состояния, задач, запись телеметрии.
Только стандартная библиотека. YAML-подмножество: плоские ключи, списки в [a, b] или построчно '- x'."""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

# Консоль Windows (cp1251/cp866) не должна ронять вывод скриптов на символах вроде ⚠ или ▓.
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

ROOT = Path(os.environ.get("PIPELINE_ROOT", Path(__file__).resolve().parent.parent))
STATE = ROOT / "docs" / "pipeline-state.yaml"
TASKS = ROOT / "tasks"



def _main_root(root: Path) -> Path:
    """Основной репозиторий для worktree агента: телеметрия одна на конвейер (gitignored, в worktree терялась)."""
    try:
        import subprocess
        out = subprocess.run(["git", "-C", str(root), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                             capture_output=True, text=True, timeout=10).stdout.strip()
        return Path(out).parent if out else root
    except Exception:
        return root


TELEMETRY = _main_root(ROOT) / "telemetry" / "events.jsonl"

STAGE_NAMES = {
    0: "Intake", 1: "Требования", 2: "Архитектура", 3: "План",
    4: "Реализация", 5: "Ревью и QA", 6: "Приёмка", 7: "Деплой",
}
STATUSES = ["ready", "in_progress", "in_review", "changes_requested", "done", "blocked", "superseded"]


def parse_simple_yaml(text: str) -> dict:
    """Плоский YAML: key: value | key: [a, b] | key:\n  - a. Вложенность не поддерживается намеренно."""
    data: dict = {}
    key = None
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line or line.lstrip().startswith("#"):
            continue
        if re.match(r"^\s+-\s+", line) and key:
            data.setdefault(key, [])
            if not isinstance(data[key], list):
                data[key] = []
            data[key].append(line.split("-", 1)[1].strip().strip("'\""))
            continue
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if not m:
            continue
        key, val = m.group(1), m.group(2).strip()
        if val == "":
            data[key] = None
        elif val.startswith("[") and val.endswith("]"):
            inner = val[1:-1].strip()
            data[key] = [v.strip().strip("'\"") for v in inner.split(",")] if inner else []
        elif val in ("null", "~"):
            data[key] = None
        elif re.fullmatch(r"-?\d+", val):
            data[key] = int(val)
        elif val.lower() in ("true", "false"):
            data[key] = val.lower() == "true"
        else:
            data[key] = val.strip("'\"")
    return data


def dump_simple_yaml(data: dict) -> str:
    out = []
    for k, v in data.items():
        if v is None:
            out.append(f"{k}: null")
        elif isinstance(v, bool):
            out.append(f"{k}: {'true' if v else 'false'}")
        elif isinstance(v, list):
            out.append(f"{k}: [{', '.join(str(x) for x in v)}]")
        else:
            out.append(f"{k}: {v}")
    return "\n".join(out) + "\n"


def read_state() -> dict:
    if not STATE.exists():
        return {"stage": 0, "iteration": 1, "waiting_for": None, "current_tasks": [], "complexity": None}
    return parse_simple_yaml(STATE.read_text(encoding="utf-8"))


def write_state(state: dict) -> None:
    state["updated"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(dump_simple_yaml(state), encoding="utf-8")


def split_frontmatter(text: str) -> tuple[dict, str, str]:
    """Возвращает (frontmatter dict, raw frontmatter, body)."""
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.S)
    if not m:
        return {}, "", text
    return parse_simple_yaml(m.group(1)), m.group(1), m.group(2)


def read_task(path: Path) -> dict:
    fm, _, body = split_frontmatter(path.read_text(encoding="utf-8"))
    fm["_path"] = path
    fm["_body"] = body
    fm.setdefault("id", path.stem)
    fm.setdefault("status", "ready")
    fm.setdefault("progress", 0)
    fm.setdefault("review_rounds", 0)
    fm.setdefault("depends_on", [])
    if fm["depends_on"] is None:
        fm["depends_on"] = []
    fm["_files"] = task_files(body)
    return fm


def task_files(body: str) -> list[str]:
    m = re.search(r"^##\s+Файлы\s*\n(.*?)(?=^##\s|\Z)", body, re.S | re.M)
    if not m:
        return []
    files = []
    for line in m.group(1).splitlines():
        line = line.strip()
        if line.startswith(("-", "*")):
            item = line.lstrip("-* ").strip().strip("`")
            if item:
                files.append(item.split()[0])
    return files


def all_tasks() -> list[dict]:
    if not TASKS.exists():
        return []
    return [read_task(p) for p in sorted(TASKS.glob("T-*.md"))]


def write_task(task: dict) -> None:
    path: Path = task["_path"]
    text = path.read_text(encoding="utf-8")
    fm, raw, body = split_frontmatter(text)
    for k, v in task.items():
        if k.startswith("_"):
            continue
        fm[k] = v
    path.write_text("---\n" + dump_simple_yaml(fm) + "---\n" + body, encoding="utf-8")


def log_event(event: str, **fields) -> None:
    TELEMETRY.parent.mkdir(parents=True, exist_ok=True)
    state = read_state()
    rec = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "iteration": state.get("iteration"),
        "stage": state.get("stage"),
        "event": event,
    }
    rec.update({k: v for k, v in fields.items() if v is not None})
    with TELEMETRY.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def die(msg: str, code: int = 1) -> None:
    print(msg, file=sys.stderr)
    sys.exit(code)
