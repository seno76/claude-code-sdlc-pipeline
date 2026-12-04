---
name: scope-cut
description: "Выносит всё, что не Must, в docs/backlog.md с причиной и условием возврата, оставляя в scope MVP только Must-требования и их истории. Используй, когда в конце этапа 1 SRS прошёл requirements-lint и trace_check, а также при решении NARROW на этапе 0 и любом CR, сокращающем объём; триггеры: «сузить scope», «что в MVP», «backlog», «вырезаем». Не используй для технического долга и UI-долга (docs/tech-debt.md, раздел «UI») и запросов на изменение (change-request)."
metadata:
  version: "1.1.0"
  stage: "1"
  agents: "analyst"
---

# Сужение объёма MVP

Оставляет в MVP только Must, всё остальное явно выносит в backlog. Результат — `docs/backlog.md`, где у каждой строки есть причина выреза и условие возврата.

## Когда применять

Пятый, завершающий шаг этапа 1 перед передачей architect. Без явного выреза Should/Could незаметно становятся Must на этапе 4 и интервал Estimate ломается. Backlog — не «корзина»: каждая строка имеет причину выреза и условие возврата.

## Вход

- docs/02-requirements.md (приоритеты MoSCoW).
- docs/02-stories/US-NNN.md (priority во frontmatter).
- docs/02-traceability.csv.
- docs/00-intake.md: Decision (список вырезанного при NARROW), Estimate (интервал — проверка, что Must помещается).
- Существующий docs/backlog.md — дополнять.
- assets/backlog.md (из этого скилла).

## Выход

1. docs/backlog.md по assets/backlog.md:

```
| ID | Что | Тип | Источник | Причина выреза | Условие возврата | Оценка (T-shirt) | Статус |
| B-001 | FR-004 История смен 365 дней | FR | docs/02-requirements.md | Should: обходной путь — скриншоты; не влияет на North Star | ≥20 активных кафе ИЛИ запрос ≥3 пользователей | M | backlog |
```

- ID `B-\d{3}`, уникальные, не переиспользуются.
- Тип: `FR | NFR | US | модуль | идея`.
- Причина — через MoSCoW-правило или решение (Decision NARROW, CR-NNN), не «потом».
- Условие возврата — измеримое событие или метрика.
- Статус: `backlog | scheduled | returned | dropped`.

2. docs/02-requirements.md: приоритеты не меняются; у требований Should/Could в столбце Обоснование дописывается `→ B-NNN`. Won't уже имеет раздел 8.
3. docs/02-stories/US-NNN.md с priority Should → `status: superseded` с ссылкой на B-NNN в «Вне истории» (файл не удаляется).
4. docs/02-traceability.csv — строки остаются; задачи для них на этапе 4 не создаются (next_task.py фильтрует по приоритету Must в SRS).

## Шаги

1. Выпиши все требования с приоритетом Should и Could из SRS, все истории с priority Should, все модули из Estimate intake, не покрытые Must-требованиями, и всё вырезанное в Decision NARROW.
2. Для каждого создай строку в docs/backlog.md: причина через references/cut-rules.md, условие возврата, T-shirt из effort-estimate/references/tshirt-scale.md.
3. Проверь Must: сумма Must-требований должна помещаться в интервал Estimate (сравни число Must-FR и их модули с таблицей Estimate). Если нет — предложи человеку кандидатов на понижение до Should (список с обоснованием), не понижай сам: изменение приоритета Must — решение человека, фиксируется в docs/approvals.md.
4. Проверь обратное: в backlog не должно быть ничего, без чего North Star не измерить. Если попало — это ошибка приоритизации, верни в requirements-elicitation.
5. Проставь `→ B-NNN` в Обоснование Should/Could требований SRS; обнови истории Should (`status: superseded`).
6. Запусти `python3 ${CLAUDE_PLUGIN_ROOT}/skills/requirements-lint/scripts/requirements_lint.py docs/02-requirements.md`, `python3 ${CLAUDE_PLUGIN_ROOT}/skills/traceability-matrix/scripts/trace_check.py docs/02-requirements.md docs/02-traceability.csv docs/02-stories`, `python3 scripts/validate_artifact.py docs/backlog.md`.
7. Запиши в docs/pipeline-state.yaml: `stage: 2`, `current_tasks: []`; добавь строку в раздел 9 SRS (версия 1.0, «scope зафиксирован»).

## Запрещено

- Менять приоритет Must без решения человека.
- Удалять требования, истории или строки трассировки — только статусы и ссылки.
- Причина «нет времени», «потом», «не критично» без ссылки на правило MoSCoW или решение.
- Оставлять в MVP Should-требования «потому что маленькие» — маленькое Should всё равно не Must.
- Переносить в backlog технический долг (это docs/tech-debt.md на этапе 4–5).

## Разрешено

- Backlog-строки типа «идея» без требования — для того, что человек упомянул, но не вошло даже в Could.
- Группировать несколько Could одной подработы в одну строку B-NNN с перечислением ID.

## Желательно

- Для каждой строки — оценка влияния на North Star («не влияет» / «+N% предположительно»).
- Сортировать backlog по условию возврата: сначала то, что вернётся при первой же метрике.

## Так / не так

Так:
| B-002 | FR-004 история смен ≥365 дней + US-002 | FR, US | docs/02-requirements.md | Should по moscow-rules: обходной путь — экспорт за 30 дней (FR-006 Must); North Star не зависит | ≥3 запроса от активных кафе за 4 недели после запуска | M | backlog |

Не так:
| B-002 | История | | | потом сделаем | | | |

## Ворота

- Все Should/Could/Won't из SRS и вырезанное из Decision имеют строку в docs/backlog.md с причиной и условием возврата.
- В SRS у каждого Should/Could — ссылка `→ B-NNN`.
- Число Must помещается в интервал Estimate или список кандидатов на понижение передан человеку.
- `requirements_lint.py`, `trace_check.py`, `validate_artifact.py docs/backlog.md` — exit 0.
- `pipeline-state.yaml.stage = 2`.
- Генератор не оценивает себя: решение о понижении Must — только человек; architect на этапе 2–3 может вернуть CR, но не меняет backlog сам.

## Ссылки

- references/cut-rules.md — правила формулировки причины и условия возврата.
- assets/backlog.md — шаблон backlog.
