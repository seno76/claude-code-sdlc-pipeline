---
name: traceability-audit
description: "Проверяет по docs/02-traceability.csv, что каждое требование из docs/02-requirements.md доведено до задачи и теста: находит требования без task_id, без test_id и тесты без требования. Используй, когда начинается этап 6 (приёмка); триггеры: «аудит трассировки», «покрытие требований», «есть ли требования без тестов», «старт этапа 6». Не используй для написания тестов (system-test), поиска лишних функций в коде (scope-drift-check) и оценки качества самих требований (requirements-lint)."
metadata:
  version: "1.1.0"
  stage: "6"
  agents: "acceptance"
---

# Аудит трассировки требований

## Когда применять
Первый шаг этапа 6, до системных тестов: если требование не привязано к задаче и тесту, системный тест по нему
тоже не напишут. Результат — раздел `## Coverage` в `docs/06-acceptance-report.md` и список пробелов для `qa`
и `implementer`. Матрица трассировки ведётся по ISO/IEC/IEEE 29148 (двунаправленная: требование ↔ реализация ↔ проверка).

## Вход
- `docs/02-requirements.md` — SRS; требования в таблицах с ID `FR-NNN` / `NFR-NNN` и приоритетом (Must/Should/Could).
- `docs/02-traceability.csv` — колонки `req_id,story_id,task_id,test_id,module`; одна строка на связь.
- `tasks/T-NNN.md` — для проверки, что `task_id` из CSV существует и имеет статус `done`.
- `tests/` — для проверки, что `test_id` реально встречается в коде тестов.

## Выход
Раздел `## Coverage` в `docs/06-acceptance-report.md` (по `../system-test/assets/06-acceptance-report.md`):
1. Таблица `req_id | Приоритет | story_id | task_id | test_id | Статус задачи | Пробел`, по одной строке на требование из SRS.
2. Таблица `## Тесты без требования`: `test_id | Файл | Действие (привязать к FR / удалить / ADR)`.
3. Итог: `Must без test_id: N`, `Should без test_id: N`, `Требований всего: N`, `Покрытие тестами: N %`.
4. Для каждого пробела — запись в `docs/tech-debt.md (раздел «Находки»)` с адресатом (`qa` для test_id, `orchestrator` для task_id).

## Шаги
1. Запусти `python3 ${CLAUDE_PLUGIN_ROOT}/skills/traceability-audit/scripts/trace_audit.py docs/02-traceability.csv docs/02-requirements.md --iteration N`,
   где N — принимаемая итерация (столбец «Итерация» SRS; «—» не входит ни в одну). Без `--iteration` проверяются все требования SRS.
   Скрипт печатает таблицу пробелов и завершается `exit 1`, если есть требование с приоритетом Must без `test_id`.
   Тесты скрипта: `python3 ${CLAUDE_PLUGIN_ROOT}/skills/traceability-audit/scripts/test_trace_audit.py`.
2. Для каждого `task_id` из CSV открой `tasks/T-NNN.md` и проверь `status`. Задача не `done` → требование не считается
   реализованным, даже если `test_id` указан.
3. Для каждого `test_id` найди его в `tests/` (`grep -r "<test_id>" tests/`). Не найден → пробел «test_id фиктивный».
4. Перенеси вывод скрипта в `## Coverage` отчёта. Не редактируй CSV сам: исправления трассировки делают авторы
   задач, иначе генератор оценивает себя.
4а. Истории: история закрыта, когда каждый её бизнес-сценарий перечислен в «Закрывает: US-NNN сц. …» хотя бы одной задачи `done` и у этого сценария есть тест (test-audit). Таблица `US-ID | EP-ID | Сценарии | Закрыты задачами | Без теста | Итог` идёт в `## Coverage`; незакрытый сценарий Must-истории — пробел, как Must без `test_id`.
5. Запиши пробелы в `docs/tech-debt.md (раздел «Находки»)`: `F-NNN | traceability | FR-012 без test_id | адресат: qa`.
6. Запусти `python3 scripts/validate_artifact.py docs/06-acceptance-report.md`. Без exit 0 артефакт дальше не передаётся.

## Запрещено
- Править `docs/02-traceability.csv` или добавлять `test_id` «по памяти» — только по реальному файлу теста.
- Считать покрытым требование, у которого `test_id` указан, но задача не в статусе `done`.
- Переходить к `system-test`, пока скрипт даёт `exit 1` (Must без тестов).
- Удалять «лишние» тесты — только фиксировать как пробел или передавать в `scope-drift-check`.

## Разрешено
- Помечать требования Could без теста как «принято без проверки» с явной записью в `## Decisions` отчёта.
- Группировать несколько `test_id` на одно требование через `;` в CSV (скрипт это понимает).

## Желательно
- Указывать для каждого пробела, на каком этапе он возник (задача не создана / тест не написан / CSV не обновлён).

## Так / не так
Так:
`| FR-007 | Must | US-003 | T-014 | test_auth_login_ok;test_auth_login_fail | done | — |`

Не так:
`| FR-007 | Must | US-003 | T-014 | — | in_review | «тесты есть в PR, допишем позже» |`
(Must без test_id, задача не done; комментарий вместо findings).

## Ворота
- `trace_audit.py` → exit 0 (ни одного Must без `test_id`).
- Все `task_id` из CSV существуют в `tasks/` и `done`.
- Все `test_id` найдены в `tests/`.
- Каждая Must-история закрыта: все её сценарии покрыты тестами задач `done`.
- Каждый пробел зафиксирован в `docs/tech-debt.md (раздел «Находки»)` с адресатом.
- `validate_artifact.py docs/06-acceptance-report.md` → exit 0.

## Ссылки
- `assets/02-traceability.good.csv`, `assets/02-requirements.sample.md` — пример входа для скрипта.
