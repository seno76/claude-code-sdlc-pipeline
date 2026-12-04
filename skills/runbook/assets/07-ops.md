# Эксплуатация — {{project}}

Документ для дежурного, не участвовавшего в разработке: каждая строка — команда. Откат ≤ 5 мин (замер: {{YYYY-MM-DD}}, {{мин}} мин на staging).

## Окружения

| Окружение | Как поднимается | URL | Кто имеет доступ |
|---|---|---|---|
| staging | `infra/staging/docker-compose.staging.yml` через CI `deploy-staging` | {{STAGING_URL}} | ops, acceptance |
| prod | `infra/terraform envs/prod.tfvars` через CI `deploy-prod` (environment production) | {{PROD_URL}} | ops (deploy), human (approve) |

## Карта системы

```mermaid
flowchart LR
  U[Пользователь] --> P[Reverse proxy]
  P --> A[api]
  P --> W[web]
  A --> DB[(PostgreSQL)]
  A --> C[(Redis)]
  A -. OTLP .-> O[otel-collector]
  O --> M[Prometheus / Grafana]
  M -. alerts .-> H[Дежурный]
```

## CI/CD

| Джоба | Что проверяет | Порог fail | Время, мин |
|---|---|---|---|
| lint | линтер стека | любая ошибка | 1 |
| test | юнит + интеграционные | любой fail | 4 |
| security | gitleaks, аудит зависимостей, trivy | High/Critical | 3 |
| build | образ `IMAGE:<sha>` | ошибка сборки | 3 |
| deploy-staging | выкат на staging | ошибка деплоя | 2 |
| smoke | `/healthz`, `/readyz`, `@smoke` тесты | любой fail | 3 |
| deploy-prod | environment `production`, approve человека | — | 2 |

## Выкат

| Компонент | Стратегия (ADR) | Команда выката | Команда отката | Время отката, мин |
|---|---|---|---|---|
| api | {{blue-green / по тегу}} (ADR-{{NNN}}) | CI `deploy-prod` | см. «Откат» | {{мин}} |

## Откат

Цель ≤ 5 мин. Миграции expand/contract — при откате ничего не делать с БД.

1. Определить предыдущий тег: `git tag --sort=-v:refname | head -2` (1 мин).
2. Запустить CI вручную: `gh workflow run ci.yml -f image_tag=<prev sha>` или переключить цвет:
   `ssh prod 'make switch COLOR=blue'` (1 мин).
3. Проверить: `curl -fsS {{PROD_URL}}/readyz`; `BASE_URL={{PROD_URL}} {{smoke_command}}` (2 мин).
4. Записать инцидент в `docs/07-release-NNN.md` раздел «Инциденты» (1 мин).

## Наблюдаемость

| SLO | NFR-ID | Метрика | Порог алерта | Окно | Severity | Runbook-раздел |
|---|---|---|---|---|---|---|
| p95 API < 300 мс | NFR-001 | http_request_duration_seconds | > 0,3 | 10m | page | #медленный-api |

| Логи | Метрики | Трейсы | Алерты |
|---|---|---|---|
| {{URL}} | {{URL}} | {{URL}} | {{URL}} |

## Симптомы

| Алерт / симптом | Проверка (команда) | Действие (команда) | Откат? | Эскалация |
|---|---|---|---|---|
| ApiLatencyP95High <a id="медленный-api"></a> | `curl -w '%{time_total}\n' -o /dev/null -s {{PROD_URL}}/api/v1/healthz`; `ssh prod 'docker compose logs --since 10m api \| grep -c slow_query'` | если после последнего деплоя < 1 ч → «Откат»; иначе `ssh prod 'docker compose restart cache'` | да | 15 мин без эффекта → человек |
| ApiErrorRateHigh <a id="ошибки-5xx"></a> | `ssh prod 'docker compose logs --since 5m api \| grep level=error \| head -20'` | по тексту ошибки: БД → ApiNotReady; код → «Откат» | да | сразу человек при > 5 % |
| ApiNotReady <a id="сервис-не-готов"></a> | `curl -s {{PROD_URL}}/readyz`; `ssh prod 'docker compose ps'` | `ssh prod 'docker compose restart db'`; через 30 с повторить readyz | нет | 10 мин → человек |
| ProductEventStalled <a id="нет-бизнес-событий"></a> | `curl -s {{PROD_URL}}/metrics \| grep product_` ; проверить web `/healthz` | если web 5xx → «Откат» web; иначе ticket аналитику | возможно | ticket |

## Инцидент безопасности

1. Сохранить логи: `ssh prod 'docker compose logs --since 24h > /var/backups/incident-$(date +%F).log'`.
2. Ротация секретов: новая версия секрета в менеджере секретов (`yc lockbox secret add-version …`, `aws secretsmanager put-secret-value …`, `vault kv put …`) / обновить `.env` из хранилища; `docker compose up -d` (перечитать env).
3. Отзыв сессий: `{{команда инвалидации токенов}}`.
4. Удаление данных или остановка prod — только с подтверждением человека ({{контакт}}); запись в `docs/approvals.md`.

## Доступы и контакты

| Роль | Кто | Как связаться | Доступ к |
|---|---|---|---|
| Владелец продукта | {{имя}} | {{канал}} | approve prod |
| Дежурный ops | агент ops / {{имя}} | {{канал}} | staging, prod (deploy) |
| Секреты | — | — | менеджер секретов `{{secret-id}}` / `infra/staging/.env` на хосте |

## Регламентные работы

| Работа | Периодичность | Команда | Проверка |
|---|---|---|---|
| Бэкап БД | ежедневно 03:00 | `pg_dump … \| gzip > backups/$(date +%F).sql.gz` (cron на хосте / managed) | `ls -la backups/ \| tail -1` |
| Восстановление из бэкапа (учение) | раз в итерацию | `psql < backups/<file>` на staging | smoke-тест |
| Обновление зависимостей | еженедельно (dependabot) | PR в CI | `security` зелёный |
| Ротация секретов | раз в 90 дней | см. «Инцидент безопасности» п. 2 | `/readyz` 200 |
