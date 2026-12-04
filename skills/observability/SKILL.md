---
name: observability
description: "Настраивает наблюдаемость сервиса: структурные логи (slog/structlog), RED-метрики, эндпоинты /healthz и /readyz, трассировку OpenTelemetry и алерты на SLO, выведенные из NFR. Используй, когда сервис выкатывается на staging/prod; триггеры: «логи», «метрики», «алерты», «healthcheck», «трейсинг», «как узнаем, что упало». Не используй для нагрузочного тестирования (system-test), runbook (runbook) и анализа метрик после релиза (post-release-check)."
metadata:
  version: "1.1.0"
  stage: "7"
  agents: "ops"
---

# Наблюдаемость

## Когда применять
Четвёртый шаг этапа 7, до первого prod-деплоя: `post-release-check` через 24 часа сравнивает метрики с NFR —
без метрик сравнивать нечего, а `runbook` без алертов узнаёт об инциденте от пользователей. Каждый алерт
выводится из конкретного NFR-ID; алерт «на всякий случай» запрещён.

## Вход
- `docs/02-requirements.md` — NFR с числами: задержка (p95/p99), доступность, частота ошибок, RPS — из них SLO.
- `docs/03-architecture.md` — компоненты, точки входа (HTTP, очереди, cron), внешние зависимости для `/readyz`.
- `docs/00-intake.md` — метрика успеха продукта (бизнес-событие, которое нужно логировать/считать).
- `infra/` — где поднимать collector/Prometheus/Grafana (профиль `observability` в compose).
- Стек из ADR: Go → `log/slog` + `otelhttp`; Python → `structlog` + `opentelemetry-sdk`; Node → `pino` + `@opentelemetry/sdk-node`.

## Выход
1. Код (через задачи `T-NNN` для `implementer`, `ops` код не пишет):
   - логи JSON: обязательные поля `ts, level, msg, service, version, trace_id, span_id, request_id`; без PII (по модели угроз);
   - RED-метрики на каждую точку входа: `http_requests_total{route,method,code}`, `http_request_duration_seconds_bucket{route}`, `http_requests_errors_total`;
   - `GET /healthz` → 200 всегда, когда процесс жив (без зависимостей); `GET /readyz` → 200, когда БД/кэш/очередь доступны, иначе 503 с JSON `{"db":"ok","cache":"fail"}`;
   - OpenTelemetry: трассировка входящих запросов и исходящих вызовов (БД, HTTP), экспорт OTLP в collector; `trace_id` в логах;
   - бизнес-событие метрики успеха из intake как counter `product_<event>_total`.
2. `infra/observability/`: `otel-collector.yml`, `prometheus.yml`, `alerts.yml` (по `assets/alerts.yml`), дашборд Grafana JSON с 4 панелями RED + бизнес-метрика.
3. `docs/07-ops.md` раздел «Наблюдаемость»: таблица `SLO | NFR-ID | Метрика | Порог алерта | Окно | Severity | Runbook-раздел`
   и таблица «Где смотреть» (`Логи | Метрики | Трейсы | Алерты` → URL).

## Шаги
1. Из каждого NFR с числом сформулируй SLO: `p95(http_request_duration_seconds{route="/api/…"}) < 0.3 за 5m`. NFR без числа → findings адресату `analyst`.
2. Для каждого SLO — одно правило в `alerts.yml`: выражение, `for` (окно), `severity` (`page` — нарушение Must NFR; `ticket` — Should), `annotations.runbook` = якорь раздела в `docs/07-ops.md`.
3. Заведи задачи `T-NNN` для `implementer`: логи, RED-метрики, `/healthz`+`/readyz`, OTel, бизнес-счётчик. В каждой — критерии приёмки (поля лога, имена метрик, коды ответов).
4. После выполнения задач проверь на staging: `curl -s :8080/metrics | grep http_request_duration_seconds_bucket`, `curl -i :8080/readyz` при остановленной БД → 503,
   `docker compose logs api | head -1 | python3 -m json.tool` → валидный JSON с `trace_id`.
5. Проверь алерты: `promtool check rules infra/observability/alerts.yml` (в Docker `prom/prometheus`); искусственно нарушь SLO (`k6` с превышением) → алерт сработал.
6. Заполни «Наблюдаемость» в `docs/07-ops.md`; запусти `python3 scripts/validate_artifact.py docs/07-ops.md`. Без exit 0 артефакт дальше не передаётся.

## Запрещено
- Алерт без ссылки на NFR-ID и без раздела runbook в аннотации.
- Логи в свободном тексте (`printf`, `console.log`), логирование тел запросов, токенов, email и других PII.
- `/healthz`, зависящий от БД (при падении БД перестанут перезапускаться поды/контейнеры); `/readyz`, не проверяющий зависимости.
- Метрики с неограниченной кардинальностью (`user_id`, полный URL с параметрами в label).
- Отправка телеметрии во внешний SaaS без ADR (`decision-log`) — это новая зависимость и регион хранения данных.

## Разрешено
- Один OTel collector на все сигналы (логи, метрики, трейсы), экспорт в Prometheus + Loki/Tempo или в managed-сервис по ADR.
- Severity `info` для бизнес-метрики без алерта (только дашборд).

## Желательно
- Burn-rate алерты (две скорости: 1h/5m и 6h/30m) вместо порога «мгновенно», если доступность задана в NFR как процент.
- Трассировка seed-операций и миграций, чтобы `post-release-check` видел длительность деплоя.

## Так / не так
Так:
```yaml
- alert: ApiLatencyP95High
  expr: histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket{service="api"}[5m]))) > 0.3
  for: 10m
  labels: { severity: page, nfr: NFR-001 }
  annotations: { runbook: "docs/07-ops.md#медленный-api" }
```
Не так:
`- alert: HighCPU  expr: cpu > 80  labels: {severity: critical}` — не из NFR, нет окна, нет runbook; CPU 80 % не нарушает ни одного SLO.

## Ворота
- Каждый NFR с числом → строка SLO в `docs/07-ops.md` и правило в `alerts.yml`; `promtool check rules` → exit 0.
- `/healthz` и `/readyz` проверены на staging, включая 503 при недоступной зависимости.
- Первая строка лога — валидный JSON с `trace_id`; `/metrics` отдаёт RED-метрики.
- Бизнес-счётчик метрики успеха из intake существует.
- `validate_artifact.py docs/07-ops.md` → exit 0.

## Ссылки
- `assets/alerts.yml` — правила Prometheus с привязкой к NFR и runbook.
