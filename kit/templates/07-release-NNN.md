# Релиз {{NNN}} — проверка через 24 ч

## Сводка

Вердикт: {{stable | degraded | rolled back}}. Версия `v{{X.Y.Z}}`, SHA `{{sha}}`, деплой `{{deploy_ts}}`,
окно наблюдения `{{deploy_ts}}` — `{{deploy_ts+24h}}`. Откат: {{нет | да, за N мин, approvals.md №K}}.

## NFR vs факт

| NFR-ID | Порог | Факт (p50 / p95 / max за 24 ч) | Запрос PromQL | Вердикт |
|---|---|---|---|---|
| NFR-001 | p95 ≤ 300 мс | 110 / 265 / 1 840 мс | `histogram_quantile(0.95, sum by(le)(rate(http_request_duration_seconds_bucket{service="api"}[5m])))` | pass |
| NFR-002 | 5xx ≤ 0,5 % | 0,12 % | `sum(rate(http_requests_total{code=~"5.."}[5m]))/sum(rate(http_requests_total[5m]))` | pass |

## Метрика успеха

- Цитата из intake: «{{…}}».
- Значение за 24 ч: {{N}} (`product_{{event}}_total`); проверяема: да / нет ({{почему}}).
- Сравнение с предыдущим релизом: {{N-1 → N}}.

## Ошибки

| Ошибка (сигнатура) | Число за 24 ч | Затронуто пользователей | Первое появление | Задача / причина отказа |
|---|---|---|---|---|
| `pq: deadlock detected` in `invoices.Pay` | 7 | 5 | {{ts}} | T-{{NNN}} (FR-012) |
| `context canceled` in `/healthz` | 120 | 0 | {{ts}} | отказ: probe-таймаут балансировщика, не влияет на FR; tech-debt TD-{{NN}} |

## Алерты

| Алерт | Сработал (ts) | Реакция, мин | Runbook помог | Правка runbook |
|---|---|---|---|---|
| ApiNotReady | {{ts}} | 6 | да | — |

## Решение

{{оставить | выключить флаг FLAG_NAME | откатить}} — решил {{ops / human (approvals.md №K)}}. Основание: {{правило из post-release-check шаг 6, одно предложение}}.

Передано в `improvement-loop`: задачи T-{{NNN}}…, findings F-{{NNN}}….
