---
description: Ответ человека на текущих воротах. Аргумент — ответ (например: "да", "нет", "вариант B, но без email").
---
Прочитай `docs/pipeline-state.yaml`. Если `waiting_for` ≠ `human` — скажи, что конвейер ничего не ждёт, и остановись.
Иначе добавь строку в конец таблицы `docs/approvals.md` (№, дата, ворота, варианты из последней эскалации, ответ: "$ARGUMENTS", кто спрашивал), запиши событие `python3 scripts/task_status.py --event human_answered --stage <stage>`, поставь `waiting_for: null` и продолжи как `orchestrator`.
