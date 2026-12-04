---
name: artifact-contract
description: "Проверяет, что межэтапный артефакт — любой docs/*.md, tasks/T-NNN.md или docs/pipeline-state.yaml — соответствует схеме из references/schemas.md и проходит scripts/validate_artifact.py до передачи следующему агенту. Используй, когда создаёшь, меняешь или принимаешь такой артефакт; триггеры: «передаю артефакт», «готов документ», «обнови pipeline-state», «какие поля обязательны», любой запуск validate_artifact. Не используй для стиля текста (doc-style), формата записки передачи (handoff-note) и содержания ADR (decision-log)."
metadata:
  version: "1.1.0"
  stage: "cross"
  agents: "orchestrator, analyst, architect, implementer, reviewer, qa, acceptance, ops"
---

# Контракт артефактов

Скилл связывает агентов разных этапов предсказуемой структурой файлов. Результат — артефакт, который проходит `validate_artifact.py` и читается следующим агентом без догадок.

## Когда применять
При каждой записи или чтении файла из `docs/`, `tasks/`, `docs/pipeline-state.yaml`. Агенты разных этапов не
видят контекст друг друга — единственное, что их связывает, это файлы с предсказуемой структурой. Артефакт,
не прошедший `scripts/validate_artifact.py`, для следующего агента не существует.

## Вход
- Файл, который создаётся или принимается.
- `references/schemas.md` — схема этого файла (обязательные заголовки, поля frontmatter, формат ID).
- `scripts/validate_artifact.py` (корень репозитория) — проверка схем; `templates/*.md` — заготовки.

## Выход
Файл, удовлетворяющий схеме, и строка в `telemetry/events.jsonl` (пишет хук), подтверждающая `validate_artifact.py → exit 0`.
Для `docs/pipeline-state.yaml` — ровно поля `stage, iteration, waiting_for, current_tasks, started, updated` (+ допустимые из схемы).

## Шаги
1. Перед созданием файла открой его схему в `references/schemas.md` (раздел по пути файла). Нет схемы → артефакт не межэтапный:
   либо он принадлежит `spikes/`, либо нужен CR на `artifact-contract` с новой схемой.
2. Начни с шаблона `templates/<имя>.md` (корень). Не удаляй обязательные разделы, даже пустые: пустой раздел заполняется `—` и причиной.
3. ID по форматам: `FR-NNN`, `NFR-NNN`, `US-NNN`, `T-NNN`, `ADR-NNN`, `CR-NNN`, `R-NNN`, `F-NNN`, `TD-NNN` — три цифры, сквозная нумерация,
   следующий номер = максимальный существующий + 1 (`ls docs/decisions | sort | tail -1`).
4. Перед передачей: `python3 scripts/validate_artifact.py <файл> [<файл>…]`. Исправь всё до `exit 0`. Проверку делает автор, вердикт
   выносит скрипт, а не автор («генератор не оценивает себя»).
5. Принимая артефакт от предыдущего агента, повтори шаг 4 сам. `exit 1` → не читай содержимое дальше, верни через `handoff-note` с выводом скрипта.
6. Обновляя `docs/pipeline-state.yaml`: меняй только свои поля (`stage` — только `orchestrator`; `current_tasks` — `orchestrator`/`implementer`;
   `waiting_for` — любой через `escalation`); `updated` ставится всегда; `validate_artifact.py docs/pipeline-state.yaml`.

## Запрещено
- Передавать или принимать артефакт без `validate_artifact.py → exit 0`.
- Переименовывать обязательные заголовки, менять порядок разделов, «сокращать» frontmatter.
- Придумывать поля в `pipeline-state.yaml` вне схемы; писать в него прозу.
- Ссылаться на ID, которого нет в файловой системе (`T-042` без `tasks/T-042.md`).
- Хранить межэтапные данные в чате, в комментариях кода или в `spikes/` вместо `docs/`.

## Разрешено
- Добавлять необязательные разделы после обязательных (с префиксом `## Дополнительно:`).
- Писать `—` в обязательном поле с пометкой причины («— нет данных: SRS не задаёт»).

## Желательно
- Ссылки между артефактами как относительные пути с якорями (`docs/02-requirements.md#fr-012`).

## Так / не так
Так (`tasks/T-014.md`):
```yaml
---
id: T-014
status: in_review
owner: implementer
requirements: [FR-001, NFR-001]
depends_on: [T-010]
branch: feat/T-014
pr: 37
review_rounds: 1
started: 2026-10-21T10:00:00Z
finished: null
---
```
Не так: `# Задача 14: логин` с текстом «зависит от задачи про БД, PR почти готов» — нет frontmatter, ID не формата, зависимость не по ID.

## Ворота
- `validate_artifact.py` → exit 0 для каждого переданного/принятого файла.
- Все ID в файле существуют; номер нового ID = max + 1.
- `pipeline-state.yaml` содержит только поля схемы, `updated` обновлён.

## Ссылки
- `references/schemas.md` — схемы всех артефактов и `pipeline-state.yaml`.
- `assets/pipeline-state.yaml` — пример корректного состояния.
