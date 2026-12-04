---
name: iac-setup
description: "Описывает инфраструктуру staging и prod кодом в infra/: Terraform/OpenTofu с провайдером облака из ADR для prod или docker-compose для staging — так, чтобы ни одно действие не делалось руками в консоли облака. Используй, когда начинается этап 7 и нужно поднять окружения; триггеры: «подними staging», «инфраструктура как код», «terraform», «infra/», «где будет крутиться». Не используй для CI (ci-pipeline), стратегии выката (release-strategy) и локального dev-окружения."
metadata:
  version: "1.1.0"
  stage: "7"
  agents: "ops"
---

# Инфраструктура как код

## Когда применять
Первый шаг этапа 7, после одобрения отчёта о приёмке. Любое окружение, созданное кликами в консоли,
невоспроизводимо: после инцидента его нельзя пересобрать, а `runbook` не сможет обещать откат за 5 минут.
Выбор между Terraform и docker-compose задаётся сложностью (`docs/03-complexity.md`) и разделом
«Развёртывание» архитектуры (arc42 §7), а не предпочтением агента.

## Вход
- `docs/03-architecture.md` — arc42 §7 «Развёртывание»: узлы, сервисы, сети, внешние зависимости.
- `docs/02-requirements.md` — NFR: доступность, RPO/RTO, регион хранения данных, объём.
- `docs/03-architecture.md (раздел «11 Риски и угрозы»)` — границы доверия, что должно быть в приватной сети.
- `docs/03-complexity.md` — общий балл: ≤ 2 → staging и prod на docker-compose + одна ВМ; ≥ 3 → Terraform.
- `docs/decisions/ADR-NNN.md` — решение по облаку/хостингу (должно существовать; нет → `decision-log`).

## Выход
```
infra/
├── README.md                    # как применить: ровно команды, без прозы
├── staging/docker-compose.staging.yml   # по assets/docker-compose.staging.yml
├── staging/.env.example         # все переменные, значения-заглушки
├── terraform/                   # только при сложности ≥ 3
│   ├── versions.tf  providers.tf  variables.tf  main.tf  outputs.tf
│   ├── envs/staging.tfvars  envs/prod.tfvars
│   └── backend.tf               # удалённое состояние (Object Storage + lock), не локальный файл
└── scripts/bootstrap.sh         # единственный ручной шаг: создать bucket для state и сервисный аккаунт
```
Плюс `docs/decisions/ADR-NNN.md` «Инфраструктура: compose vs Terraform» по MADR и запись в `docs/07-ops.md`
раздел «Окружения» (таблица `Окружение | Как поднимается | URL | Кто имеет доступ`).

## Шаги
1. Выпиши из arc42 §7 все компоненты и внешние зависимости в таблицу `Компонент | Образ/ресурс | Порт | Хранилище | Секреты`.
   Компонент без строки в таблице в инфраструктуру не попадает.
2. Выбери режим по сложности. При ≥ 3 проверь ADR о провайдере; нет ADR — стоп, вызвать `decision-log`.
3. Staging: заполни `assets/docker-compose.staging.yml`: `healthcheck` у каждого сервиса, `restart: unless-stopped`,
   лимиты `deploy.resources`, именованные тома, секреты только через `env_file`. Проверь `docker compose config -q`.
4. Terraform (при ≥ 3): `terraform fmt -check`, `terraform validate`, `terraform plan -var-file=envs/staging.tfvars`.
   Провайдер — из ADR (AWS, GCP, Azure, Yandex Cloud, Hetzner и т. п.). Состояние — удалённый backend с блокировкой
   (`s3`-совместимое хранилище с `use_lockfile`, `gcs`, `azurerm` или аналог провайдера).
   Ресурсы по таблице шага 1: сеть и подсеть, вычисления (ВМ или serverless-контейнер), управляемая БД при наличии БД
   в arc42, менеджер секретов провайдера (AWS Secrets Manager, GCP Secret Manager, Azure Key Vault, Yandex Lockbox).
5. Добавь в `.gitignore`: `*.tfstate*`, `.terraform/`, `infra/**/.env`. Проверь `git status` — ни одного секрета.
6. Запусти `scripts/validate_artifact.py docs/07-ops.md` и `${CLAUDE_PLUGIN_ROOT}/skills/decision-log/scripts/adr_guard.py`
   (новые конфиги в `infra/` требуют ADR). Без exit 0 артефакт дальше не передаётся.
7. Применение (`terraform apply`, первый `docker compose up` на staging-хосте) — необратимое платное действие:
   только после записи `approve` в `docs/approvals.md`. Запиши вывод `apply`/`up` в `docs/07-ops.md`.

## Запрещено
- Создавать, менять или удалять ресурсы в консоли облака или через CLI провайдера (`aws`, `gcloud`, `az`, `yc` …) вне `bootstrap.sh`.
- Хранить `terraform.tfstate` в git или локально; хранить секреты в `*.tf`, `*.yml`, `.env` под git.
- `terraform apply` без `plan`, сохранённого в `docs/07-ops.md`, и без `approve` человека.
- Открывать БД/кэш наружу (`0.0.0.0`) — только внутренняя сеть, по модели угроз.
- Разные конфигурации staging и prod по структуре (отличаться могут только `*.tfvars` / `.env`).

## Разрешено
- Один `docker-compose.staging.yml` с `profiles` для необязательных сервисов (мониторинг, ZAP).
- Использовать managed-сервисы вместо контейнеров, если это закреплено в ADR.

## Желательно
- `infra/README.md` ≤ 30 строк: три блока команд (bootstrap, plan/apply, destroy).
- `outputs.tf` отдаёт URL staging/prod — его читают `ci-pipeline` и `post-release-check`.

## Так / не так
Так:
```hcl
# пример для AWS; для другого провайдера — его ресурс управляемой БД и менеджер секретов
resource "aws_db_instance" "main" {
  identifier                  = "${var.project}-${var.env}-pg"
  engine                      = "postgres"
  db_subnet_group_name        = aws_db_subnet_group.private.name
  publicly_accessible         = false
  manage_master_user_password = true # пароль — в Secrets Manager, не в tfvars
}
```
Не так:
`# БД создана в консоли, connection string в .env на сервере` — невоспроизводимо, секрет вне IaC, `runbook` не сможет откатить.

## Ворота
- `docker compose config -q` → exit 0; при Terraform — `fmt -check`, `validate`, `plan` без ошибок.
- Ни одного секрета в git (`git grep -iE "password|secret|token" infra/` даёт только ссылки на менеджер секретов/env).
- ADR на выбор инфраструктуры существует, `adr_guard.py` → exit 0.
- `docs/07-ops.md` раздел «Окружения» заполнен; `validate_artifact.py` → exit 0.
- `apply`/`up` выполнен только после `approve` в `docs/approvals.md`.

## Ссылки
- `assets/docker-compose.staging.yml` — шаблон стенда с healthcheck и лимитами.
