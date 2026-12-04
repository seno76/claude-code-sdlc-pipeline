---
name: interface-first
description: "Выносит все контракты — api/openapi.yaml, схемы событий, SQL-миграции, сигнатуры портов — в отдельную первую задачу T-000 и замораживает их до начала реализации, чтобы параллельные задачи не ломали друг друга. Используй, когда начинается этап 3 и задачи ещё не розданы; триггеры: «контракты сначала», «T-000», «заморозить API», «openapi до кода». Не используй для изменения уже замороженного контракта (change-request, docs/changes/CR-NNN.md) и для реализации эндпоинтов (tdd-cycle)."
metadata:
  version: "1.1.0"
  stage: "3"
  agents: "architect, orchestrator"
---

# Контракты первыми (T-000)

## Когда применять
Первая задача этапа 3, до `walking-skeleton` и всех остальных. T-000 — единственная задача без `depends_on`;
все остальные зависят от неё прямо или транзитивно. После `done` контракты заморожены: любое изменение —
через `docs/changes/CR-NNN.md`, отдельную задачу и обновление `depends_on` у затронутых.

## Вход
- `docs/02-requirements.md`, `docs/02-stories/US-NNN.md` — какие операции и данные нужны.
- `docs/03-architecture.md` — раздел 5 (интерфейсы контейнеров), раздел 8.1 (поток данных: что передаётся по каждому ребру), раздел 6 (sequence).
- `docs/03-architecture.md (раздел «11 Риски и угрозы»)` — требования к аутентификации/подписи в контрактах (security schemes, подпись webhook).
- `.claude/skills/stack-profile/` — формат миграций и генерации кода из контракта.

## Выход
Задача `tasks/T-000.md` (по шаблону `task-decomposition`), `requirements` — NFR сопровождаемости/совместимости (например NFR-011) и FR, чьи интерфейсы описывает. Её `## Файлы`:
1. `api/openapi.yaml` — OpenAPI 3.1: все пути из FR текущей итерации, схемы запросов/ответов, `components/securitySchemes`, ошибки в формате RFC 9457 (`application/problem+json`), `operationId` у каждой операции, примеры (`examples`) для каждого тела.
2. `api/events/<name>.v1.json` — JSON Schema каждого события из раздела 8.1 (поле `type`, `version`, `occurred_at`, `trace_id`, `payload`).
3. `migrations/<timestamp>_<name>.sql` — схема всех таблиц итерации с индексами из раздела 10 архитектуры (только DDL, с откатом).
4. `src|internal/.../ports.*` — интерфейсы/Protocol портов service → repo/publisher (только сигнатуры, реализаций нет).
5. `api/README.md` — правило заморозки: «изменение только через CR-NNN; версия контракта; дата заморозки».
Приёмка T-000 (Gherkin): контракт валиден (линтер OpenAPI проходит), миграции применяются и откатываются на пустой БД, из контракта генерируется код/клиент без ошибок (если стек генерирует), каждая FR итерации имеет операцию в `openapi.yaml` (таблица FR → operationId в `## Контракт`).

## Шаги
1. Из US/FR итерации составь таблицу `FR-ID | operationId | метод путь | событие | таблицы`. Пустая ячейка допустима, пустая строка — нет.
2. Напиши `api/openapi.yaml`: пути, схемы с `required` и `additionalProperties: false` для входных тел (threat-model DF-01 T), `securitySchemes` из threat-model, ошибки `problem+json` с перечислимым `type`. Пагинация и фильтры — только если есть NFR/FR на них.
3. Для каждого ребра flowchart 8.1 с событием — JSON Schema события с версией `v1` в имени файла.
4. Напиши миграции: таблицы, ограничения (FK, UNIQUE, CHECK для инвариантов домена), индексы из раздела 10 (NFR задержки). Данные не вставлять.
5. Опиши порты (интерфейсы) по правилам слоёв профиля стека — минимальный набор методов, нужный задачам итерации.
6. Прогони валидатор OpenAPI и генератор кода из `check.sh` профиля стека; примени миграции на пустую БД (testcontainers) `up → down → up`.
7. Создай `tasks/T-000.md`, запусти `python3 ${CLAUDE_PLUGIN_ROOT}/skills/task-spec/scripts/check_task.py tasks/T-000.md` и `python3 scripts/validate_artifact.py tasks/T-000.md api/openapi.yaml`.
8. После ревью (reviewer, не автор) и `done` — запиши в `api/README.md` дату заморозки и хэш коммита; `docs/pipeline-state.yaml.contracts_frozen: true`.

## Запрещено
- Начинать любую другую задачу до `T-000: done`.
- Менять `api/openapi.yaml`, схемы событий или применённые миграции внутри обычной задачи — только CR → отдельная задача → `depends_on` у затронутых.
- Контракт без `operationId`, без схемы ошибок, с `additionalProperties` по умолчанию у входных тел.
- Миграция с данными или с бизнес-логикой; миграция без отката.
- Операция в контракте без FR («на будущее»).

## Разрешено
- Новая миграция (не правка существующей) в обычной задаче, если она добавляет таблицу/столбец, не меняя существующие контракты, и задача это объявляет в `## Контракт`.
- Расширение контракта новой операцией через CR, если ни одна существующая операция не меняется (обратно совместимо) — `depends_on` обновляются только у задач, использующих новую операцию.

## Желательно
- Хранить контракт-тесты (`tests/contract/`) — проверка, что реализация соответствует `openapi.yaml` (входит в `check.sh` шаг `contract`).
- Версионировать события по имени файла (`order-created.v1.json`), а не по полю внутри.

## Так / не так
Так:
```yaml
paths:
  /v1/orders:
    post:
      operationId: createOrder
      security: [{ sessionCookie: [] }]
      requestBody: { required: true, content: { application/json: { schema: { $ref: '#/components/schemas/OrderIn' }, examples: { basic: { value: { customer_id: c1, items: [{ sku: A, qty: 2 }] } } } } } }
      responses:
        '201': { content: { application/json: { schema: { $ref: '#/components/schemas/OrderOut' } } } }
        '400': { content: { application/problem+json: { schema: { $ref: '#/components/schemas/Problem' } } } }
components:
  schemas:
    OrderIn: { type: object, additionalProperties: false, required: [customer_id, items], properties: { … } }
```
Не так: `POST /orders` без `operationId`, тело `type: object` без `properties`, ответы только `200`, ошибки «как получится», контракт дописывается в T-012 по ходу реализации.

## Ворота
- `tasks/T-000.md` → `check_task.py` exit 0; `status: done` после ревью reviewer-ом.
- `api/openapi.yaml` валиден; каждая FR итерации имеет operationId (таблица в `## Контракт` T-000).
- Миграции `up → down → up` проходят на пустой БД.
- `docs/pipeline-state.yaml.contracts_frozen: true` с датой.
- Все остальные задачи имеют T-000 в транзитивных зависимостях (`dep_graph.py` печатает T-000 первым в критическом пути).

## Ссылки
- `references/contract-checklist.md` — чек-лист контракта OpenAPI/событий/миграций и процедура изменения через CR.
