# Contributing

1. One change per pull request: one skill, one agent or one script.
2. Skill format follows [docs/skill-style.md](docs/skill-style.md): the [Agent Skills specification](https://agentskills.io/specification) (name `a-z0-9-` ≤ 64, description ≤ 1024 in third person saying what the skill does and when to use it, string-only `metadata`, `scripts/` `references/` `assets/`, SKILL.md ≤ 500 lines) plus one body template. Check: `python3 kit/scripts/check_skills.py skills` must exit 0.
3. Scripts: Python ≥ 3.10, standard library only, tests in `kit/scripts/tests` (`python3 -m pytest kit/scripts/tests`).
4. Validate the plugin: `claude plugin validate .`.
5. Commit messages: [Conventional Commits 1.0](https://www.conventionalcommits.org/en/v1.0.0/), scope = skill or script name.
6. Skill texts are in Russian. English translations of skills are welcome as separate pull requests.
