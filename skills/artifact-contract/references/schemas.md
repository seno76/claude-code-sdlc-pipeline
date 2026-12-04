# Схемы межэтапных артефактов

## Содержание

- docs/pipeline-state.yaml
- docs/approvals.md
- docs/00-intake.md
- docs/02-requirements.md (SRS, ISO/IEC/IEEE 29148)
- docs/02-stories/US-NNN.md
- docs/02-traceability.csv
- docs/03-complexity.md
- docs/03-architecture.md (arc42)
- docs/03-architecture.md (раздел «11 Риски и угрозы»)
- docs/04-plan.md
- tasks/T-NNN.md
- docs/05-test-report.md
- docs/05-test-report.md (раздел «UX-аудит»)
- docs/06-acceptance-report.md
- docs/06-pipeline-metrics.md
- docs/07-ops.md
- docs/07-release-NNN.md
- docs/next-iteration.md
- docs/risks.md (ISO 31000)
- docs/backlog.md, docs/tech-debt.md, docs/tech-debt.md (раздел «UI»), docs/tech-debt.md (раздел «Находки»)
- docs/decisions/ADR-NNN.md (MADR)
- docs/changes/CR-NNN.md
- docs/ux/{research.md, flows.md, design-system.md}

Общие правила: UTF-8, Markdown; заголовки `##` второго уровня в указанном порядке; frontmatter YAML там, где указан.
ID: `FR-NNN`, `NFR-NNN`, `US-NNN`, `T-NNN`, `ADR-NNN`, `CR-NNN`, `R-NNN`, `F-NNN`, `TD-NNN`, `UD-NNN` — ровно три цифры.
Дата/время — ISO 8601 (`2026-10-29` или `2026-10-29T10:00:00Z`).

## docs/pipeline-state.yaml

| Поле | Тип | Обязательно | Допустимые значения |
|---|---|---|---|
| `stage` | string | да | `"0"`…`"7"` |
| `iteration` | int | да | ≥ 1 |
| `waiting_for` | string | да | `none`, `human`, `agent:<name>`, `ci` |
| `current_tasks` | list[string] | да | `T-NNN`, может быть пустым `[]` |
| `started` | datetime | да | начало итерации |
| `updated` | datetime | да | последнее изменение файла |
| `collapsed_stages` | list[int] | нет | подмножество 0..2 (по `complexity-profile`) |
| `gate_pending` | string | нет | `0`, `2`, `7` — какие ворота ждут ответа |

Ничего другого. Кто меняет: `stage` — orchestrator; `current_tasks` — orchestrator, implementer; `waiting_for` — любой агент через `escalation`.

## docs/approvals.md

Таблица `| № | Дата | Ворота/вопрос | Варианты | Ответ человека | Кто спрашивал |`. Добавление только в конец; строки не редактируются.

## docs/00-intake.md

Разделы: `## Problem` (JTBD-формулировка), `## Persona` (таблица `Персона | Контекст | Цель`), `## Success metric` (одно измеримое число + срок),
`## Scope out`, `## Constraints` (бюджет, срок, стек, регуляторика), `## Decision` (ворота 0: `go / no-go`, ссылка на approvals №).

## docs/02-requirements.md (SRS, ISO/IEC/IEEE 29148)

Разделы: `## Назначение и область`, `## Термины`, `## Функциональные требования` (таблица `ID | Требование | Приоритет (Must/Should/Could/Won't) | Источник (US-NNN) | Критерий проверки`),
`## Нефункциональные требования` (таблица `ID | Характеристика (ISO/IEC 25010:2023) | Требование | Метрика и порог | Приоритет`),
`## Ограничения`, `## Допущения и зависимости`, `## Открытые вопросы`. Каждое требование — одно предложение с модальным «должен».

## docs/02-stories/US-NNN.md

Frontmatter: `id, persona, requirements: [FR-…], priority, status (draft|ready|done)`.
Разделы: `## История` («Как <персона>, я хочу …, чтобы …»), `## Критерии приёмки` (Gherkin: минимум один `Scenario` с `Given/When/Then`), `## Вне скоупа`.

## docs/02-traceability.csv

Заголовок ровно: `req_id,story_id,task_id,test_id,module`. Несколько `test_id` через `;`. Одна строка на пару требование–задача.

## docs/03-complexity.md

См. скилл `complexity-profile`: `## Измерения` (8 строк), `## Целевые свойства системы`, `## Общий балл сложности`, `## Следствие для конвейера`.

## docs/03-architecture.md (arc42)

Разделы `## 1 Введение и цели` … `## 12 Глоссарий` (нумерация arc42), обязательно: §3 Контекст (C4 L1 Mermaid), §5 Строительные блоки (C4 L2 Mermaid),
§7 Развёртывание (Mermaid + таблица `Компонент | Образ/ресурс | Порт | Хранилище | Секреты`), §9 Решения (ссылки на ADR-NNN), §10 Качество (ссылки на NFR-NNN).

## docs/03-architecture.md (раздел «11 Риски и угрозы»)

Разделы: `## Активы`, `## Границы доверия` (Mermaid), `## Угрозы` (таблица `ID | STRIDE | Компонент | Угроза | Риск R-NNN | Контрмера | ASVS`), `## Остаточные риски`.

## docs/04-plan.md

Разделы: `## Цель итерации`, `## Задачи` (таблица `T-NNN | Название | Требования | Зависит от | Оценка, ч | Владелец`), `## Граф зависимостей` (Mermaid `graph`), `## Критический путь`, `## Риски плана`.

## tasks/T-NNN.md

Frontmatter (все поля обязательны, `null` допустим для `pr`, `finished`):
`id, status (ready|in_progress|in_review|changes_requested|done|blocked|superseded), owner, requirements: [..], depends_on: [..], branch, pr, review_rounds (int), started, finished`.
Разделы: `## Цель`, `## Критерии готовности` (чек-лист, каждый пункт проверяем командой или тестом), `## Контекст` (ссылки на SRS/ADR), `## Заметки ревью` (по раундам).

## docs/05-test-report.md

Разделы: `## Сводка` (всего/прошло/упало/пропущено, покрытие %), `## По требованиям` (таблица `FR/NFR | Тесты | Результат`), `## Дефекты` (F-NNN), `## Окружение`.

## docs/05-test-report.md (раздел «UX-аудит»)

Разделы: `## Экраны` (из `docs/ux/flows.md`), `## Нарушения` (таблица `Экран | Эвристика/WCAG 2.2 критерий | Серьёзность | UD-NNN`), `## Рекомендации`.

## docs/06-acceptance-report.md

Разделы ровно: `## Coverage`, `## System`, `## Fit`, `## Drift`, `## Decisions`. Первая строка после заголовка — вердикт `accept | accept-with-findings | reject`.

## docs/06-pipeline-metrics.md

Разделы: `## Сводка`, `## Метрики` (9 строк в порядке `retro-metrics`), `## Распределение по этапам` (Mermaid), `## Категории request-changes`, `## Тренд`, `## Предлагаемые CR на конвейер`.

## docs/07-ops.md

Разделы: `## Окружения`, `## Карта системы` (Mermaid), `## CI/CD`, `## Выкат`, `## Откат`, `## Наблюдаемость`, `## Симптомы`, `## Инцидент безопасности`, `## Доступы и контакты`, `## Регламентные работы`.

## docs/07-release-NNN.md

Разделы: `## Сводка`, `## NFR vs факт`, `## Метрика успеха`, `## Ошибки`, `## Алерты`, `## Решение`.

## docs/next-iteration.md

Разделы: `## Итог итерации`, `## Входы`, `## Решение о возврате`, `## Скоуп следующей итерации`, `## CR на конвейер`, `## Риски`, `## Решение человека`.

## docs/risks.md (ISO 31000)

Таблица `R-NNN | Риск | Вероятность (1–5) | Влияние (1–5) | Оценка | Мера | Владелец | Статус (open|mitigated|occurred|closed)`.

## docs/backlog.md, docs/tech-debt.md, docs/tech-debt.md (раздел «UI»), docs/tech-debt.md (раздел «Находки»)

Таблицы: backlog `ID | Пункт | Источник | Приоритет | Итерация`; tech-debt `TD-NNN | Что | Где (файл) | Почему отложено | Срок`; ui-debt `UD-NNN | Экран | Нарушение | Серьёзность | Срок`;
findings `F-NNN | Категория | Описание | Источник | Адресат (агент) | Статус (open|accepted|rejected|fixed)`.

## docs/decisions/ADR-NNN.md (MADR)

Frontmatter: `id, title, status (proposed|accepted|superseded by ADR-MMM|rejected), date, deciders`.
Разделы: `## Контекст и постановка`, `## Рассмотренные варианты` (таблица, ≥ 2 варианта), `## Решение`, `## Последствия`.

## docs/changes/CR-NNN.md

Frontmatter: `id, type (product|pipeline), status (proposed|approved|rejected|applied), date, target, basis`.
Разделы: `## Основание`, `## Было`, `## Станет`, `## Ожидаемый эффект`, `## Решение человека`.

## docs/ux/{research.md, flows.md, design-system.md}

research: `## Персоны`, `## Сценарии (JTBD)`, `## Инсайты`; flows: `## Экраны` (таблица `Экран | Маршрут | Истории US-NNN`), `## Потоки` (Mermaid `flowchart`);
design-system: `## Токены`, `## Компоненты`, `## Доступность (WCAG 2.2)`.
