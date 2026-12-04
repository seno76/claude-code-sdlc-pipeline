#!/usr/bin/env bash
# Copies the project part of the pipeline (scripts, templates, starter docs, stack-profile placeholder,
# CLAUDE.md, MCP config) into a target project. Existing files are kept unless --force is given.
# Usage: bash install.sh [TARGET_DIR] [--force]
set -euo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/kit" && pwd)"
TARGET="."; FORCE=0
for a in "$@"; do case "$a" in --force) FORCE=1 ;; *) TARGET="$a" ;; esac; done
mkdir -p "$TARGET"; TARGET="$(cd "$TARGET" && pwd)"
copied=0; kept=0
put() {  # put <src-relative> <dst-relative>
  local s="$SRC/$1" d="$TARGET/$2"
  if [ -e "$d" ] && [ "$FORCE" -eq 0 ]; then kept=$((kept+1)); return; fi
  mkdir -p "$(dirname "$d")"; cp "$s" "$d"; copied=$((copied+1))
}
while IFS= read -r f; do
  rel="${f#"$SRC"/}"
  case "$rel" in
    stack-profile-example/*) put "$rel" ".claude/skills/stack-profile/${rel#stack-profile-example/}" ;;
    *) put "$rel" "$rel" ;;
  esac
done < <(find "$SRC" -type f ! -path '*/__pycache__/*' ! -path '*/scripts/tests/*' ! -name '*.pyc')
mkdir -p "$TARGET"/docs/{decisions,changes,02-epics,02-stories,ux} "$TARGET"/tasks
chmod +x "$TARGET"/scripts/*.py "$TARGET"/scripts/*.sh "$TARGET"/.claude/skills/stack-profile/scripts/*.sh 2>/dev/null || true
echo "sdlc-pipeline kit -> $TARGET: copied $copied, kept $kept existing (use --force to overwrite)"
echo "Next: in Claude Code run /sdlc-pipeline:pipeline <your product idea>"
