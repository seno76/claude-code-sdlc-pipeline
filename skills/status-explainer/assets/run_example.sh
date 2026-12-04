#!/usr/bin/env bash
# Проверка explain.py на примерах: оба уровня на двух состояниях (exit 0) и на state без stage (exit 1).
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"; S="$HERE/../scripts/explain.py"
python3 "$S" --level 1 --state "$HERE/example/docs/pipeline-state.yaml" --tasks "$HERE/example/tasks" || exit 1
python3 "$S" --level 2 --state "$HERE/example/docs/pipeline-state.yaml" --tasks "$HERE/example/tasks" || exit 1
python3 "$S" --level 1 --state "$HERE/example-simple/docs/pipeline-state.yaml" --tasks "$HERE/example-simple/tasks" || exit 1
python3 "$S" --level 2 --state "$HERE/example-simple/docs/pipeline-state.yaml" --tasks "$HERE/example-simple/tasks" || exit 1
B="$(mktemp)"; printf 'iteration: 1\n' > "$B"
python3 "$S" --level 1 --state "$B" && { rm -f "$B"; exit 1; }   # ожидается exit 1
rm -f "$B"; echo "Пример отработал как ожидалось"
