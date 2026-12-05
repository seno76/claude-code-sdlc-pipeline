# Changelog

All notable changes to this project are documented here. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versioning: [SemVer](https://semver.org/).

## [1.3.1] - 2026-12-05

### Changed
- `process-map` is project-neutral: inputs are code, project docs if any, and real run data. New `references/layout-rules.md` fixes how every map is built — page skeleton, lane order (person → interface → internal executors → external system → data), time-ordered grid, step numbering, gateways, outcomes, data lane. `check_process_map.py` enforces the rules: start in the leftmost column, step numbers grow left to right, outcomes right of their steps, gateway branches go right or are loop-backs, 2–5 non-empty lanes, at least one core step.

## [1.3.0] - 2026-12-05

### Added
- `process-map`: interactive BPMN process map built from data — swimlanes per actor, start/end events, numbered tasks, gateways with labelled branches and dashed loop-backs, a data lane with formats and missing-access marks, core vs supporting steps; clicking a step or file opens its input/output with real examples or the file template. Template `assets/index.html` + `render.js`, data `process-data.js`, check `scripts/check_process_map.py` (reachability, dead ends, labels, examples, layout collisions).

## [1.2.0] - 2026-12-05

### Added
- `ui-implementation` step 6a: one layout check for every screen — no overlap, everything inside its container, no clipped text, aligned rows, equal gaps, and every element in its place against a human-approved layout snapshot (`docs/ux/layout/SCR-NN.json`); run across states × 100/150/200 % scale × longest strings × window sizes.
- `scripts/check_layout.mjs` (Playwright) for web screens: `--long` pseudo-localisation, `--grid` spacing scale, `--golden` / `--record` layout snapshots.
- `ux-audit` and `full-test-audit` gates: the layout check covers all screens in batch audits.

## [1.1.0] - 2026-12-05

### Added
- `design-system`: closed component catalog with `CMP-NN` article numbers — registry `docs/ux/components.md`, live clickable catalog `design/components/index.html` with every variant × state, per-component human confirmation pinned to a section hash, changes only via `change-request`.
- `check_components.py` (registry ↔ live catalog ↔ `CMP-NN` references in docs, tasks and code) and `test_catalog.mjs` (Playwright browser test of the live catalog).
- `user-stories`, `task-spec`, `ui-implementation`, `code-review`, `ux-audit`: UI elements are referenced by `CMP-NN`; a UI task starts only when its components are accepted.

### Changed
- `qa` agent: two modes described explicitly; one batch run of the full suite instead of three runs in a row.

## [1.0.0] - 2026-12-05

### Added
- Claude Code plugin `sdlc-pipeline`: 69 skills, 10 subagents, 6 slash commands, 3 hooks.
- Project kit (`kit/`): stage gate validator, task status and progress scripts, clean-run wrapper, temp-file marker, telemetry report, 23 artifact templates, starter registers, stack-profile placeholder.
- `install.sh` / `install.ps1` and `/sdlc-pipeline:sdlc-init` to install the kit into a project.
- Extracted from a pipeline that has run stages 0–5 on a real desktop application: 2 iterations, 161 completed tasks, 2,200+ commits.
