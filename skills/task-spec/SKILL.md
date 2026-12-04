---
name: task-spec
description: "Проверяет Definition of Ready задачи tasks/T-NNN.md: валидный frontmatter, все разделы, непустые requirements, «Не входит» и «Файлы», Gherkin-приёмка, связь эпик → история → задача. Используй, когда задача написана или изменена и её переводят в status ready или передают implementer; триггеры: «задача готова?», «DoR», «проверь T-NNN», «перевести в ready». Не используй для нарезки задач (task-decomposition), графа зависимостей (dependency-graph) и ревью кода (code-review)."
metadata:
  version: "1.2.0"
  stage: "3"
  agents: "architect, orchestrator"
---

# Definition of Ready для задачи

## Когда применять
Перед каждым переводом задачи в `ready`: после `task-decomposition`, после правок по Questions, после CR.
Оркестратор запускает проверку перед выдачей задачи implementer-у (`scripts/next_task.py` берёт только `ready`).
Автор задачи не переводит её в `ready` сам — переводит оркестратор после exit 0.

## Вход
- `tasks/T-NNN.md` (один файл или каталог `tasks/`).
- `docs/02-requirements.md` — для проверки существования FR/NFR-ID (если файл есть).
- `../task-decomposition/assets/T-NNN.md` — эталон структуры (в `../task-decomposition/assets/`).

## Выход
- Вывод `scripts/check_task.py`: список `file:line: message`, exit 0/1.
- При exit 0 — оркестратор меняет `status` на `ready`, запись в `docs/pipeline-state.yaml.current_tasks`.
- При exit 1 — задача остаётся в текущем статусе, список проблем — в `## Questions` задачи или сразу исправляется автором.

## Definition of Ready (проверяется скриптом)
1. Frontmatter между `---`, все 12 ключей (плюс необязательные для скрипта `story`, `epic` — см. п. 13): `id, status, owner, requirements, depends_on, branch, pr, review_rounds, started, finished, estimate_h, progress`.
2. `id` = `T-NNN` и совпадает с именем файла и заголовком `# T-NNN:`.
3. `status` ∈ {ready, in_progress, in_review, changes_requested, done, blocked, superseded}.
4. `owner` ∈ {orchestrator, analyst, architect, implementer, reviewer, qa, acceptance, ops}.
5. `requirements` — непустой список ID вида `FR-NNN`/`NFR-NNN`; при наличии SRS — каждый ID в нём существует.
6. `depends_on` — список `T-NNN` (может быть пустым); `T-000` не зависит ни от кого.
7. `estimate_h` — число 0 < h ≤ 8. `review_rounds` — целое 0–3. `progress` — целое 0–100 (меняется только через `scripts/task_status.py`).
8. Разделы в порядке: Цель, Контракт, Файлы, Приёмка, Не входит, Зависит от, Questions, MCP-инструменты.
9. `## Файлы` — ≥ 1 строка-пункт с путём (содержит `/` или `.`).
10. `## Не входит` — ≥ 1 непустой пункт.
11. `## Приёмка` — содержит блок ```` ```gherkin ```` или строки с ключевыми словами `Сценарий`/`Scenario`, `Дано`/`Given`, `Когда`/`When`, `Тогда`/`Then` — минимум один полный сценарий.
12. `## Цель` — ≥ 1 ссылка на FR/NFR-ID.
13. Эпик → история → задача: `story: US-NNN`, `epic: EP-NN` (эпик истории) и в «Приёмке» строка `Закрывает: US-NNN сц. N, M` с номерами, которые есть в истории. Для новых задач нарушение — ошибка, для задач, написанных до этого правила (номер ≤ `LEGACY_LAST` в `check_task.py`), — предупреждение (exit не меняется). `estimate_h` > 1,5 у новой задачи — предупреждение «дроби историю».

## Шаги
1. Запусти `python3 ${CLAUDE_PLUGIN_ROOT}/skills/task-spec/scripts/check_task.py tasks/T-NNN.md` (или `tasks/` для всех).
2. Каждую строку вывода исправь в задаче. Не меняй скрипт и не добавляй «заглушки» ради прохождения (пункт «—» в «Не входит» скрипт отклонит).
3. Если `requirements` ссылается на несуществующий ID — проверь SRS; если требование нужно — CR аналитику, задача `blocked` до его появления.
4. Повтори до exit 0. Запусти `python3 scripts/validate_artifact.py tasks/T-NNN.md`.
5. Передай оркестратору: он выставляет `status: ready`.

## Запрещено
- Задача с UI без списка используемых компонентов `CMP-NN` в разделе контекста или со ссылкой на компонент вне каталога `docs/ux/components.md`.
- Переводить в `ready` при exit 1 или без запуска.
- «Не входит: —», «Файлы: internal/» (каталог вместо файла), приёмка без Gherkin.
- Новая задача без истории: «техническая» задача тоже ставит `story:` той истории, которой служит.
- Менять `estimate_h` > 8 на 8 без нарезки — это обход, не исправление.
- Автору задачи самому ставить `ready`.

## Разрешено
- Статус `blocked` с заполненным `## Questions` вместо `ready`, если DoR не достигается по внешней причине.
- Для T-000 и T-001 — `requirements` на NFR сопровождаемости/надёжности вместо FR.

## Желательно
- Указывать в `## Файлы` действие в скобках: (создать)/(изменить)/(удалить).
- Для каждого сценария приёмки — имя будущего теста.

## Так / не так
Так: см. `../task-decomposition/assets/T-NNN.md` — exit 0.
Не так: `assets/bad-T-NNN.md` — exit 1 (пустые requirements, «Не входит: —», каталог в Файлах, приёмка без Gherkin, estimate 24).

## Ворота
- Задача с UI перечисляет компоненты `CMP-NN`; `python3 ${CLAUDE_PLUGIN_ROOT}/skills/design-system/scripts/check_components.py --require-accepted --task tasks/T-NNN.md` → exit 0 — все они приняты человеком.
- `check_task.py` → exit 0.
- `validate_artifact.py` → exit 0.
- Оркестратор выставил `ready` и записал задачу в `docs/pipeline-state.yaml`.

## Ссылки
- `scripts/check_task.py` — проверка DoR.
- `assets/bad-T-NNN.md` — пример, который должен падать.
- `../task-decomposition/assets/T-NNN.md` — эталон.
