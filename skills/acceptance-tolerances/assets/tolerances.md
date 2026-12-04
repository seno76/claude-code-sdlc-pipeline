## Tolerances

Утверждено: human, 2026-02-01 (docs/approvals.md). Действует для итерации 1; внутри итерации не меняется.

| Область | Требование | Допуск | Куда записывается отклонение | Кто решает |
|---|---|---|---|---|
| NFR | NFR-NNN с числовым целевым значением | ±20 % от целевого значения | в пределах — docs/tech-debt.md с планом; за пределами — reject | acceptance |
| Покрытие тестами | ≥ 80 % строк по модулю | критичные пути (Must-потоки, безопасность) — 100 %, нет допуска; остальное ≥ 80 % | ниже 80 % — reject; 80–85 % — docs/tech-debt.md | qa |
| UI-отличия | design/tokens.json + docs/03-architecture.md (раздел «Дизайн-система»), макеты | отличия, не меняющие сценарий — допускаются | docs/tech-debt.md (раздел «UI») | acceptance |
| Объём Should | docs/04-plan.md | ≤ 30 % Should-историй итерации — в backlog | docs/backlog.md с итерацией возврата | acceptance |
| Замечания ревью | code-review | suggestion не блокирует; блокирует только defect | docs/tech-debt.md | reviewer |
| Раунды ревью | лимит конвейера | ≤ 3 раунда на задачу | 4-й → blocked + эскалация | reviewer |
| Must-истории | US-NNN priority: must | нет допуска | reject | acceptance |
| Безопасность | OWASP ASVS L2, docs/03-architecture.md (раздел «11 Риски и угрозы») | нет допуска | reject; в проде — hotfix | acceptance |
| UX-метрики | UX-NNN Task success | ±20 %; Happiness/Adoption/Retention не блокируют приёмку | docs/tech-debt.md (раздел «UI») | acceptance |
