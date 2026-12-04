---
name: traceability-matrix
description: "Строит и проверяет матрицу трассировки docs/02-traceability.csv (req_id, story_id, task_id, test_id, module): каждое FR/NFR из SRS имеет хотя бы одну историю, позже матрицу дополняют задачи (этап 4) и тесты (этап 5). Используй, когда написаны истории docs/02-stories/US-NNN.md; триггеры: «трассировка», «покрытие требований», «traceability», «какие требования без историй/тестов». Не используй для написания историй (user-stories), тестов (tdd-cycle) и аудита покрытия на приёмке (traceability-audit)."
metadata:
  version: "1.1.0"
  stage: "1"
  agents: "analyst"
---

# Матрица трассировки требований

Строит и поддерживает `docs/02-traceability.csv`, связывающий требование, историю, задачу, тест и модуль; результат — матрица, по которой видно непокрытые требования и лишние задачи.

## Когда применять

Четвёртый шаг этапа 1 и живой артефакт до конца проекта. Матрица отвечает на два вопроса: «есть ли требование, которое никто не реализует/не проверяет» и «есть ли задача/тест, не привязанный ни к какому требованию» (второе — признак раздувания scope).

## Вход

- docs/02-requirements.md (все ID FR-NNN/NFR-NNN).
- docs/02-stories/US-NNN.md (frontmatter `requirements: [...]`).
- Существующий docs/02-traceability.csv, если есть — дополнять, не пересоздавать (столбцы task_id/test_id заполняют другие этапы).

## Выход

docs/02-traceability.csv, строго:

```
req_id,story_id,task_id,test_id,module
FR-001,US-001,,,
FR-003,US-001,,,
FR-003,US-002,,,
NFR-002,,,,
```

Правила:
- Заголовок — ровно эти 5 колонок, в этом порядке, без пробелов.
- Одна строка = одна связь требование↔история. Требование с двумя историями — две строки.
- Пустые ячейки — пусто (не `—`, не `N/A`).
- Требование с приоритетом Won't или текстом «не применимо» может иметь строку с пустым story_id — trace_check.py не считает это ошибкой.
- task_id (T-NNN) и test_id заполняются на этапах 4–5 тем, кто создаёт задачу/тест; module — architect на этапе 3 (имя модуля из arc42).
- Кодировка UTF-8, перевод строки `\n`, без BOM.

## Шаги

1. Собери ID всех требований из docs/02-requirements.md (строки таблиц, начинающиеся с `| FR-` / `| NFR-`), их приоритет и признак «не применимо».
2. Из каждого docs/02-stories/US-NNN.md прочитай frontmatter `requirements` — это пары (req_id, story_id).
3. Если docs/02-traceability.csv существует — загрузи; добавь отсутствующие пары, не трогая строки с заполненными task_id/test_id. Если нет — создай с заголовком.
4. Для требований без ни одной истории: Must/Should → добавь строку с пустым story_id (чтобы было видно) и верни работу user-stories; Could → проверь, что требование перенесено в backlog (scope-cut); Won't / «не применимо» → строка с пустым story_id, это норма.
5. Запусти `python3 ${CLAUDE_PLUGIN_ROOT}/skills/traceability-matrix/scripts/trace_check.py docs/02-requirements.md docs/02-traceability.csv`. Исправь: непокрытые Must/Should — через user-stories; ссылки на несуществующие ID — опечатки в frontmatter историй.
6. Запусти `python3 scripts/validate_artifact.py docs/02-traceability.csv`.
7. Обнови docs/pipeline-state.yaml: `current_tasks: [scope-cut]`.

## Запрещено

- Привязывать историю к требованию «для покрытия», если её сценарии не проверяют это требование.
- Удалять строки с заполненными task_id/test_id — только добавлять status через docs/changes/CR-NNN.md.
- Менять порядок или имена колонок.
- Писать в task_id/test_id на этапе 1.

## Разрешено

- Несколько строк на одно требование.
- Комментарии — нет (CSV). Пояснения — в docs/tech-debt.md (раздел «Находки»).

## Желательно

- Запускать trace_check.py на каждом этапе: этап 4 — все Must имеют task_id; этап 5 — все Must имеют test_id (скрипт печатает сводку по столбцам).
- Сортировать строки по req_id для читаемого diff.

## Так / не так

Так:
```
req_id,story_id,task_id,test_id,module
FR-001,US-001,,,
FR-002,US-001,,,
FR-003,US-001,,,
FR-003,US-003,,,
FR-005,US-002,,,
NFR-002,,,,
```
(FR-003 покрыт двумя историями; NFR-002 — Won't, строка без истории)

Не так:
```
req; story; task
FR-1; US-1, US-2; —
FR-003 (важно!); ; TODO
```

## Ворота

- `trace_check.py` — exit 0: каждый FR/NFR с приоритетом Must/Should/Could имеет ≥1 строку с story_id; все req_id и story_id существуют.
- Заголовок CSV ровно `req_id,story_id,task_id,test_id,module`.
- `scripts/validate_artifact.py docs/02-traceability.csv` — exit 0.
- Генератор не оценивает себя: соответствие сценариев истории требованию проверяет reviewer.

## Ссылки

- scripts/trace_check.py — проверка покрытия.
- assets/ — тестовые примеры (SRS + CSV хороший/плохой).
