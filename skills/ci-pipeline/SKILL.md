---
name: ci-pipeline
description: "Собирает конвейер GitHub Actions lint → test → security → build → deploy-staging → smoke → manual approve → deploy-prod с защитой окружения prod. Используй, когда инфраструктура уже описана кодом и нужно автоматизировать путь кода в окружения; триггеры: «настрой CI», «github actions», «автодеплой на staging», «ворота перед prod». Не используй для описания инфраструктуры (iac-setup), стратегии выката (release-strategy) и локальных pre-commit хуков (git-flow)."
metadata:
  version: "1.1.0"
  stage: "7"
  agents: "ops"
---

# CI/CD конвейер

Скилл делает CI единственным путём кода в окружения. Результат — workflow GitHub Actions с проверками, деплоем на staging, smoke и ручными воротами перед prod.

## Когда применять
Второй шаг этапа 7, после `iac-setup`. CI — единственный путь кода в окружения: деплой с ноутбука агента
или человека запрещён, иначе `release-notes` и `runbook` описывают не то, что развёрнуто. Третьи
человеческие ворота конвейера (prod) реализуются именно здесь — через GitHub `environment` с required reviewers.

## Вход
- `infra/` — compose/Terraform из `iac-setup`; `outputs.tf` или `.env.example` с URL staging/prod.
- `docs/03-architecture.md` — стек (команды сборки/тестов), список сервисов для `build`.
- `docs/02-requirements.md` — NFR безопасности (какие сканеры обязательны) и порог smoke-проверок.
- `tests/system/` — smoke-подмножество (помечено `@smoke` / `-m smoke` / `//go:build smoke`).
- `docs/03-architecture.md (раздел «11 Риски и угрозы»)` — что сканировать: зависимости, секреты, образы.

## Выход
- `.github/workflows/ci.yml` по `assets/ci.yml` — джобы строго в порядке:
  `lint → test → security → build → deploy-staging → smoke → deploy-prod`, где `deploy-prod` имеет
  `environment: production` (required reviewers = человек) и `needs: smoke`.
- `.github/workflows/pr.yml` — для pull request только `lint → test → security` (без деплоя).
- `.github/dependabot.yml` — обновления зависимостей и actions еженедельно.
- `docs/07-ops.md` раздел «CI/CD»: таблица `Джоба | Что проверяет | Порог fail | Время, мин` и Mermaid-диаграмма пайплайна.
- Инструкция в `docs/07-ops.md`, как создать environment `production` с reviewers (единственное ручное действие в GitHub UI — фиксируется с датой и исполнителем).

## Шаги
1. Из `docs/03-architecture.md` выпиши команды для стека: линтер, тесты, сборка образа, миграции.
   Нет команды — спроси у `implementer` через `handoff-note`, не придумывай.
2. Скопируй `assets/ci.yml`, замени плейсхолдеры `{{...}}`. Все `uses:` закрепи на полный SHA коммита action
   с комментарием версии (`actions/checkout@<sha> # v4.2.2`).
3. `security`: сканер зависимостей (`govulncheck` / `pip-audit` / `npm audit --audit-level=high`), секреты
   (`gitleaks`), образ (`trivy image --severity HIGH,CRITICAL --exit-code 1`). Любая High/Critical = fail.
4. `build`: образ тегируется `${{ github.sha }}` и пушится в registry из ADR; `latest` не используется.
5. `deploy-staging`: `environment: staging`, деплой командой из `infra/README.md` (ssh + `docker compose pull && up -d`
   или `terraform apply -auto-approve -var-file=envs/staging.tfvars` — auto-approve допустим только для staging).
6. `smoke`: запуск smoke-подмножества `tests/system/` против URL staging; `/healthz` и `/readyz` = 200; ≤ 5 мин.
7. `deploy-prod`: `environment: production`, `needs: smoke`, `if: github.ref == 'refs/heads/main'`; шаг ставит тег
   `vX.Y.Z` из `CHANGELOG.md` после успешного деплоя. Стратегия деплоя — из `release-strategy`.
8. Проверь YAML: `python3 -c "import yaml"` недоступен без зависимостей — используй `actionlint` в Docker
   (`docker run --rm -v "$PWD":/repo rhysd/actionlint:latest`) или `gh workflow view` после пуша в ветку.
9. Запусти `python3 scripts/validate_artifact.py docs/07-ops.md`. Без exit 0 артефакт дальше не передаётся.
10. Создание environment `production` с reviewers — ручной шаг человека; запиши запрос в `docs/approvals.md` и
    поставь `waiting_for: human` в `docs/pipeline-state.yaml` до подтверждения.

## Запрещено
- Деплой на prod без `environment: production` с required reviewers; `deploy-prod` без `needs: smoke`.
- `uses: action@main` / `@v4` без SHA; `latest`-теги образов.
- Секреты в workflow-файле; `echo ${{ secrets.X }}` в логах.
- `continue-on-error: true` на `test`, `security`, `smoke`.
- `terraform apply -auto-approve` для prod.
- Деплой вручную (`ssh … docker compose up`) вне CI — даже «один раз для проверки».

## Разрешено
- `workflow_dispatch` с `inputs.environment` для повторного деплоя уже собранного образа (откат по тегу).
- Кэш зависимостей (`actions/cache`) и матрица версий в `test`.
- `concurrency: { group: deploy-${{ env }}, cancel-in-progress: false }` на деплой-джобах.

## Желательно
- Публиковать отчёты k6/axe/ZAP из `smoke` как артефакты workflow (`actions/upload-artifact`).
- Время `lint → build` ≤ 10 мин; дольше — findings адресату `implementer` (разделить тесты).

## Так / не так
Так:
```yaml
deploy-prod:
  needs: smoke
  if: github.ref == 'refs/heads/main'
  environment: { name: production, url: ${{ vars.PROD_URL }} }
```
Не так:
```yaml
deploy-prod:
  needs: build
  run: ssh prod "docker compose pull && docker compose up -d"   # без smoke, без environment, без reviewers
```

## Ворота
- `actionlint` → без ошибок; все `uses:` закреплены SHA.
- Порядок джоб и `needs` соответствуют шаблону; `deploy-prod` требует `environment: production`.
- `security` падает на High/Critical; `smoke` проверяет `/healthz`, `/readyz` и smoke-тесты.
- Environment `production` с reviewers создан человеком — запись в `docs/approvals.md`.
- `validate_artifact.py docs/07-ops.md` → exit 0.

## Ссылки
- `assets/ci.yml` — шаблон workflow со всеми джобами и защитой prod.
