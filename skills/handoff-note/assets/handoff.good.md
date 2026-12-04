# Handoff: implementer → reviewer | T-014 | 2026-10-29
## Сделано
- Вход по email/паролю, argon2id, лимит попыток — PR #37, src/auth/, коммит 3f2a9c1
- Тесты test_login_ok/test_login_bad_password — tests/auth_test.go
- docs/02-traceability.csv: FR-001, NFR-009 → T-014
## Не сделано
- Сброс пароля (FR-002) — вынесен в T-015 по решению orchestrator, F-021
## Открытые вопросы
- Длина окна лимита: фиксированное или скользящее — адресат analyst, F-022
## Проверить следующему
- src/auth/limiter.go:41 — окно 60 с константой; NFR-009 говорит «скользящим окном», тест покрывает только фиксированное
- tests/auth_test.go:88 — мок Redis не проверяет TTL
## Валидация
- `python3 scripts/validate_artifact.py tasks/T-014.md docs/02-traceability.csv` → exit 0
