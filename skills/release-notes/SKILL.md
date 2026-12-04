---
name: release-notes
description: "Собирает CHANGELOG.md по Keep a Changelog из git log в формате Conventional Commits, группируя изменения по требованиям FR/NFR-ID и задачам T-NNN. Используй, когда приёмка завершена и готовится релиз; триггеры: «release notes», «changelog», «что вошло в релиз», «опиши изменения версии». Не используй для написания сообщений коммитов (git-flow), ADR (decision-log) и отчёта о приёмке."
metadata:
  version: "1.1.0"
  stage: "6"
  agents: "acceptance"
---

# Release notes (CHANGELOG)

## Когда применять
Последний шаг этапа 6 перед передачей `ops`. Changelog пишется для человека, который принимает решение о
деплое на prod-воротах: он должен увидеть, какие требования закрыты, а не какие файлы тронуты.
Формат — Keep a Changelog (`Added / Changed / Fixed / Removed / Security`), источник — коммиты
по Conventional Commits (`type(scope): subject`, футер `Refs: T-NNN FR-NNN`).

## Вход
- `git log <prev_tag>..HEAD` — коммиты с прошлого релизного тега (`vX.Y.Z`).
- `tasks/T-NNN.md` — поле `requirements` для сопоставления задач и FR/NFR, если футер коммита пуст.
- `docs/02-requirements.md` — формулировки требований для человекочитаемых строк.
- `docs/06-acceptance-report.md` — раздел `## Decisions`: что принято с оговорками (идёт в `### Known issues`).
- `CHANGELOG.md` — существующий файл (фрагмент вставляется после `## [Unreleased]`).

## Выход
Фрагмент в `CHANGELOG.md`:
```
## [X.Y.Z] - YYYY-MM-DD
### Added
- FR-007 Вход по email и паролю (T-014, T-015) — abc1234, def5678
### Fixed
- FR-012 Фильтр счетов по статусу не сбрасывался (T-021) — 0a1b2c3
### Security
- NFR-009 Ограничение попыток входа (T-030) — ...
### Known issues
- FR-003 принято без теста (acceptance-report Decisions №1)
```
Версия по SemVer: `feat` → minor, `fix` → patch, `BREAKING CHANGE` / `!` → major.
Коммиты без `Refs:` и без сопоставимой задачи — отдельная секция `### Без требования` (это вход для `scope-drift-check`
и `retro-metrics`, а не финальный текст: секция должна быть пустой до публикации).

## Шаги
1. Определи предыдущий тег: `git describe --tags --abbrev=0`. Нет тега — берётся весь лог, версия `0.1.0`.
2. Запусти `python3 ${CLAUDE_PLUGIN_ROOT}/skills/release-notes/scripts/changelog.py --since <tag> --version X.Y.Z > /tmp/fragment.md`.
   Скрипт читает `git log`, группирует по типу и `Refs:`, подставляет формулировки из SRS и задач.
   Для проверки без git: `changelog.py --from-file assets/gitlog.good.txt`.
3. Для строк в `### Без требования` найди задачу через `git log -1 --format=%b <sha>` или ветку `feat/T-NNN` в
   `git log --merges`; обнови футеры нельзя (история неизменна) — допиши соответствие в `tasks/T-NNN.md` поле `commits`
   и перезапусти скрипт с `--tasks tasks/`.
4. Перенеси оговорки из `## Decisions` отчёта о приёмке в `### Known issues`.
5. Вставь фрагмент в `CHANGELOG.md` после `## [Unreleased]`; добавь ссылку сравнения `[X.Y.Z]: .../compare/<prev>...vX.Y.Z`.
6. Запусти `python3 ${CLAUDE_PLUGIN_ROOT}/skills/doc-style/scripts/doc_style_check.py CHANGELOG.md` и
   `python3 scripts/validate_artifact.py CHANGELOG.md`. Без exit 0 артефакт дальше не передаётся.
7. Тег `vX.Y.Z` ставит `ops` на этапе 7 после одобрения человека — не здесь.

## Запрещено
- Писать changelog по названиям файлов или веток («обновлён auth.go»).
- Публиковать фрагмент с непустой секцией `### Без требования`.
- Выбирать версию «на глаз» вместо правила SemVer по типам коммитов.
- Ставить git-тег или менять историю (`rebase`, `amend`) в этом скилле.

## Разрешено
- Объединять несколько коммитов одного требования в одну строку.
- Добавлять раздел `### Deprecated` при наличии коммитов `deprecate:` или слов «deprecated» в `BREAKING CHANGE`.

## Желательно
- Указывать в строке человекочитаемый эффект для персоны из intake, а не техническую формулировку.

## Так / не так
Так:
`- FR-012 Бухгалтер фильтрует счета по статусу «не оплачен» (T-021) — 0a1b2c3`

Не так:
`- fix: filter bug in invoices.go (#44)`
(нет требования, задачи, эффекта для пользователя; строка скопирована из git).

## Ворота
- `changelog.py` → exit 0 (нет коммитов без требования).
- Версия соответствует правилу SemVer по типам коммитов.
- Каждая строка содержит FR/NFR-ID и T-NNN.
- `### Known issues` содержит все оговорки из `## Decisions` отчёта о приёмке.
- `validate_artifact.py CHANGELOG.md` → exit 0.

## Ссылки
- `assets/gitlog.good.txt`, `assets/gitlog.bad.txt` — примеры входа (`git log --format=...`) для скрипта.
