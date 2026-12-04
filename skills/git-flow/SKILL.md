---
name: git-flow
description: "Ведёт trunk-based flow в репозитории конвейера: ветки feat/T-NNN от main, Conventional Commits с Refs, squash-merge, pre-commit хуки и защищённый main. Используй, когда работаешь с git в конвейере — создаёшь ветку под задачу, коммитишь, открываешь или сливаешь PR, настраиваешь хуки и защиту main; триггеры: «создай ветку», «закоммить», «открой PR», «смёржь», «настрой репозиторий». Не используй для содержания changelog (release-notes), ADR (decision-log) и CI-джоб (ci-pipeline)."
metadata:
  version: "1.1.0"
  stage: "cross"
  agents: "orchestrator, analyst, architect, implementer, reviewer, qa, acceptance, ops"
---

# Git flow конвейера

Скилл задаёт один тип ветки, один формат коммита и один способ слияния. Результат — линейная история `main`, из которой автоматически строятся changelog и проверки.

## Когда применять
Каждый раз, когда агент пишет в репозиторий. Один тип ветки, один формат коммита и один способ слияния —
чтобы `release-notes` строился из `git log` автоматически, `adr_guard.py` работал на `git diff main...HEAD`,
а откат был `workflow_dispatch` с предыдущим SHA. Отступление в одном коммите ломает всю цепочку.

## Вход
- `tasks/T-NNN.md` — задача: `id`, `requirements`, поля `branch`, `pr`, `review_rounds`.
- `main` — единственная долгоживущая ветка; `git fetch origin main` перед любым началом работы.
- `.pre-commit-config.yaml` (корень) и `.claude/hooks/*.sh` — хуки; `assets/pre-commit-config.yaml` — заготовка.
- `CODEOWNERS`, настройки защиты ветки (`gh api repos/:owner/:repo/branches/main/protection`).

## Выход
- Ветка `feat/T-NNN` (или `fix/T-NNN`, `chore/T-NNN`) от актуального `main`, одна задача = одна ветка = один PR.
- Коммиты: `type(scope): subject` ≤ 72 символов, тело с «почему», футер `Refs: T-NNN FR-NNN [NFR-NNN]`; `BREAKING CHANGE:` в футере при несовместимости.
- PR: заголовок = итоговый squash-коммит (`feat(auth): вход по email и паролю`), тело по `assets/pr-body.md`
  (Что/Почему/Как проверить/Refs/Чек-лист ворот), метка `T-NNN`, `pr:` записан в задачу.
- Слияние: только squash, только после `approve` ревьюера (не автора) и зелёного CI; ветка удаляется.
- Защита `main`: запрет прямых пушей и force-push, обязательные проверки `lint, test, security`, ≥ 1 approve, linear history, обязательные хуки.

## Шаги
1. `git fetch origin && git switch -c feat/T-NNN origin/main`; запиши `branch` в `tasks/T-NNN.md`, статус → `in_progress`.
2. Установи хуки: `pre-commit install` (или `.claude/hooks/pre-commit.sh`): форматтер и линтер стека, `gitleaks protect --staged`,
   проверка формата сообщения (Conventional Commits + `Refs:`), запрет файлов > 1 МБ и `*.tfstate`, `.env`.
3. Коммить мелко, по одному логическому изменению; каждый коммит — с `Refs: T-NNN <FR/NFR>`. Проверь: `git log --format=%B -1 | grep -q '^Refs: T-'`.
4. Перед PR: `git fetch origin && git rebase origin/main` (только своя ветка, до публикации PR — после открытия PR не перебазировать, чтобы ревью не терялось);
   `python3 ${CLAUDE_PLUGIN_ROOT}/skills/decision-log/scripts/adr_guard.py --base origin/main docs/decisions/` → exit 0.
5. `gh pr create --title "<type(scope): subject>" --body-file <из assets/pr-body.md> --label T-NNN`; `pr:` → задача, статус → `in_review`.
6. Ревью (`code-review` скилл, агент `reviewer`): каждый раунд `review_rounds += 1`; `changes_requested` → статус задачи; 3 раунда → `blocked` + `escalation`.
7. Слияние: `gh pr merge --squash --delete-branch` после approve и зелёного CI; сообщение squash = заголовок PR + тело с `Refs:`. Задача → `done`, `finished` = время;
   `python3 scripts/validate_artifact.py tasks/T-NNN.md` — без exit 0 задача не считается переданной (артефакты в PR тоже проходят `validate_artifact.py` до запроса ревью).
8. Настройка защиты (один раз, `ops` на этапе 7, с записью в `docs/07-ops.md`): `gh api -X PUT repos/:owner/:repo/branches/main/protection` с
   `required_status_checks: [lint, test, security]`, `required_pull_request_reviews.required_approving_review_count: 1`, `enforce_admins: true`, `allow_force_pushes: false`, `required_linear_history: true`.

## Запрещено
- Коммит или push в `main` напрямую; `git push --force` куда угодно, кроме своей ещё не опубликованной ветки.
- Ветка без `T-NNN` в имени; одна ветка на несколько задач; PR > 400 изменённых строк кода без разбиения (findings `task-decomposition`).
- Merge-коммиты и rebase-merge; слияние автором своего PR; слияние с красным CI или `--admin`.
- Коммиты без `Refs:`; сообщения вида «fix», «wip», «поправил».
- `git commit --no-verify`, `git add -A` без просмотра `git status`; коммит секретов, `.env`, `*.tfstate`, бинарников.
- `git stash`/`reset --hard` без явной команды человека — потеря изменений необратима.

## Разрешено
- `fixup!`-коммиты внутри своей ветки до открытия PR с последующим `rebase -i --autosquash` (неинтерактивно: `GIT_SEQUENCE_EDITOR=: git rebase -i --autosquash`).
- Draft PR для раннего прогона CI (помечается `[WIP]` в заголовке и не передаётся на ревью).
- Ветки `spike/<тема>` для `spikes/` — не сливаются в `main`, удаляются после ADR.

## Желательно
- Один коммит = одно изменение ≤ 200 строк; тело коммита отвечает «почему», не «что».
- `git log --oneline origin/main..HEAD` ≤ 15 коммитов до squash.

## Так / не так
Так:
```
feat(auth): вход по email и паролю

Пароли — argon2id, лимит 5 попыток/мин по NFR-009; сессии в Redis, чтобы
инстансы api были stateless (ADR-004).

Refs: T-014 FR-001 NFR-009
```
Не так: `fix login` в ветке `vlad-work` с `git push origin main` — нет типа, scope, Refs, задачи; прямой push в main.

## Ворота
- Ветка `feat/T-NNN` от свежего `main`; каждый коммит проходит pre-commit и имеет `Refs: T-NNN`.
- `adr_guard.py --base origin/main` → exit 0 перед PR.
- PR слит squash-ом ревьюером (не автором) при зелёных `lint, test, security`; ветка удалена.
- `tasks/T-NNN.md`: `branch`, `pr`, `review_rounds`, `finished` заполнены; `python3 scripts/task_status.py` → exit 0.

## Ссылки
- `assets/pre-commit-config.yaml` — хуки; `assets/pr-body.md` — тело PR; `assets/commit-msg.sh` — проверка сообщения коммита.
