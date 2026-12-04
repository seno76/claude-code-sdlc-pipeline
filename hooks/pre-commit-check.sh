#!/usr/bin/env bash
# PreToolUse (Bash): если команда — git commit, сначала гоняем check.sh --fast профиля стека.
# Claude Code передаёт JSON вызова в stdin. Exit 2 = заблокировать инструмент.
INPUT="$(cat)"
CMD="$(printf '%s' "$INPUT" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("tool_input",{}).get("command",""))' 2>/dev/null)"
case "$CMD" in
  *"git commit"*|*"git -C "*" commit"*) ;;
  *) exit 0 ;;
esac
ROOT="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"
# Проверяется та копия, где делается коммит (worktree задачи): каталог из `git -C <dir>`, `cd <dir> &&` или cwd вызова.
DIR="$(printf '%s' "$INPUT" | python3 -c '
import json, re, shlex, sys
d = json.load(sys.stdin); cmd = d.get("tool_input", {}).get("command", ""); cwd = d.get("cwd") or ""
m = re.search(r"git\s+-C\s+(\"[^\"]+\"|\S+)\s+commit", cmd) or re.search(r"(?:^|&&|;)\s*cd\s+(\"[^\"]+\"|\S+)\s*(?:&&|;)", cmd)
print(shlex.split(m.group(1))[0] if m else cwd)' 2>/dev/null)"
COMMIT_ROOT="$(git -C "${DIR:-$ROOT}" rev-parse --show-toplevel 2>/dev/null)"
[ -n "$COMMIT_ROOT" ] || COMMIT_ROOT="$ROOT"
CHECK="$COMMIT_ROOT/.claude/skills/stack-profile/scripts/check.sh"
STAMP_PY="$COMMIT_ROOT/scripts/check_stamp.py"
[ -f "$CHECK" ] || exit 0
stamp() { (cd "$COMMIT_ROOT" && python3 scripts/check_stamp.py "$@"); }
if [ -f "$STAMP_PY" ]; then
  # Коммит без кода (документы, статусы задач) — не проверяем; что считается кодом — BUILD_PATHS в check_stamp.py.
  [ "$(stamp touches 2>/dev/null)" = "no" ] && exit 0
  # Чистое по коду слияние уже проверенных веток — не проверяем повторно.
  MERGE_HEAD_FILE="$(git -C "$COMMIT_ROOT" rev-parse --path-format=absolute --git-path MERGE_HEAD 2>/dev/null)"
  if [ -n "$MERGE_HEAD_FILE" ] && [ -f "$MERGE_HEAD_FILE" ] && stamp merge-clean >/dev/null 2>&1; then
    exit 0
  fi
  # Дерево коммита совпадает с последним зелёным check.sh --fast/--full — повтор не нужен.
  stamp match --target "${CHECK_TARGET:-default}" >/dev/null 2>&1 && exit 0
fi
if ! out="$(cd "$COMMIT_ROOT" && bash "$CHECK" --fast 2>&1)"; then
  echo "check.sh профиля стека красный — коммит заблокирован:" >&2
  printf '%s\n' "$out" | tail -40 >&2
  exit 2
fi
exit 0
