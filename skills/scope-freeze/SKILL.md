---
name: scope-freeze
description: "Замораживает состав задач итерации: записывает в docs/04-plan.md status: frozen и sha256 списка задач, а на каждом шаге этапов 4–6 проверяет, что содержимое tasks/T-NNN.md итерации не изменилось. Используй, когда план итерации прошёл ворота этапа 3 или нужно проверить заморозку; триггеры: «заморозить план», «scope freeze», «проверить заморозку», «кто изменил задачу», «начало этапа 4». Не используй для подачи новых требований (change-request) и управления статусами задач (progress-reporting, task_status.py)."
metadata:
  version: "1.1.0"
  stage: "cross"
  agents: "orchestrator"
---

# Заморозка объёма итерации

## Когда применять
Один раз после ворот этапа 3 (план принят) — заморозка. Затем автоматически перед каждым переходом
задачи в `in_review`/`done` и перед этапами 5 и 6 — проверка. Заморожено содержимое задач (что делаем);
статусы, владельцы, ветки, PR и прогресс меняются свободно. Любое изменение содержимого — только через
`change-request`, принятый на этапе 6, или через hotfix.

## Вход
- `docs/04-plan.md` — frontmatter `iteration: N`, раздел `## Задачи` со списком `T-NNN`.
- `tasks/T-NNN.md` всех задач итерации (frontmatter `iteration: N`).
- `docs/approvals.md` — запись о принятии плана человеком.

## Выход
1. В frontmatter `docs/04-plan.md`:
   ```
   status: frozen
   frozen_at: YYYY-MM-DDTHH:MM:SSZ
   frozen_tasks: [T-001, T-002, …]
   scope_sha256: <64 hex>
   ```
2. Запись в `telemetry/events.jsonl`: `{"event":"scope_frozen","iteration":N,"sha256":"…","tasks":K}`.
3. При проверке: exit 0 и строка `OK`, либо exit 1 и список `tasks/T-NNN.md:line: раздел «…» изменён` /
   `задача добавлена` / `задача удалена`.

## Как считается хэш
Для каждой задачи из `frozen_tasks` (в порядке сортировки по ID) берётся нормализованный текст:
- frontmatter без полей `status, progress, review_rounds, owner, branch, pr, started, finished, updated`;
- тело без разделов `## Questions` и `## Status` (и их содержимого до следующего `## `);
- CRLF → LF, хвостовые пробелы убраны, пустые строки в конце отброшены.
Хэш = sha256 от конкатенации `<<T-NNN>>\n<нормализованный текст>\n` по всем задачам.
Задачи с полем `hotfix: CR-NNN` во frontmatter в хэш не входят (см. `change-request`).

## Шаги
1. Убедись, что в `docs/approvals.md` есть запись о принятии плана итерации N. Без неё заморозка запрещена.
2. Запусти `python3 ${CLAUDE_PLUGIN_ROOT}/skills/scope-freeze/scripts/freeze.py docs/04-plan.md tasks/`.
   Скрипт сверяет список `## Задачи` плана с файлами `tasks/T-*.md` итерации, пишет `status: frozen`,
   `frozen_tasks`, `scope_sha256`, `frozen_at` и событие телеметрии. Расхождение списка → exit 1, ничего не пишется.
3. Запусти `python3 scripts/validate_artifact.py docs/04-plan.md`. Без exit 0 план дальше не передаётся.
4. Обнови `docs/pipeline-state.yaml`: `stage: 4`, `scope_frozen: true`.
5. Добавь в хук `.claude/hooks/` (PreToolUse на запись в `tasks/` или перед `task_status.py … in_review|done`)
   вызов `python3 ${CLAUDE_PLUGIN_ROOT}/skills/scope-freeze/scripts/freeze_check.py docs/04-plan.md tasks/`.
6. При exit 1 проверки: задачу, чьё содержимое изменилось, верни к зафиксированному тексту (`git checkout`
   файла) и заведи `change-request` с описанием желаемого изменения. Сам оркестратор не решает, принять ли изменение.
7. Повторная заморозка в той же итерации разрешена только после `accepted` CR на этапе 6 или hotfix:
   `freeze.py --refreeze --reason CR-NNN` пишет новый хэш и событие `scope_refrozen` с причиной.

## Запрещено
- Заморозка без записи в `docs/approvals.md`.
- Ручная правка `scope_sha256` или `frozen_tasks`.
- Изменение полей `requirements`, `depends_on`, `screens`, `estimate`, разделов `## Goal`, `## Acceptance`
  и любых других содержательных разделов задачи после заморозки без принятого CR.
- Добавление/удаление задач итерации после заморозки (кроме задач с `hotfix:`).
- Обход проверки флагом или удалением хука.

## Разрешено
- Менять `status, progress, review_rounds, owner, branch, pr, started, finished, updated`.
- Писать в `## Questions` и `## Status` задачи.
- Задачи следующей итерации (`iteration: N+1`) создавать и править свободно — они не в хэше.

## Желательно
- Хранить в `docs/04-plan.md` раздел `## История заморозок` с датами, хэшами и причинами перезаморозки.

## Так / не так
Так: имплементер понял, что критерий приёмки T-012 неполный → пишет вопрос в `## Questions` задачи и
подаёт `CR-009`; продолжает делать по текущему критерию. `freeze_check.py` → exit 0.

Не так: имплементер «уточняет» `## Acceptance` в T-012 прямо в ветке и переводит задачу в `in_review`.
`freeze_check.py` → `tasks/T-012.md:18: раздел «## Acceptance» изменён`, exit 1, хук блокирует переход.

## Ворота
- `docs/04-plan.md`: `status: frozen`, `scope_sha256` присутствует, `frozen_tasks` = список задач итерации.
- `freeze_check.py` → exit 0 перед каждым переходом задачи в `in_review`/`done` и перед этапами 5, 6.
- `validate_artifact.py docs/04-plan.md` → exit 0.
- Событие `scope_frozen` в `telemetry/events.jsonl`.

## Ссылки
- `references/normalization.md` — точные правила нормализации текста задачи и список изменяемых полей.
