#!/usr/bin/env bash
# Проверка скриптов заморозки на примере assets/example (копия во временный каталог).
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
S="$HERE/../scripts"
W="$(mktemp -d)"; cp -r "$HERE/example/." "$W"; cd "$W"
python3 "$S/freeze.py" docs/04-plan.md tasks/ || exit 1
python3 "$S/freeze_check.py" docs/04-plan.md tasks/ || exit 1            # ожидается exit 0
sed -i 's/^status: ready/status: in_progress/' tasks/T-001.md
python3 "$S/freeze_check.py" docs/04-plan.md tasks/ || exit 1            # статус — разрешено, exit 0
sed -i 's/без перезагрузки/и показывается скидка/' tasks/T-001.md
python3 "$S/freeze_check.py" docs/04-plan.md tasks/ && exit 1            # Acceptance изменён — ожидается exit 1
echo "Пример отработал как ожидалось"; rm -rf "$W"
