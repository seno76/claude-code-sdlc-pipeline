---
name: requirements-lint
description: "Проверяет SRS docs/02-requirements.md детерминированно скриптом: уникальность FR-NNN/NFR-NNN, обязательные атрибуты, приоритет MoSCoW, слова неоднозначности без числа, отсутствие TBD. Используй, когда SRS изменился и его передают дальше — после requirements-elicitation, nfr-catalog, любого CR; триггеры: «проверь требования», «lint SRS», «ворота этапа 1». Не используй для оценки смысла требований (reviewer по 29148-checklist) и проверки покрытия историями (traceability-matrix)."
metadata:
  version: "1.1.0"
  stage: "1"
  agents: "analyst"
---

# Проверка SRS скриптом

Ловит механические дефекты требований, которые пропускают при чтении. Результат — вывод скрипта с exit 0 перед передачей `docs/02-requirements.md` дальше.

## Когда применять

Любой раз, когда docs/02-requirements.md изменился. Скрипт ловит то, что люди и агенты пропускают при чтении: дубликат ID, «быстро» без числа, пустую колонку верификации. Он не оценивает смысл — это делает reviewer.

## Вход

- docs/02-requirements.md.
- scripts/requirements_lint.py (из этого скилла).

## Выход

- Вывод скрипта в формате `file:line: message`; exit 0 / 1.
- При ошибках — исправленный docs/02-requirements.md и запись в разделе 9 «История изменений» SRS.
- Результат прогона (дата, exit, число замечаний) — строка в docs/tech-debt.md (раздел «Находки»):
  `| <дата> | requirements-lint | docs/02-requirements.md | exit <0|1>, <N> ошибок | analyst |`

## Шаги

1. Запусти `python3 ${CLAUDE_PLUGIN_ROOT}/skills/requirements-lint/scripts/requirements_lint.py docs/02-requirements.md`.
2. Для каждой строки вывода исправь требование по правилам ниже, не меняя ID:
   - дубликат ID → новый свободный ID для второго вхождения, обнови ссылки в US и traceability;
   - отсутствует атрибут → заполнить из источника (intake, человек); если данных нет — требование в Assumptions, не `TBD`;
   - приоритет не из MoSCoW → привести к Must/Should/Could/Won't по moscow-rules.md;
   - слово неоднозначности → заменить числом с единицей и условием или удалить слово;
   - `TBD`/`TODO`/`???` → заполнить или перенести в Assumptions (A-NN) с владельцем и сроком.
3. Повтори запуск до exit 0.
4. Запусти `python3 scripts/validate_artifact.py docs/02-requirements.md`.
5. Запиши строку в docs/tech-debt.md (раздел «Находки») и версию в раздел 9 SRS.

## Запрещено

- Подавлять замечание изменением скрипта или добавлением числа без смысла («быстро (1)»).
- Удалять требование, чтобы пройти lint — только Won't с причиной или перенос в backlog.
- Передавать SRS дальше с exit 1.

## Разрешено

- Слово из списка неоднозначности в строке, где есть число с единицей (lint это пропускает): «ответ быстро — не более 1 с (p95)» допустим, но лучше убрать «быстро».
- Запускать lint на черновике многократно.

## Желательно

- Запускать lint как pre-commit hook для docs/02-requirements.md (.claude/hooks/).

## Так / не так

Так (вывод и исправление):
```
docs/02-requirements.md:41: FR-007: слово неоднозначности «быстро» без числа в строке
→ FR-007 | Система должна показывать список смен не более чем за 2 с (p95) при 365 записях
```

Не так:
```
→ FR-007 | Система должна быстро (2) показывать список смен
```

## Ворота

- `requirements_lint.py docs/02-requirements.md` — exit 0.
- `scripts/validate_artifact.py docs/02-requirements.md` — exit 0.
- Запись в docs/tech-debt.md (раздел «Находки») о прогоне.
- Генератор не оценивает себя: lint — машинная проверка формы; смысл проверяет reviewer по requirements-elicitation/references/29148-checklist.md.

## Ссылки

- scripts/requirements_lint.py — проверки и список стоп-слов.
- assets/02-requirements-good.md, assets/02-requirements-bad.md — тестовые примеры.
