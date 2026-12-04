# Контракт scripts/check.sh

`check.sh` — единственный способ проверки кода на этапах 4 (реализация) и 5 (тестирование). Кто и в каком режиме
его запускает: implementer — только `check.sh --fast` перед `in_review`; агент `runner` — один прогон тестов задачи
(режим «по задаче», без флага) в worktree автора с логом в PR; reviewer не запускает ничего и читает этот лог;
qa — только пакетные проверки и пробы на отказ для рискованных задач; `--full` — только в пакетном полном аудите
(после блока закрытых задач, по запросу человека, на этапе 6). CI вызывает тот же файл.
Любая другая команда проверки («я запустил go test вручную») не считается проверкой.

## Обязательные свойства

1. `#!/usr/bin/env bash` + `set -euo pipefail`. Любой шаг с ненулевым exit останавливает скрипт с exit ≠ 0.
2. Запускается из корня репозитория: `bash .claude/skills/stack-profile/scripts/check.sh [--fast|--full]`.
3. Шаги в фиксированном порядке и с печатью заголовка `==> <шаг>`:
   1. `format` — форматтер в режиме проверки (не правит файлы; diff → ошибка).
   2. `lint` — линтер с конфигом из `configs/` (скопированным в корень).
   3. `types` — статическая типизация / `vet`.
   4. `unit` — модульные тесты с покрытием.
   5. `integration` — интеграционные тесты (testcontainers); пропускается только при `--fast`, и тогда скрипт печатает `SKIPPED integration (--fast)` и завершает с exit 0 только если остальные шаги прошли.
   6. `coverage` — сравнение покрытия с порогом `COVERAGE_MIN` (число задаётся в скрипте, берётся из NFR сопровождаемости или 70 по умолчанию); ниже порога → exit 1.
   7. `contract` — валидация `api/openapi.yaml` (если файл существует) и проверка, что сгенерированный код/клиент не расходится с контрактом (если генерируется).
   8. `deps` — сканер уязвимостей зависимостей (`govulncheck`, `pip-audit`, `npm audit --audit-level=high` …).
4. Переменные окружения для интеграционных тестов (адрес Docker и т. п.) — читаются, но не хардкодятся.
5. Итог: `OK: all checks passed` или `FAIL: <шаг>` в последней строке.
6. Запрещено: `|| true`, `set +e`, `continue-on-error`, подавление вывода ошибок, пропуск шага без флага `--fast`.
7. Режимы: `--fast` (без интеграционных), без флага — «по задаче» (только тесты задачи: файлы и фильтр имён из `scripts/test_scope.py`), `--full` — все тесты (полный аудит, скилл full-test-audit). Режим печатается строкой `режим: …` и передаётся в итог прогона (`task_summary.py --record --mode`).
8. Очистка: в начале скрипта (после `cd` в корень) — перезапуск себя под обёрткой, если ещё не под ней:
   `[[ -z "${PIPELINE_RUN_ID:-}" ]] && exec python3 scripts/run_clean.py exec --skill stack-profile -- bash "$SELF" "$@"`
   (`SELF` — абсолютный путь скрипта, вычисленный до `cd`). Временное — только в `$TMP`/`$PIPELINE_RUN_DIR`;
   каталоги сборки — в `.gitignore`. Итог прогона содержит строку `CLEAN: OK`; `CLEAN: FAIL` → exit 3.

## Каркас

```bash
#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../../.."   # корень репозитория
FAST=0; [[ "${1:-}" == "--fast" ]] && FAST=1
COVERAGE_MIN=70
step() { echo; echo "==> $1"; }

step format;      <formatter --check>
step lint;        <linter>
step types;       <type checker / vet>
step unit;        <unit tests with coverage output>
if [[ $FAST -eq 0 ]]; then
  step integration; <integration tests>
else
  echo "SKIPPED integration (--fast)"
fi
step coverage;    <parse coverage>; (( cov >= COVERAGE_MIN )) || { echo "FAIL: coverage $cov% < $COVERAGE_MIN%"; exit 1; }
if [[ -f api/openapi.yaml ]]; then step contract; <openapi validate>; fi
step deps;        <vuln scanner>
echo; echo "OK: all checks passed"
```

## Проверка самого check.sh (шаг 10 генератора)

- Запустить на пустом проекте с одним проходящим тестом → exit 0, в выводе все 8 заголовков (или 7 + SKIPPED при `--fast`).
- Сломать форматирование одного файла → exit 1 на шаге `format`.
- Понизить покрытие ниже порога → exit 1 на шаге `coverage`.
Результаты трёх прогонов записываются в `docs/03-architecture.md` раздел 8 «Проверка кода».
