#!/usr/bin/env bash
# PreToolUse (Edit|Write|MultiEdit): после freeze запрещено менять docs/04-plan.md; tasks/T-*.md — только Questions/Status.
INPUT="$(cat)"
ROOT="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"
PLAN="$ROOT/docs/04-plan.md"
[ -f "$PLAN" ] || exit 0
FILE="$(printf '%s' "$INPUT" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("tool_input",{}).get("file_path",""))' 2>/dev/null)"
FILE="${FILE//\//}"
case "$FILE" in
  */docs/04-plan.md|docs/04-plan.md)
    if grep -q '^status: frozen' "$PLAN" 2>/dev/null; then
      echo "docs/04-plan.md заморожен (scope-freeze). Изменения — через change-request в следующую итерацию." >&2
      exit 2
    fi ;;
  */tasks/T-*.md|tasks/T-*.md)
    if grep -q '^status: frozen' "$PLAN" 2>/dev/null; then
      # не блокируем (Questions/Status разрешены), только предупреждаем
      echo "План заморожен: статус/прогресс меняй через scripts/task_status.py, текст задачи — только разделы Questions/Status." >&2
    fi ;;
esac
exit 0
