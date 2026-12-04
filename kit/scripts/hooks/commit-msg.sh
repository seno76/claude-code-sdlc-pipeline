#!/usr/bin/env bash
# commit-msg hook: Conventional Commits + футер Refs: T-NNN (кроме merge/fixup/revert-служебных).
set -euo pipefail
msg_file="$1"
subject=$(head -n1 "$msg_file")
case "$subject" in
  Merge\ *|fixup!\ *|squash!\ *) exit 0 ;;
esac
if ! grep -qE '^(feat|fix|perf|refactor|revert|docs|test|chore|ci|build|style|security)(\([a-z0-9._/-]+\))?!?: .{1,72}$' <<<"$subject"; then
  echo "commit-msg: заголовок не по Conventional Commits: '$subject'" >&2
  echo "  пример: feat(auth): вход по email и паролю" >&2
  exit 1
fi
if ! grep -qE '^Refs: T-[0-9]{3}( (FR|NFR)-[0-9]{3})*\s*$' "$msg_file"; then
  echo "commit-msg: нет футера 'Refs: T-NNN [FR-NNN NFR-NNN]'" >&2
  exit 1
fi
