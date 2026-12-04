# 05 — Отчёт о тестировании (ISO/IEC/IEEE 29119-3, сокращённая форма)

Итерация: <N> · Обновлено: <ISO-дата> · Ответственный: qa

Правила: один блок разделов на задачу (T-NNN); каждый раздел завершается строкой `Итог: PASS | FAIL | не применимо (<причина>)`. Полные логи — в tests/reports/, сюда только путь и сводка. Итоги разделов читает review-verdict.

---

## Аудит тестов T-NNN
<!-- test-audit -->
| Сценарий | Тест | Проверяет Then? | Замечание |
|---|---|---|---|
| S1 | tests/<путь>::<имя> | да / частично / нет / нет теста | — |
Вывод test_audit.py: <N проблем | OK>
Прогоны ×3: <одинаковые | flaky: описание>
Итог: PASS | FAIL (<причины>)

## Мутационный анализ T-NNN
<!-- mutation-check -->
Инструмент: <go-mutesting | mutmut | Stryker> <версия> · Цели: <файлы>
| Файл | Мутантов | Убито | Выжило | Таймаут | % выживших |
|---|---|---|---|---|---|
| | | | | | |
Итого выживших: <X>% (порог ≤20%)
Выжившие (файл:строка → мутация → почему тесты не ловят):
-
Итог: PASS | FAIL

## Интеграционный прогон T-NNN
<!-- integration-run -->
Окружение: <testcontainers | docker-compose (файл)>: <образ:версия, …>; app @ <commit>
Команда: `<команда>` → <passed/failed/skipped>, <время> · лог: tests/reports/T-NNN-integration.log
Контракт: <schemathesis | dredd> <версия>, api/openapi.yaml @ <hash>, <параметры> → <результат>
| ID | Шаг | Ожидание | Факт | Уровень |
|---|---|---|---|---|
| INC-T-NNN-1 | | | | БЛОКЕР / ЗАМЕЧАНИЕ |
Итог: PASS | FAIL | не применимо (<причина>)

## E2E smoke T-NNN
<!-- e2e-smoke -->
Спека: tests/e2e/T-NNN.spec.ts · Playwright <версия> · база: <URL окружения>
| Критерий приёмки | mobile 375 | tablet 768 | desktop 1280 | Скриншоты |
|---|---|---|---|---|
| S1 | PASS/FAIL | PASS/FAIL | PASS/FAIL | tests/reports/e2e/T-NNN/S1-*.png |
Консоль браузера: <0 ошибок | список>
Итог: PASS | FAIL | не применимо (нет UI)

## Сканирование безопасности T-NNN
<!-- security-scan -->
Команда: `sdlc-pipeline/skills/security-scan/scripts/security_scan.sh` · отчёт: tests/reports/T-NNN-security.txt
| Инструмент | Запущен | High | Medium | Low |
|---|---|---|---|---|
| SAST (<gosec|bandit|semgrep>) | да/нет | | | |
| Зависимости (<govulncheck|pip-audit|npm audit>) | да/нет | | | |
| Секреты (gitleaks) | да/нет | | | |
Находки High (файл:строка → правило → рекомендация):
-
Итог: PASS | FAIL

---

## Сводка по итерации
| Задача | Аудит | Мутации | Интеграция | E2E | Security | Вердикт |
|---|---|---|---|---|---|---|
| T-NNN | | | | | | approve / request-changes / blocked |
