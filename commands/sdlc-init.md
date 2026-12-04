---
description: Установить проектную часть конвейера (scripts/, templates/, docs/, CLAUDE.md, заготовку профиля стека) в текущий проект. Существующие файлы не перезаписываются.
argument-hint: "[--force]"
---

Установи проектную часть конвейера в текущий каталог проекта.

1. Выполни: `bash "${CLAUDE_PLUGIN_ROOT}/install.sh" . $ARGUMENTS` (на Windows без bash: `powershell -ExecutionPolicy Bypass -File "${CLAUDE_PLUGIN_ROOT}/install.ps1" -Target .`).
2. Покажи человеку строку итога скрипта (сколько файлов скопировано и сколько оставлено).
3. Проверь `python3 scripts/validate_artifact.py 0` — скрипт должен запуститься (на пустом проекте он сообщит, что `docs/00-intake.md` ещё нет; это нормально).
4. Подскажи следующий шаг: `/sdlc-pipeline:pipeline <описание идеи>`.

Не перезаписывай существующие файлы без явного `--force` от человека.
