# Отчёт о приёмке — итерация {{iteration}}

Вердикт: {{accept | accept-with-findings | reject}}. Коммит: `{{git_sha}}`. Дата: {{YYYY-MM-DD}}.

## Coverage

Источник: `traceability-audit` (`scripts/trace_audit.py`).

| req_id | Приоритет | story_id | task_id | test_id | Статус задачи | Пробел |
|---|---|---|---|---|---|---|
| FR-001 | Must | US-001 | T-001 | test_login_ok | done | — |

### Тесты без требования

| test_id | Файл | Действие |
|---|---|---|
| — | — | — |

Итог: Must без test_id: 0; Should без test_id: 0; требований всего: N; покрытие тестами: N %.

## System

Источник: `system-test`.

Стенд: `docker compose -f infra/docker-compose.staging.yml up -d --wait`; коммит `{{git_sha}}`; образы: `{{images}}`.

| Сценарий | US-ID | Шаги (Gherkin) | Результат | Артефакт |
|---|---|---|---|---|
| Вход по email | US-001 | Given зарегистрирован / When вводит email+пароль / Then видит дашборд | pass | artifacts/US-001/login.png |

### NFR

| NFR-ID | Инструмент | Порог | Факт | Вердикт | Артефакт |
|---|---|---|---|---|---|
| NFR-001 | k6 | p95 ≤ 300 мс @ 200 RPS | p95 = 212 мс | pass | artifacts/nfr/k6.json |
| NFR-002 | axe (WCAG 2.2 AA) | 0 critical/serious | 0 | pass | artifacts/nfr/axe.json |
| NFR-003 | ZAP baseline | 0 High/Medium | 0 | pass | artifacts/nfr/zap.html |

## Fit

Источник: `intake-reconciliation` (агент с чистым контекстом, только `docs/00-intake.md`).

| № | Персона | Ожидание из intake | Что увидел в приложении | Расхождение (критично / заметно / косметика) |
|---|---|---|---|---|
| 1 | — | — | — | — |

Метрика успеха из intake: {{metric}} — проверяема в текущей версии: да / нет.

## Drift

Источник: `scope-drift-check` (`scripts/drift_check.py`).

| Путь / экран | Где найдено | В SRS | В backlog | Решение (ADR-NNN / удалить / CR-NNN) |
|---|---|---|---|---|
| — | — | — | — | — |

## Decisions

| № | Решение | Основание | Кто принял (агент / человек) | Ссылка |
|---|---|---|---|---|
| 1 | Could FR-003 принято без теста | приоритет Could, срок итерации | acceptance | findings F-012 |
