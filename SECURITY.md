# Security policy

The plugin runs shell commands and Python scripts inside your project through Claude Code hooks and skills. Read `hooks/` and `kit/scripts/` before installing.

- Scripts use only the Python standard library and make no network calls.
- Hooks: `pre-commit-check.sh` runs the project's own `check.sh` before `git commit`; `protect-frozen.sh` blocks edits of a frozen plan; `subagent-stop.sh` appends local telemetry to `telemetry/events.jsonl`.
- Irreversible actions (production deploy, production DB migration, data deletion, publication, payment) require human confirmation in the current session by rule 3 of `kit/CLAUDE.md`.

Report a vulnerability through GitHub private vulnerability reporting (Security → Report a vulnerability). Do not open a public issue for it.
