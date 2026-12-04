# Архитектура: <название системы>

Стандарт: arc42. Нотация: C4 (Mermaid). Стек: docs/decisions/ADR-001-stack.md. Дата: YYYY-MM-DD. Автор: architect.

## 1. Введение и цели

### 1.1 Обзор требований
Кратко (3–5 строк) — что делает система; ссылка на docs/02-requirements.md.

### 1.2 Цели качества (топ-3)
| Приоритет | Цель качества (ISO/IEC 25010:2023) | NFR-ID | Мера |
|---|---|---|---|
| 1 | Производительность (временные характеристики) | NFR-005 | p95 < 400 мс на FR-012 |
| 2 | Надёжность (отказоустойчивость) | NFR-008 | доступность 99.5 %/мес |
| 3 | Сопровождаемость (модифицируемость) | NFR-011 | изменение правила скидок — 1 модуль, ≤ 1 день |

### 1.3 Стейкхолдеры
| Роль | Ожидания | Источник |
|---|---|---|
| Владелец продукта | … | docs/00-intake.md |

## 2. Ограничения

| Ограничение | Тип | Источник |
|---|---|---|
| Данные хранятся в регионе X | техническое | NFR-020 |
| Команда: 2 разработчика | организационное | docs/00-intake.md |
| Стек: см. ADR-001 | техническое | docs/decisions/ADR-001-stack.md |

## 3. Контекст и границы

```mermaid
C4Context
  title Контекст системы
  Person(customer, "Покупатель", "Оформляет заказы")
  Person(manager, "Менеджер", "Обрабатывает заказы")
  System(sys, "<Система>", "Приём и обработка заказов")
  System_Ext(payment, "Платёжный провайдер", "Приём оплат")
  System_Ext(delivery, "Служба доставки", "Трекинг отправлений")
  System_Ext(mail, "Почтовый шлюз", "Уведомления")
  Rel(customer, sys, "Оформляет заказ", "HTTPS")
  Rel(manager, sys, "Управляет заказами", "HTTPS")
  Rel(sys, payment, "Создаёт платёж, получает webhook", "HTTPS/JSON")
  Rel(sys, delivery, "Создаёт отправление", "HTTPS/JSON")
  Rel(sys, mail, "Отправляет письма", "SMTP")
```

| Система | Протокол | Направление | SLA | Владелец |
|---|---|---|---|---|
| Платёжный провайдер | HTTPS/JSON + webhook | исходящий + входящий | 99.9 % | FR-021 |
| Служба доставки | HTTPS/JSON | исходящий | нет | FR-025 |

## 4. Стратегия решения

- Стек: … (ADR-001).
- Декомпозиция: … (модульный монолит / N сервисов — обоснование из профиля сложности, измерение «Связность домена» = N).
- Данные: … (одно хранилище / разделение чтение-запись — обоснование из измерения «Объём данных»).
- Масштабирование: … (ADR-00N).

## 5. Строительные блоки

### 5.1 Уровень 1 — контейнеры

```mermaid
C4Container
  title Контейнеры
  Person(customer, "Покупатель")
  System_Boundary(b, "<Система>") {
    Container(web, "web", "React 19 SPA", "Интерфейс покупателя и менеджера")
    Container(api, "api", "Go 1.23, chi 5.1", "HTTP API, валидация, домен")
    Container(worker, "worker", "Go 1.23", "Фоновые задачи: уведомления, синхронизация доставки")
    ContainerDb(db, "db", "PostgreSQL 16", "Заказы, клиенты, платежи")
    ContainerQueue(queue, "queue", "NATS 2.10 JetStream", "События заказов")
  }
  System_Ext(payment, "Платёжный провайдер")
  Rel(customer, web, "Использует", "HTTPS")
  Rel(web, api, "Вызывает", "REST/JSON, api/openapi.yaml")
  Rel(api, db, "Читает/пишет", "pgx, TLS")
  Rel(api, queue, "Публикует OrderCreated", "NATS")
  Rel(worker, queue, "Подписан", "NATS")
  Rel(worker, payment, "Создаёт платёж", "HTTPS")
  Rel(payment, api, "Webhook статуса", "HTTPS")
```

| Контейнер | Ответственность | Технология + версия | Хранит | Интерфейсы |
|---|---|---|---|---|
| web | UI | React 19 | — | REST → api |
| api | HTTP API, валидация, домен | Go 1.23, chi 5.1 | — (stateless) | REST /v1 (api/openapi.yaml), webhook /v1/payments/callback |
| worker | фоновые задачи | Go 1.23 | — | NATS consumer, HTTPS → внешние |
| db | хранилище | PostgreSQL 16 | заказы, клиенты, платежи | SQL (pgx) |
| queue | события | NATS 2.10 JetStream | события 7 дней | NATS |

### 5.2 Уровень 2 — компоненты контейнера api (только для контейнера с наибольшей связностью)
| Компонент | Ответственность | Зависит от |
|---|---|---|
| handlers | HTTP, маппинг DTO ↔ домен | service |
| service | бизнес-правила, транзакции | repo, publisher |
| repo | доступ к db | pgx |
| publisher | публикация событий | NATS |

## 6. Представление времени выполнения

### 6.1 FR-012 Оформление заказа (критичный сценарий, NFR-005)

```mermaid
sequenceDiagram
  participant C as Покупатель
  participant W as web
  participant A as api
  participant D as db
  participant Q as queue
  participant K as worker
  participant P as Платёжный провайдер
  C->>W: Оформить заказ
  W->>A: POST /v1/orders (timeout 5s)
  A->>D: BEGIN; INSERT order, items; COMMIT
  A->>Q: publish OrderCreated (at-least-once)
  A-->>W: 201 {order_id}
  Q->>K: OrderCreated
  K->>P: POST /payments (retry 3, backoff 1s/2s/4s)
  P-->>A: webhook PaymentSucceeded (идемпотентно по payment_id)
  A->>D: UPDATE order SET status='paid'
```

## 7. Развёртывание

```mermaid
flowchart LR
  subgraph vm1["VM-1 (2 vCPU, 4 GB, регион X)"]
    api1[api]
    worker1[worker]
  end
  subgraph vm2["VM-2 (2 vCPU, 8 GB, регион X)"]
    db1[(db)]
    q1[[queue]]
  end
  cdn[CDN / static web] --> api1
  api1 --> db1
  api1 --> q1
  worker1 --> q1
  worker1 --> db1
```

| Узел | Контейнеры | Ресурсы | Регион |
|---|---|---|---|
| VM-1 | api, worker | 2 vCPU, 4 GB | X |
| VM-2 | db, queue | 2 vCPU, 8 GB, NVMe 100 GB | X |

## 8. Сквозные концепции

### 8.1 Поток данных

```mermaid
flowchart LR
  U[Покупатель] -->|заказ JSON| V[api: валидация DTO]
  V -->|доменная модель| S[api: service]
  S -->|INSERT/UPDATE| DB[(db: orders, items)]
  S -->|OrderCreated| Q[[queue]]
  Q -->|OrderCreated| K[worker]
  K -->|платёжный запрос| P[Платёжный провайдер]
  P -->|webhook статуса| V
  K -->|письмо| M[Почтовый шлюз]
```

### 8.2 Обработка ошибок
Ошибки домена → типизированные; HTTP-маппинг в одном месте (handlers); внешние вызовы — таймаут + повтор + circuit breaker; все webhook идемпотентны по внешнему ID.

### 8.3 Логирование и трассировка
Структурированные логи JSON, trace_id сквозной (заголовок → контекст → лог → событие). Уровни: error/warn/info.

### 8.4 Конфигурация
Только переменные окружения, валидируются при старте, падение при отсутствии обязательных.

### 8.5 Аутентификация и авторизация
… (ссылка на ADR и на раздел threat-model).

## 9. Архитектурные решения
- docs/decisions/ADR-001-stack.md
- docs/decisions/ADR-002-… .md

## 10. Требования к качеству

| NFR-ID | Сценарий качества (стимул → реакция → мера) | Архитектурный элемент |
|---|---|---|
| NFR-004 | 3000 RPS в пик → api обрабатывает без ошибок → ошибки < 0.1 % | api (stateless, 2 экземпляра), db (пул 50) |
| NFR-005 | POST /v1/orders → ответ → p95 < 400 мс | api, db (индекс orders(owner_id, created_at)) |
| NFR-008 | падение worker → события не теряются → доставка после рестарта | queue (JetStream, ack) |
| NFR-011 | смена правила скидок → правка одного модуля → ≤ 1 день | api/service/pricing |
| NFR-020 | данные в регионе X → все узлы в регионе X → аудит развёртывания | VM-1, VM-2 (раздел 7) |

## 11. Риски и технический долг
- docs/risks.md: R-003 (SLA службы доставки отсутствует) → компенсация: очередь + ручная обработка.
- docs/tech-debt.md: пусто на момент создания.
