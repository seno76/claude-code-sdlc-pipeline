---
id: T-012
status: ready
owner: implementer
requirements: [FR-012, NFR-005]
depends_on: [T-000, T-001]
branch: feat/T-012-create-order
pr: null
review_rounds: 0
started: null
finished: null
estimate_h: 6
progress: 0
story: US-012
epic: EP-03
---

# T-012: Оформление заказа через POST /v1/orders

## Цель
Покупатель оформляет заказ из корзины (FR-012); ответ укладывается в p95 < 400 мс (NFR-005). Сквозной срез: HTTP → service → repo → db → событие OrderCreated.

## Контракт
- `POST /v1/orders` — `api/openapi.yaml#/paths/~1v1~1orders/post` (заморожен в T-000): вход `OrderIn {customer_id, items[{sku, qty}]}`, выход `201 OrderOut {id, status, total}`; ошибки `400 problem+json` (пустые items), `404` (неизвестный sku).
- Событие `OrderCreated v1` — `api/events/order-created.v1.json` (T-000).
- Таблицы `orders`, `order_items` — миграция `migrations/20261029120000_orders.sql` (T-000).
- Сигнатура сервиса: `OrderService.Create(ctx, CreateOrder) (domain.Order, error)`.

## Файлы
- internal/domain/order.go (создать): Order, Item, инварианты, ErrEmptyOrder
- internal/service/order.go (создать): OrderService.Create, порт OrderRepo
- internal/repo/order_pg.go (создать): PgOrderRepo.Save
- internal/transport/http/orders.go (создать): handler POST /v1/orders, DTO
- internal/transport/nats/publisher.go (изменить): метод PublishOrderCreated
- tests/integration/order_repo_test.go (создать)
- tests/integration/http_orders_test.go (создать)

## Приёмка
Закрывает: US-012 сц. 1, 2

```gherkin
Сценарий: успешное оформление заказа
  Дано покупатель c1 и каталог с sku A (100) и B (50)
  Когда POST /v1/orders {"customer_id":"c1","items":[{"sku":"A","qty":2},{"sku":"B","qty":1}]}
  Тогда ответ 201 с полями id, status="created", total=250
  И в orders одна строка, в order_items две
  И в queue опубликовано событие OrderCreated с этим id

Сценарий: пустой заказ отклоняется
  Дано покупатель c1
  Когда POST /v1/orders с items=[]
  Тогда ответ 400 application/problem+json с type="empty-order"
  И в orders нет новых строк

Сценарий: задержка (NFR-005)
  Дано предзаполнение 10 000 заказов
  Когда 100 последовательных POST /v1/orders
  Тогда p95 < 400 мс (замер в tests/e2e/latency_test.go)
```

## Не входит
- Оплата заказа и обработка webhook — T-014.
- Отмена и возврат — T-018.
- Скидки (pricing) — T-015; здесь total = Σ price×qty без скидок.
- UI формы заказа — T-021.

## Зависит от
- T-000: контракт openapi.yaml, схема события, миграция orders.
- T-001: walking skeleton (роутер, пул, publisher, check.sh проходит).

## Questions
- Q-12.1: при неизвестном sku — 404 или 422? Текущее решение: 404 по openapi.yaml; подтвердить у аналитика (docs/tech-debt.md (раздел «Находки») F-031).

## MCP-инструменты
- Context7: `/jackc/pgx` (CollectRows), `/go-chi/chi` (render/decode) — при расхождении с профилем стека фиксировать в tasks/T-012.md.
- Нет браузерных инструментов.
