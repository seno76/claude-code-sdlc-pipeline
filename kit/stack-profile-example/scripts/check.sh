#!/usr/bin/env bash
# check.sh профиля стека — ЗАГЛУШКА-пример. После ворот «стек» его перегенерирует stack-profile-generator.
#
#   bash .claude/skills/stack-profile/scripts/check.sh --fast   # формат, линтер, модульные (TDD, хук коммита)
#   bash .claude/skills/stack-profile/scripts/check.sh          # по задаче: формат, линтер, модульные и тесты задачи
#   bash .claude/skills/stack-profile/scripts/check.sh --full   # полный аудит: все тесты + доп. проверки
#   --verbose (или CHECK_VERBOSE=1) — весь вывод в консоль, без него — строка шагов и выдержка ошибки.
#
# Команды шагов — в check.conf профиля (рядом с SKILL.md; bash, KEY='команда'; пример — check.conf.example):
#   FORMAT_CMD     проверка форматирования (без правки файлов)
#   LINT_CMD       линтер / проверка типов / проверка слоёв
#   UNIT_CMD       модульные тесты; $TEST_FILTER — префикс тестов задачи (tNNN_) в режиме «по задаче», иначе пусто
#   TASK_TEST_CMD  тесты задачи; $TEST_FILES — файлы тестов задачи через пробел (scripts/test_scope.py)
#   FULL_TEST_CMD  все тесты проекта (--full)
#   EXTRA_FULL_CMD покрытие, аудит зависимостей и т. п. (--full, необязательно)
# Пустая команда — шаг пропускается (skipped). Без check.conf или без единой команды — «не настроен», exit 1.
# Зелёный --fast/--full пишет отметку проверенного дерева (scripts/check_stamp.py) — хук коммита её не повторяет.
set -uo pipefail

MODE=scope; FAST=0; VERBOSE="${CHECK_VERBOSE:-0}"
for a in "$@"; do
  case "$a" in
    --fast) MODE=fast; FAST=1 ;;
    --full) MODE=full ;;
    --verbose) VERBOSE=1 ;;
    *) echo "check.sh: неизвестный флаг $a (--fast | --full | без флага — по задаче; --verbose)"; exit 2 ;;
  esac
done

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(git -C "$HERE" rev-parse --show-toplevel 2>/dev/null || (cd "$HERE/../../../.." && pwd))"
cd "$ROOT" || exit 2
CONF="$(dirname "$HERE")/check.conf"

FORMAT_CMD=""; LINT_CMD=""; UNIT_CMD=""; TASK_TEST_CMD=""; FULL_TEST_CMD=""; EXTRA_FULL_CMD=""
# shellcheck disable=SC1090
[ -f "$CONF" ] && . "$CONF"
if [ -z "$FORMAT_CMD$LINT_CMD$UNIT_CMD$TASK_TEST_CMD$FULL_TEST_CMD" ]; then
  echo "check.sh: профиль стека не настроен — нет команд в $CONF."
  echo "  Это заглушка. Сгенерируйте профиль скиллом stack-profile-generator после ворот «стек»"
  echo "  или скопируйте check.conf.example в check.conf и впишите команды своего стека."
  exit 1
fi

# Под обёрткой очистки: временное — в каталог прогона, сверка «диск после = до» (строка CLEAN печатает run_clean).
if [ -z "${PIPELINE_RUN_ID:-}" ] && [ -f scripts/run_clean.py ]; then
  exec python3 scripts/run_clean.py exec --skill stack-profile $([ "$VERBOSE" = 1 ] || echo --quiet) -- bash "$HERE/check.sh" "$@"
fi

TEST_FILTER=""; TEST_FILES=""
if [ "$MODE" = scope ] && [ -f scripts/test_scope.py ]; then
  TEST_FILTER="$(python3 scripts/test_scope.py --unit | tr -d '\r')"
  TEST_FILES="$(python3 scripts/test_scope.py | tr -d '\r' | tr '\n' ' ')"
fi
export TEST_FILTER TEST_FILES

LOG=""
if [ "$VERBOSE" != 1 ]; then
  MAIN="$(cd "$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null)/.." 2>/dev/null && pwd || echo "$ROOT")"
  LOGDIR="$MAIN/${PIPELINE_SCRATCH_DIR:-.pipeline-cache}/logs"; mkdir -p "$LOGDIR"
  LOG="$LOGDIR/check-$MODE-${PIPELINE_RUN_ID:-$$}.log"
  exec 3>&1 >"$LOG" 2>&1
  ls -1t "$LOGDIR"/check-*.log 2>/dev/null | tail -n +$(( ${CHECK_LOG_KEEP:-30} + 1 )) | while IFS= read -r f; do rm -f "$f"; done
fi

TESTLOG="${PIPELINE_RUN_DIR:-${TMPDIR:-/tmp}}/check-tests.log"; : > "$TESTLOG"
STAMP_FP=""
if [ "$MODE" != scope ] && [ -f scripts/check_stamp.py ]; then
  STAMP_FP="$(python3 scripts/check_stamp.py fingerprint 2>/dev/null | tail -1 || true)"
fi
PASSED=(); SKIPPED=(); CURRENT=""; FINAL=FAIL

finish() {
  if [ -f scripts/task_summary.py ]; then
    python3 scripts/task_summary.py --record --result "$FINAL" --failed-step "$([ "$FINAL" = OK ] || echo "${CURRENT:-setup}")" \
      --passed "${PASSED[*]:-}" $([ "$FAST" = 1 ] && echo --fast) --mode "$MODE" --testlog "$TESTLOG" \
      --run "${PIPELINE_RUN_ID:-}" >/dev/null 2>&1 || true
  fi
  if [ -f scripts/check_stamp.py ]; then
    if [ "$FINAL" = OK ] && [ -n "$STAMP_FP" ]; then
      python3 scripts/check_stamp.py record --mode "$MODE" --target "${CHECK_TARGET:-default}" --fp "$STAMP_FP" || true
    elif [ "$FINAL" != OK ]; then
      python3 scripts/check_stamp.py clear || true
    fi
  fi
  [ -n "$LOG" ] || return 0
  {
    line="steps:"; for s in "${PASSED[@]}"; do line="$line $s=OK"; done
    for s in "${SKIPPED[@]}"; do line="$line $s=skipped"; done
    [ "$FINAL" = OK ] || line="$line ${CURRENT:-setup}=FAIL"
    echo "$line"
    if [ "$FINAL" = OK ]; then
      echo "log: $LOG"; echo "OK: all checks passed"
    else
      python3 scripts/check_log_excerpt.py "$LOG" "${CURRENT:-setup}" --lines 40 2>/dev/null || tail -n 40 "$LOG"
      echo "log: $LOG"; echo "FAIL: ${CURRENT:-setup}"
    fi
  } >&3
}
trap finish EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# step <имя> <команда> [tests] — пустая команда = skipped; tests — вывод дописывается в лог тестов
step() {
  CURRENT="$1"; echo; echo "==> $1"
  if [ -z "$2" ]; then SKIPPED+=("$1"); echo "(не настроено — пропуск)"; CURRENT=""; return 0; fi
  if [ "${3:-}" = tests ]; then bash -c "$2" 2>&1 | tee -a "$TESTLOG"; rc=${PIPESTATUS[0]}
  else bash -c "$2"; rc=$?; fi
  [ "$rc" -eq 0 ] || exit "$rc"
  PASSED+=("$1"); CURRENT=""
}

step format "$FORMAT_CMD"
step lint "$LINT_CMD"
step unit "$UNIT_CMD" tests
case "$MODE" in
  scope)
    if [ -n "${TEST_FILES// /}" ]; then step integration "$TASK_TEST_CMD" tests
    else SKIPPED+=(integration); echo "==> integration: тестов задачи нет — пропуск"; fi ;;
  full)
    step integration "$FULL_TEST_CMD" tests
    step extra "$EXTRA_FULL_CMD" ;;
esac
FINAL=OK
exit 0
