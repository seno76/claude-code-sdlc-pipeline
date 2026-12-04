## Вердикт по T-NNN — раунд <N> из 3: APPROVE | REQUEST-CHANGES | BLOCKED

PR: <URL> · Коммит: <hash> · Ревьюер: reviewer · Дата: <ISO-дата>

### Источники
| Источник | Итог | Ссылка |
|---|---|---|
| code-review | <K блокеров, M замечаний, P предложений> | PR, сводка ревью раунд N |
| test-audit | PASS / FAIL | docs/05-test-report.md#аудит-тестов-t-nnn |
| mutation-check | PASS / FAIL (<X>% выживших) | docs/05-test-report.md#мутационный-анализ-t-nnn |
| integration-run | PASS / FAIL / не применимо (<причина>) | docs/05-test-report.md#интеграционный-прогон-t-nnn |
| e2e-smoke | PASS / FAIL / не применимо (<причина>) | docs/05-test-report.md#e2e-smoke-t-nnn |
| security-scan | PASS / FAIL (<high>) | docs/05-test-report.md#сканирование-безопасности-t-nnn |
| прогоны ×3 | стабильно / flaky: <тесты> | — |

### Блокеры (должны быть устранены для approve)
1. <файл:строка или ID инцидента/правила> — <источник, пункт> → <что сделать>
2. …

### Замечания (approve с условием: перенести в docs/tech-debt.md до merge)
- <файл:строка> — <суть> → TD-NNN
- …

### Предложения (на усмотрение реализатора)
- …

### Дальше
- APPROVE: оркестратор проверяет записи TD-NNN и делает merge; статус done ставит acceptance.
- REQUEST-CHANGES: реализатор отвечает на каждый блокер в PR разделом `## Раунд <N+1>`; минимальный набор для approve: <перечень>; повторить проверки: <какие FAIL>.
- BLOCKED (раунд 3 исчерпан или qa недоступен): эскалация человеку; варианты решения: (1) <…> (2) <…> (3) <…>; ответ фиксируется в docs/approvals.md.

Обновление задачи: `python3 scripts/task_status.py T-NNN --status <in_review|changes_requested|blocked> --review-rounds <N+1> --note "<вердикт> раунд <N+1>: <кратко>"`
