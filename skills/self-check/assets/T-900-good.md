---
id: T-900
status: in_progress
owner: implementer
requirements: [FR-007]
depends_on: []
branch: feature/T-900-register
pr: ""
review_rounds: 0
progress: 60
started: 2026-10-29
finished: ""
---

# T-900: Регистрация пользователя (пример для diff_guard)

## Критерии приёмки
```gherkin
Scenario: S1 успешная регистрация
  Given свободный email
  When POST /users
  Then 201 и id в теле
```

## Файлы
- src/auth/**
- docs/02-traceability.csv

## Status
- тест S1 красный
