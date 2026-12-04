#!/usr/bin/env bash
# Статус-бар Claude Code: читается из settings.json → statusLine.command.
# Claude Code передаёт JSON сессии в stdin; нам он не нужен — прогресс берём из файлов конвейера.
cat >/dev/null
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
python3 "$ROOT/scripts/progress.py" 2>/dev/null || echo "[конвейер] состояние не найдено — запусти оркестратор"
