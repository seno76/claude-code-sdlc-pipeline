# Mermaid: какой тип для чего

| Что показываем | Тип | Где обязателен | Лимит |
|---|---|---|---|
| Границы системы, внешние акторы | `C4Context` | arc42 §3 (`docs/03-architecture.md`) | ≤ 8 элементов |
| Контейнеры/сервисы и связи | `C4Container` или `flowchart LR` | arc42 §5 | ≤ 15 узлов |
| Поток данных, развёртывание | `flowchart LR/TB` | arc42 §7, `docs/07-ops.md` «Карта системы», `docs/03-architecture.md (раздел «11 Риски и угрозы»)` границы | ≤ 15 узлов |
| Последовательность вызовов во времени | `sequenceDiagram` | arc42 §6 для ключевых сценариев | ≤ 6 участников |
| Статусы сущности/задачи | `stateDiagram-v2` | статусы задач (`CLAUDE.md`), сущности с жизненным циклом | все переходы подписаны |
| Зависимости задач | `graph LR` | `docs/04-plan.md` «Граф зависимостей» | узлы = `T-NNN` |
| Сроки | `gantt` | `docs/04-plan.md` при наличии дат | — |
| Доли | `pie` | `docs/06-pipeline-metrics.md` | ≤ 8 секторов |

## Минимальные примеры

```mermaid
C4Context
  Person(u, "Бухгалтер", "персона из intake")
  System(s, "Invoices", "наша система")
  System_Ext(p, "Платёжный шлюз")
  Rel(u, s, "HTTPS")
  Rel(s, p, "REST, NFR-005")
```

```mermaid
flowchart LR
  W[web] --> A[api]
  A --> DB[(PostgreSQL)]
  A --> C[(Redis)]
  A -. OTLP .-> O[otel-collector]
```

```mermaid
sequenceDiagram
  participant U as Бухгалтер
  participant A as api
  participant DB as PostgreSQL
  U->>A: GET /invoices?status=unpaid
  A->>DB: SELECT … WHERE status='unpaid'
  DB-->>A: rows
  A-->>U: 200, список
```

```mermaid
stateDiagram-v2
  [*] --> ready
  ready --> in_progress
  in_progress --> in_review
  in_review --> changes_requested: request changes
  changes_requested --> in_review: fix
  in_review --> done: approve + merge
  in_progress --> blocked: 3 раунда / 2 перезапуска
  blocked --> superseded
  done --> [*]
```

```mermaid
graph LR
  T001[T-001 схема БД] --> T014[T-014 логин]
  T001 --> T021[T-021 фильтр счетов]
  T014 --> T030[T-030 лимит попыток]
```

## Правила

- Имена узлов — из arc42 §5 / `tasks/`, не свободные слова; ID в узлах, где есть (`T-NNN`, `NFR-NNN` на рёбрах).
- Одна диаграмма — одна мысль; подпись-вывод под ней в одно предложение.
- Нет картинок-файлов: Mermaid диффится и ревьюится, PNG — нет.
- Проверка синтаксиса: `npx -y @mermaid-js/mermaid-cli -i doc.md -o /tmp/out.svg` (Node) либо вставка в Mermaid Live Editor человеком на воротах.
