#!/usr/bin/env bash
# security_scan.sh — запуск доступных сканеров безопасности по стеку репозитория и сводка.
#
# Использование: security_scan.sh [<repo-dir>] [<task-id>]
#   SECURITY_SCAN_OFFLINE=1  — отсутствующие внешние инструменты не считаются ошибкой
#                              (используются встроенные регулярки для секретов и опасных вызовов);
#                              для ревью в конвейере режим запрещён — только для самопроверки скрипта.
#
# Стек определяется по манифестам: go.mod → gosec, govulncheck; pyproject.toml/requirements*.txt → bandit, pip-audit;
# package.json → semgrep (p/owasp-top-ten), npm audit. gitleaks и встроенная проверка секретов — всегда.
# Печатает строки `file:line: [HIGH|MEDIUM|LOW] tool/rule message` и сводку `TOOL | STATUS | HIGH | MEDIUM | LOW`.
# Exit 1, если есть HIGH или обязательный для стека инструмент отсутствует (вне OFFLINE); иначе exit 0.
# Другой стек: нет go.mod/pyproject.toml/requirements*.txt/package.json, но есть исходники другого языка
# (.rs .java .kt .cs .rb .php .swift .cpp .c …) — печатает `UNSUPPORTED: <ext>` и exit 3 (HIGH всё равно exit 1).
# Переопределение: если есть .claude/skills/stack-profile/security.sh, он запускается после встроенных проверок
# с аргументами <repo-dir> <task-id>; UNSUPPORTED тогда не печатается; итог — exit 1 при HIGH/BLOCKED, иначе его exit.
set -u

ROOT="${1:-.}"
TASK="${2:-T-000}"
OFFLINE="${SECURITY_SCAN_OFFLINE:-0}"
cd "$ROOT" || { echo "$ROOT:0: каталог недоступен"; exit 1; }

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

TOTAL_HIGH=0; TOTAL_MED=0; TOTAL_LOW=0; MISSING_REQUIRED=0
SUMMARY=()

has() { command -v "$1" >/dev/null 2>&1; }
add_summary() { SUMMARY+=("$(printf '%-28s | %-8s | %4s | %6s | %4s' "$1" "$2" "$3" "$4" "$5")"); }
count_levels() { # $1=high $2=med $3=low
  TOTAL_HIGH=$((TOTAL_HIGH + $1)); TOTAL_MED=$((TOTAL_MED + $2)); TOTAL_LOW=$((TOTAL_LOW + $3));
}
missing() { # $1=tool $2=install hint
  echo "MISSING: $1 — установка: $2"
  add_summary "$1" "MISSING" "-" "-" "-"
  [ "$OFFLINE" = "1" ] || MISSING_REQUIRED=$((MISSING_REQUIRED + 1))
}

echo "== security_scan $TASK @ $(pwd) =="
echo "== стек: $( [ -f go.mod ] && printf 'go ' ; { [ -f pyproject.toml ] || ls requirements*.txt >/dev/null 2>&1; } && printf 'python ' ; [ -f package.json ] && printf 'node ' ; echo )"

# ---------------------------------------------------------------- Go
if [ -f go.mod ]; then
  if has gosec; then
    gosec -quiet -fmt json -out "$TMP/gosec.json" ./... >/dev/null 2>&1 || true
    if [ -s "$TMP/gosec.json" ]; then
      H=$(jq '[.Issues[]|select(.severity=="HIGH")]|length' "$TMP/gosec.json" 2>/dev/null || echo 0)
      M=$(jq '[.Issues[]|select(.severity=="MEDIUM")]|length' "$TMP/gosec.json" 2>/dev/null || echo 0)
      L=$(jq '[.Issues[]|select(.severity=="LOW")]|length' "$TMP/gosec.json" 2>/dev/null || echo 0)
      jq -r '.Issues[]|"\(.file):\(.line): [\(.severity)] gosec/\(.rule_id) \(.details)"' "$TMP/gosec.json" 2>/dev/null
      count_levels "$H" "$M" "$L"; add_summary "SAST gosec" "OK" "$H" "$M" "$L"
    else add_summary "SAST gosec" "OK" 0 0 0; fi
  else missing gosec "go install github.com/securego/gosec/v2/cmd/gosec@latest"; fi

  if has govulncheck; then
    govulncheck -json ./... > "$TMP/govuln.json" 2>/dev/null || true
    H=$(jq -s '[.[]|select(.finding!=null and .finding.trace[0].function!=null)|.finding.osv]|unique|length' "$TMP/govuln.json" 2>/dev/null || echo 0)
    jq -r -s '.[]|select(.finding!=null and .finding.trace[0].function!=null)|"go.mod:0: [HIGH] govulncheck/\(.finding.osv) \(.finding.trace[0].module)@\(.finding.trace[0].version) fixed in \(.finding.fixed_version // "n/a")"' "$TMP/govuln.json" 2>/dev/null | sort -u
    count_levels "$H" 0 0; add_summary "Deps govulncheck" "OK" "$H" 0 0
  else missing govulncheck "go install golang.org/x/vuln/cmd/govulncheck@latest"; fi
fi

# ---------------------------------------------------------------- Python
if [ -f pyproject.toml ] || ls requirements*.txt >/dev/null 2>&1; then
  if has bandit; then
    bandit -q -r . -x ./tests,./.venv,./node_modules -f json -o "$TMP/bandit.json" >/dev/null 2>&1 || true
    if [ -s "$TMP/bandit.json" ]; then
      H=$(jq '[.results[]|select(.issue_severity=="HIGH")]|length' "$TMP/bandit.json"); M=$(jq '[.results[]|select(.issue_severity=="MEDIUM")]|length' "$TMP/bandit.json"); L=$(jq '[.results[]|select(.issue_severity=="LOW")]|length' "$TMP/bandit.json")
      jq -r '.results[]|"\(.filename):\(.line_number): [\(.issue_severity)] bandit/\(.test_id) \(.issue_text)"' "$TMP/bandit.json"
      count_levels "$H" "$M" "$L"; add_summary "SAST bandit" "OK" "$H" "$M" "$L"
    else add_summary "SAST bandit" "OK" 0 0 0; fi
  else missing bandit "pip install bandit"; fi

  if has pip-audit; then
    if [ -f requirements.txt ]; then pip-audit -r requirements.txt -f json -o "$TMP/pipaudit.json" >/dev/null 2>&1 || true
    else pip-audit -f json -o "$TMP/pipaudit.json" >/dev/null 2>&1 || true; fi
    if [ -s "$TMP/pipaudit.json" ]; then
      H=$(jq '[.dependencies[]?|.vulns[]?]|length' "$TMP/pipaudit.json")
      jq -r '.dependencies[]?|. as $d|.vulns[]?|"requirements.txt:0: [HIGH] pip-audit/\(.id) \($d.name)@\($d.version) fix: \(.fix_versions|join(","))"' "$TMP/pipaudit.json"
      count_levels "$H" 0 0; add_summary "Deps pip-audit" "OK" "$H" 0 0
    else add_summary "Deps pip-audit" "OK" 0 0 0; fi
  else missing pip-audit "pip install pip-audit"; fi
fi

# ---------------------------------------------------------------- Node
if [ -f package.json ]; then
  if has semgrep; then
    semgrep scan --config p/owasp-top-ten --json -o "$TMP/semgrep.json" -q . >/dev/null 2>&1 || true
    if [ -s "$TMP/semgrep.json" ]; then
      H=$(jq '[.results[]|select(.extra.severity=="ERROR")]|length' "$TMP/semgrep.json"); M=$(jq '[.results[]|select(.extra.severity=="WARNING")]|length' "$TMP/semgrep.json"); L=$(jq '[.results[]|select(.extra.severity=="INFO")]|length' "$TMP/semgrep.json")
      jq -r '.results[]|"\(.path):\(.start.line): [\(if .extra.severity=="ERROR" then "HIGH" elif .extra.severity=="WARNING" then "MEDIUM" else "LOW" end)] semgrep/\(.check_id) \(.extra.message|split("\n")[0])"' "$TMP/semgrep.json"
      count_levels "$H" "$M" "$L"; add_summary "SAST semgrep" "OK" "$H" "$M" "$L"
    else add_summary "SAST semgrep" "OK" 0 0 0; fi
  else missing semgrep "pip install semgrep"; fi

  if has npm && [ -f package-lock.json ]; then
    npm audit --json > "$TMP/npmaudit.json" 2>/dev/null || true
    if [ -s "$TMP/npmaudit.json" ] && jq -e '.metadata' "$TMP/npmaudit.json" >/dev/null 2>&1; then
      H=$(jq '(.metadata.vulnerabilities.high // 0) + (.metadata.vulnerabilities.critical // 0)' "$TMP/npmaudit.json"); M=$(jq '.metadata.vulnerabilities.moderate // 0' "$TMP/npmaudit.json"); L=$(jq '.metadata.vulnerabilities.low // 0' "$TMP/npmaudit.json")
      jq -r '.vulnerabilities|to_entries[]|select(.value.severity=="high" or .value.severity=="critical")|"package.json:0: [HIGH] npm-audit/\(.key) \(.value.severity) fixAvailable=\(.value.fixAvailable)"' "$TMP/npmaudit.json"
      count_levels "$H" "$M" "$L"; add_summary "Deps npm audit" "OK" "$H" "$M" "$L"
    else add_summary "Deps npm audit" "SKIP" "-" "-" "-"; echo "npm audit: нет package-lock.json или нет доступа к реестру"; fi
  elif [ ! -f package-lock.json ]; then add_summary "Deps npm audit" "SKIP" "-" "-" "-"; echo "npm audit: нет package-lock.json"
  else missing npm "установить Node.js"; fi
fi

# ---------------------------------------------------------------- Секреты
if has gitleaks; then
  gitleaks detect --no-banner --redact -f json -r "$TMP/gitleaks.json" >/dev/null 2>&1 || true
  if [ -s "$TMP/gitleaks.json" ] && [ "$(jq 'length' "$TMP/gitleaks.json")" -gt 0 ]; then
    H=$(jq 'length' "$TMP/gitleaks.json")
    jq -r '.[]|"\(.File):\(.StartLine): [HIGH] gitleaks/\(.RuleID) \(.Description)"' "$TMP/gitleaks.json"
    count_levels "$H" 0 0; add_summary "Secrets gitleaks" "OK" "$H" 0 0
  else add_summary "Secrets gitleaks" "OK" 0 0 0; fi
else
  missing gitleaks "https://github.com/gitleaks/gitleaks/releases"
fi

# Встроенная проверка (всегда): секреты по регуляркам + опасные вызовы. Не заменяет инструменты.
python3 -I - "$(pwd)" > "$TMP/builtin.txt" <<'PY'
import os, re, sys
root = sys.argv[1]
SECRETS = [
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github-token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b")),
    ("private-key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("slack-token", re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b")),
    ("generic-password", re.compile(r"(?i)\b(password|passwd|secret|api[_-]?key|token)\b\s*[:=]\s*[\"'][^\"'\s]{8,}[\"']")),
]
DANGER = [
    ("py-eval", re.compile(r"(?<![\w.])(eval|exec)\s*\("), {".py"}, "A03 Injection: eval/exec на данных"),
    ("py-pickle", re.compile(r"\bpickle\.loads?\s*\("), {".py"}, "A08: небезопасная десериализация"),
    ("py-yaml-load", re.compile(r"\byaml\.load\s*\((?![^)]*Loader)"), {".py"}, "A08: yaml.load без Loader"),
    ("py-shell-true", re.compile(r"subprocess\.\w+\([^)]*shell\s*=\s*True"), {".py"}, "A03: shell=True"),
    ("py-weak-hash", re.compile(r"\bhashlib\.(md5|sha1)\s*\("), {".py"}, "A02: слабый хэш"),
    ("go-exec-shell", re.compile(r"exec\.Command\(\s*\"(?:sh|bash)\"\s*,\s*\"-c\""), {".go"}, "A03: shell через exec.Command"),
    ("go-weak-hash", re.compile(r"\b(md5|sha1)\.New\s*\("), {".go"}, "A02: слабый хэш"),
    ("go-tls-skip", re.compile(r"InsecureSkipVerify\s*:\s*true"), {".go"}, "A02: отключена проверка TLS"),
    ("js-eval", re.compile(r"(?<![\w.])eval\s*\(|new\s+Function\s*\("), {".js", ".ts", ".tsx", ".jsx"}, "A03: eval/Function"),
    ("js-innerhtml", re.compile(r"\.innerHTML\s*=|dangerouslySetInnerHTML"), {".js", ".ts", ".tsx", ".jsx"}, "A03 XSS: сырой HTML"),
    ("js-child-exec", re.compile(r"child_process\.exec(?:Sync)?\s*\(|\bexec(?:Sync)?\(\s*`"), {".js", ".ts"}, "A03: exec с интерполяцией"),
]
SUPPRESS = re.compile(r"(nosec|nosemgrep|gitleaks:allow)\b.*(--|причина|reason|see|см\.)", re.I)
EXT = {".py", ".go", ".js", ".ts", ".tsx", ".jsx", ".env", ".yaml", ".yml", ".json", ".toml", ".cfg", ".ini", ".sh", ".md", ".txt"}
SKIP = {".git", "node_modules", ".venv", "venv", "vendor", "__pycache__", ".stryker-tmp", "reports"}
for dp, dn, fn in os.walk(root):
    dn[:] = [d for d in dn if d not in SKIP]
    for f in fn:
        ext = os.path.splitext(f)[1]
        if ext not in EXT and not f.startswith(".env"):
            continue
        p = os.path.join(dp, f); relp = os.path.relpath(p, root)
        try:
            lines = open(p, encoding="utf-8", errors="replace").read().splitlines()
        except OSError:
            continue
        for i, ln in enumerate(lines, 1):
            if SUPPRESS.search(ln):
                continue
            for rid, rx in SECRETS:
                if rx.search(ln):
                    print(f"{relp}:{i}: [HIGH] builtin-secrets/{rid} возможный секрет в коде — ротация и вынос в конфиг")
            for rid, rx, exts, msg in DANGER:
                if ext in exts and rx.search(ln):
                    print(f"{relp}:{i}: [HIGH] builtin-sast/{rid} {msg}")
PY
if [ -s "$TMP/builtin.txt" ]; then
  cat "$TMP/builtin.txt"
  H=$(grep -c '\[HIGH\]' "$TMP/builtin.txt" || true)
  count_levels "$H" 0 0; add_summary "Builtin regex (fallback)" "OK" "$H" 0 0
else
  add_summary "Builtin regex (fallback)" "OK" 0 0 0
fi

# ---------------------------------------------------------------- Сводка
echo
printf '%-28s | %-8s | %4s | %6s | %4s\n' "TOOL" "STATUS" "HIGH" "MEDIUM" "LOW"
for s in "${SUMMARY[@]}"; do echo "$s"; done
echo "TOTAL: high=$TOTAL_HIGH medium=$TOTAL_MED low=$TOTAL_LOW missing_required=$MISSING_REQUIRED"

if [ "$TOTAL_HIGH" -gt 0 ]; then echo "RESULT: FAIL — есть находки уровня HIGH (блокер)"; exit 1; fi
if [ "$MISSING_REQUIRED" -gt 0 ]; then echo "RESULT: BLOCKED — не установлены обязательные для стека инструменты"; exit 1; fi

OVERRIDE=".claude/skills/stack-profile/security.sh"
if [ -f "$OVERRIDE" ]; then
  echo; echo "== $OVERRIDE (stack-profile) =="
  bash "$OVERRIDE" "$(pwd)" "$TASK"; RC=$?
  if [ "$RC" -ne 0 ]; then echo "RESULT: FAIL — $OVERRIDE → exit $RC"; exit "$RC"; fi
  echo "RESULT: PASS (встроенные проверки + $OVERRIDE)"
  exit 0
fi

if [ ! -f go.mod ] && [ ! -f pyproject.toml ] && ! ls requirements*.txt >/dev/null 2>&1 && [ ! -f package.json ]; then
  OTHER=$(find . \( -name .git -o -name node_modules -o -name target -o -name build -o -name dist -o -name bin \
      -o -name obj -o -name vendor -o -name .venv -o -name .pipeline-tmp \) -prune -o -type f \( -name '*.rs' \
      -o -name '*.java' -o -name '*.kt' -o -name '*.kts' -o -name '*.cs' -o -name '*.fs' -o -name '*.rb' -o -name '*.php' \
      -o -name '*.swift' -o -name '*.cpp' -o -name '*.cc' -o -name '*.cxx' -o -name '*.c' -o -name '*.h' -o -name '*.hpp' \
      -o -name '*.m' -o -name '*.scala' -o -name '*.dart' -o -name '*.ex' -o -name '*.exs' -o -name '*.zig' \) -print 2>/dev/null \
      | sed 's/.*\./\./' | sort -u | tr '\n' ' ')
  if [ -n "$OTHER" ]; then
    echo "UNSUPPORTED: ${OTHER% } — задайте команды в .claude/skills/stack-profile (security.sh); выполнена только проверка секретов"
    exit 3
  fi
fi

echo "RESULT: PASS"
exit 0
