#!/usr/bin/env bash
# SubagentStop / Stop: пишем телеметрию и печатаем строку прогресса.
INPUT="$(cat)"
ROOT="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"
[ -f "$ROOT/scripts/task_status.py" ] && [ -f "$ROOT/scripts/pipeline_lib.py" ] || exit 0
AGENT="$(printf '%s' "$INPUT" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("agent_type") or d.get("agent_name") or d.get("subagent_type") or "")' 2>/dev/null)"
DUR="$(printf '%s' "$INPUT" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("duration_ms", 0))' 2>/dev/null)"
python3 "$ROOT/scripts/task_status.py" --event subagent_stop --agent "${AGENT:-unknown}" --note "duration_ms=${DUR:-0}" >/dev/null 2>&1 || true
python3 - "$ROOT" "$AGENT" "$DUR" <<'PY' 2>/dev/null || true
import sys
root, agent, dur = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, root + "/scripts")
import pipeline_lib as pl
try:
    pl.log_event("agent_done", agent=agent or None, duration_s=int(dur or 0) / 1000)
except Exception:
    pass
PY
echo "── прогресс ──"
python3 "$ROOT/scripts/progress.py" 2>/dev/null || true
exit 0
