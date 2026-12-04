# Пример сгенерированного профиля: Go + chi + pgx + PostgreSQL

## Содержание

- Файл: SKILL.md
- Файл: references/style.md
- Файл: references/anti-patterns.md
- Файл: references/testing.md
- Файл: configs/.golangci.yml
- Файл: scripts/check.sh
- Файл: configs/README.md (куда копировать)

Полное содержимое всех файлов `.claude/skills/stack-profile/` для стека из ADR-001 вида
«Go + chi + pgx + PostgreSQL 16 + контейнер на VM». Версии и даты ниже — иллюстрация формата: при генерации
каждая строка «Проверено» заполняется результатом реального вызова Context7 в день генерации, а не копируется отсюда.

---

## Файл: SKILL.md

```markdown
---
name: stack-profile
description: Используй при любом написании, изменении, ревью или тестировании кода в cmd/, internal/ и tests/ этого проекта — профиль задаёт версии (Go, chi, pgx), структуру каталогов, правила слоёв, обработку ошибок, логирование slog и единственный способ проверки scripts/check.sh. Триггеры: «реализуй T-NNN», «ревью PR», «напиши тесты», «golangci-lint ругается». Не используй для выбора стека и для правки самого профиля (stack-profile-generator).
metadata:
  version: "1.0.0"
  stage: "4"
  agents: [implementer, reviewer, qa]
---

# Профиль стека: Go + chi + pgx + PostgreSQL

Сгенерирован stack-profile-generator 2026-10-29 из docs/decisions/ADR-001-stack.md и docs/03-architecture.md (раздел 5: контейнеры api, worker, db, queue).

## Когда применять
Перед первой строкой кода в задаче, перед ревью и перед запуском тестов. При конфликте привычки и профиля побеждает профиль; отклонение — только через ADR.

## Версии

| Библиотека | Версия | Назначение | Источник | Проверено |
|---|---|---|---|---|
| Go | 1.23.x (go.mod `go 1.23`) | язык/рантайм | Context7 /golang/go | 2026-10-29 |
| github.com/go-chi/chi/v5 | v5.1.x | HTTP-роутер, middleware | Context7 /go-chi/chi | 2026-10-29 |
| github.com/jackc/pgx/v5 | v5.7.x | драйвер PostgreSQL, пул pgxpool | Context7 /jackc/pgx | 2026-10-29 |
| github.com/pressly/goose/v3 | v3.22.x | миграции SQL | Context7 /pressly/goose | 2026-10-29 |
| log/slog | stdlib | структурированные логи | Context7 /golang/go (log/slog) | 2026-10-29 |
| github.com/nats-io/nats.go | v1.37.x | клиент NATS JetStream | Context7 /nats-io/nats.go | 2026-10-29 |
| github.com/go-playground/validator/v10 | v10.22.x | валидация DTO | Context7 /go-playground/validator | 2026-10-29 |
| github.com/testcontainers/testcontainers-go | v0.33.x (+ modules/postgres, modules/nats) | интеграционные тесты | Context7 /testcontainers/testcontainers-go | 2026-10-29 |
| golangci-lint | v1.61.x | линтер | Context7 /golangci/golangci-lint | 2026-10-29 |
| gofumpt | v0.7.x | форматтер (строже gofmt) | Context7 /mvdan/gofumpt | 2026-10-29 |
| govulncheck | latest stable | сканер уязвимостей | official docs pkg.go.dev/golang.org/x/vuln | 2026-10-29 |

## Структура проекта

```
cmd/
├── api/main.go              # контейнер api: композиция зависимостей, старт HTTP
└── worker/main.go           # контейнер worker: подписка на queue
internal/
├── domain/                  # сущности (Order, Customer, Payment), инварианты, доменные ошибки; без импортов из других слоёв
├── service/                 # бизнес-сценарии (FR-NNN), транзакции; зависит от domain и интерфейсов repo/publisher
│   └── pricing/             # правило скидок (NFR-011: один модуль)
├── repo/                    # реализации репозиториев на pgx; только SQL и маппинг строк
├── transport/
│   ├── http/                # chi-роутер, handlers, DTO, маппинг ошибок → HTTP
│   └── nats/                # publisher и consumer событий
├── platform/
│   ├── config/              # загрузка и валидация env
│   ├── logger/              # slog с маскированием полей
│   └── clock/               # интерфейс Clock (инъекция времени)
migrations/                  # goose SQL: NNNNN_name.sql
api/openapi.yaml             # контракт (замороженный, T-000)
tests/
├── integration/             # testcontainers: repo + http через реальный PostgreSQL
└── e2e/                     # walking skeleton и сквозные сценарии
```

## Правила слоёв

| Из \ В | transport | service | repo | domain | platform |
|---|---|---|---|---|---|
| transport | — | да | нет | да (типы) | да |
| service | нет | — | через интерфейс в service | да | clock, logger |
| repo | нет | нет | — | да | нет |
| domain | нет | нет | нет | — | нет |
| cmd/* | да | да | да (композиция) | да | да |

Интерфейсы репозиториев объявляются в `service` (потребителе), реализуются в `repo`. Проверяется `depguard` в .golangci.yml.

## Обработка ошибок
- Доменные ошибки — переменные-сентинели в `domain/errors.go` (`var ErrOrderNotFound = errors.New("order not found")`) и типы с полями для ошибок с данными.
- Оборачивание: `fmt.Errorf("service.CreateOrder: %w", err)` — префикс пакет.метод; `errors.Is`/`errors.As` для проверки.
- Маппинг на HTTP — только в `transport/http/errors.go`: одна функция `writeError(w, err)`; тело ответа — RFC 9457 `application/problem+json`.
- `panic` запрещён вне `main`; recover-middleware chi логирует и отвечает 500.
- Ошибки pgx: `pgconn.PgError` с кодом `23505` → `domain.ErrAlreadyExists`; `pgx.ErrNoRows` → `domain.ErrNotFound`. Маппинг в `repo`, не выше.

## Логирование
- Только `log/slog`, JSON handler, инстанс передаётся через конструкторы; `slog.SetDefault` вызывается один раз в `main`.
- Обязательные поля: `trace_id` (из заголовка `X-Request-ID` или сгенерирован middleware), `component`, `op`.
- Запрещённые поля (маскируются в `platform/logger`): `password`, `token`, `authorization`, `card`, `phone`, `email` (threat-model DF-01 I, DF-07 I).

| Событие | Уровень | Поля |
|---|---|---|
| входящий HTTP-запрос завершён | info | method, path, status, duration_ms, trace_id |
| внешний вызов провалился после повторов | error | provider, attempts, err |
| доменная ошибка 4xx | warn | op, err |

## Конфигурация
Только env через `platform/config.Load()`; структура с тегами `env:"DB_DSN,required"`; валидация при старте, отсутствующая обязательная переменная → лог error + exit 1 в `main`. Файлы `.env` — только локально, в `.gitignore`.

## Запрещено
- Пакетные переменные с состоянием (`var db *pgxpool.Pool`), `init()` с побочными эффектами (ловит `gochecknoglobals`, `gochecknoinits`).
- SQL вне `internal/repo`; доменная логика в `transport` (ловит `depguard` + ревью).
- `_ = err`, пустой `if err != nil {}` (ловит `errcheck`, `nilerr`).
- `panic`, `os.Exit`, `log.Fatal` вне `cmd/*/main.go` (ловит `forbidigo`).
- Конкатенация SQL-строк (ловит `gosec` G201/G202).
- `time.Now()` и `uuid.New()` в `service`/`domain` — только через `platform/clock` и инжектированный генератор (ловит `forbidigo`).
- `context.Background()` вне `main` и тестов (ловит `contextcheck`).
- Внешний HTTP-вызов без `http.Client{Timeout}` или контекста с дедлайном (ловит `bodyclose` частично + ревью).
- `//nolint` без `// причина, T-NNN` (ловит `nolintlint`).
- Любая проверка кода, кроме `scripts/check.sh`.

## Проверка
```
bash .claude/skills/stack-profile/scripts/check.sh          # полная
bash .claude/skills/stack-profile/scripts/check.sh --fast   # без интеграционных тестов
```
Exit ≠ 0 — задача не переходит в in_review.

## Так / не так
Так:
```go
func (s *OrderService) Create(ctx context.Context, cmd CreateOrder) (domain.Order, error) {
    order, err := domain.NewOrder(cmd.CustomerID, cmd.Items, s.clock.Now())
    if err != nil {
        return domain.Order{}, fmt.Errorf("service.OrderService.Create: %w", err)
    }
    if err := s.repo.Save(ctx, order); err != nil {
        return domain.Order{}, fmt.Errorf("service.OrderService.Create: %w", err)
    }
    return order, nil
}
```
Не так:
```go
var pool *pgxpool.Pool // глобальный пул

func CreateOrder(w http.ResponseWriter, r *http.Request) {
    _, err := pool.Exec(context.Background(), "INSERT INTO orders VALUES ('"+r.FormValue("id")+"')")
    if err != nil { panic(err) }
}
```
(глобальное состояние, SQL в handler, конкатенация, panic, Background-контекст.)

## Ворота
- `check.sh` без `--fast` → exit 0.
- Нет нарушений матрицы слоёв (`depguard` чист).
- Новая зависимость — только через перегенерацию профиля после ADR.

## Ссылки
- references/style.md, references/anti-patterns.md, references/testing.md, configs/.golangci.yml, configs/.gofumpt (нет конфига — флаги в check.sh).
```

---

## Файл: references/style.md

```markdown
# Стиль Go для проекта (выжимка Effective Go, Go Code Review Comments, Uber Go Style Guide — только то, что не ловит линтер)

Источник: Context7 /golang/go (doc/effective_go, wiki CodeReviewComments), /uber-go/guide; проверено 2026-10-29.

## 1. Принимай интерфейсы, возвращай структуры
Так:
```go
func NewOrderService(repo OrderRepo, clock clock.Clock, log *slog.Logger) *OrderService
```
Не так:
```go
func NewOrderService(repo *repo.PgOrderRepo) OrderServiceInterface
```

## 2. Интерфейс объявляет потребитель
Так: `service/ports.go`: `type OrderRepo interface { Save(ctx, domain.Order) error; Get(ctx, id) (domain.Order, error) }` — 2 метода, которые нужны сервису.
Не так: `repo/interface.go` с 14 методами «на будущее».

## 3. Контекст — первый параметр, никогда в структуре
Так: `func (r *PgOrderRepo) Get(ctx context.Context, id domain.OrderID) (domain.Order, error)`
Не так: `type PgOrderRepo struct { ctx context.Context }`

## 4. Ошибки: оборачивай с префиксом пакет.тип.метод, не дублируй слово «error»/«failed»
Так: `return fmt.Errorf("repo.PgOrderRepo.Get: %w", err)`
Не так: `return fmt.Errorf("error: failed to get order: %v", err)` (теряется цепочка `%w`, шум).

## 5. Конструкторы возвращают готовый объект или ошибку; нулевое значение структуры либо валидно, либо недоступно
Так: поля сервисов неэкспортируемые, создание только через `NewXxx`.
Не так: `svc := service.OrderService{}; svc.Repo = r` (частично инициализирован).

## 6. Таблично-управляемые тесты с `t.Run` и именами кейсов на русском/английском, но не `case1`
Так:
```go
cases := []struct{ name string; items []Item; wantErr error }{
    {"пустой заказ отклоняется", nil, domain.ErrEmptyOrder},
}
for _, tc := range cases { t.Run(tc.name, func(t *testing.T) { ... }) }
```

## 7. Именование
- Пакеты: короткие, единственное число, без `util`, `common`, `helpers`, `models` (`domain`, `repo`, `pricing`).
- Нет заикания: `repo.PgOrderRepo`, а не `repo.RepoOrderRepo`; `domain.Order`, а не `domain.DomainOrder`.
- Акронимы в одном регистре: `userID`, `HTTPClient`, `parseJSON`.
- Receiver — 1–2 буквы, одинаковые по всем методам типа.

## 8. Группировка импортов: stdlib / сторонние / внутренние (gofumpt + gci)

## 9. Структуры DTO транспорта отделены от domain: `transport/http/dto.go` с тегами `json` и `validate`; domain без тегов.

## 10. Не возвращай `nil, nil`; не используй голые `return` в функциях с именованными результатами.

## 11. Горутины: каждая запущенная горутина имеет владельца, который дождётся её (`errgroup.Group` или `sync.WaitGroup`), и получает `ctx`.
Не так: `go func() { worker.Run() }()` в `main` без отмены и ожидания.

## 12. Размеры: функция ≤ 60 строк (`funlen`), файл ≤ 500 строк, цикломатическая сложность ≤ 15 (`gocyclo`).
```

---

## Файл: references/anti-patterns.md

```markdown
# Анти-паттерны стека Go + chi + pgx

Базовые 20 из stack-profile-generator/references/anti-patterns-base.md + специфичные для библиотек (источник: документация через Context7, проверено 2026-10-29).

| # | Анти-паттерн | Почему | Замена | Ловит |
|---|---|---|---|---|
| G1 | `pgxpool.New` в каждом запросе / `pgx.Connect` вместо пула | исчерпание соединений | один `*pgxpool.Pool` создаётся в `main`, передаётся в repo | ревью + `gochecknoglobals` косвенно |
| G2 | `pool.Query` без `rows.Close()` / без проверки `rows.Err()` | утечка соединения, потеря ошибки | `pgx.CollectRows(rows, pgx.RowToStructByName[T])` или `defer rows.Close(); ...; rows.Err()` | `rowserrcheck`, `sqlclosecheck` |
| G3 | `Scan` в позиционные поля при `SELECT *` | ломается при добавлении колонки | явный список колонок + `RowToStructByName` | ревью |
| G4 | Транзакция без `defer tx.Rollback(ctx)` | висящая транзакция при панике/ошибке | `tx, err := pool.Begin(ctx); defer tx.Rollback(ctx); ...; tx.Commit(ctx)` | ревью |
| G5 | `chi.URLParam` парсится в handler без валидации типа | 500 вместо 400 | парсинг в `dto.go` → `domain.ParseOrderID` → 400 при ошибке | ревью |
| G6 | Middleware chi регистрируется после маршрутов (`r.Use` после `r.Get`) | chi паникует при старте | все `r.Use` до маршрутов; группы через `r.Group`/`r.Route` | обнаруживается e2e-тестом старта |
| G7 | `http.DefaultClient` для внешних вызовов | нет таймаута | `&http.Client{Timeout: 5 * time.Second}` в `platform` + контекст | `forbidigo` (`http.DefaultClient`) |
| G8 | `json.NewDecoder(r.Body).Decode` без `DisallowUnknownFields` и лимита тела | mass assignment, DoS (threat-model DF-01 T/D) | `http.MaxBytesReader(w, r.Body, 64<<10)` + `DisallowUnknownFields()` | ревью |
| G9 | Публикация в NATS до коммита транзакции | событие о несохранённом заказе | publish после `Commit`; при падении между — outbox (ADR-002 отверг, принят риск R-012) | ревью |
| G10 | NATS consumer без явного `msg.Ack()`/`Nak()` и без `MaxDeliver` | бесконечные повторы poison message | durable consumer, `AckExplicit`, `MaxDeliver: 5`, DLQ stream | ревью |
| G11 | `slog.Info("msg", "user", user)` — структура целиком в лог | персональные данные в логах (DF-01 I) | только ID: `slog.String("user_id", user.ID.String())` | `platform/logger` маскирует известные ключи; ревью |
| G12 | `t.Fatal` внутри горутины в тесте | тест зависает/паникует | `t.Error` + канал/`errgroup` | `testifylint`/`govet` частично |
| G13 | Общая БД между параллельными тест-пакетами без изоляции | флаки | контейнер на пакет (`TestMain`) + `TRUNCATE` или схема на тест | ревью |
| G14 | Мок `pgxpool.Pool` через интерфейс-обёртку для тестов repo | тест не проверяет SQL | repo тестируется только интеграционно (testcontainers); мокается интерфейс `service.OrderRepo` | ревью |
| G15 | `init()` для регистрации маршрутов/миграций | скрытый порядок | явная функция `NewRouter(deps)`; goose миграции — файлы, `goose.Up` в `main`/тестах | `gochecknoinits` |
| G16 | `context.WithTimeout` без `defer cancel()` | утечка таймера | всегда `defer cancel()` | `govet lostcancel` |
| G17 | Сравнение ошибок `err == pgx.ErrNoRows` после оборачивания | не сработает | `errors.Is(err, pgx.ErrNoRows)` | `errorlint` |
| G18 | `//nolint:all` или без правила и причины | обход профиля | `//nolint:gosec // G404: не криптографический rand, T-042` | `nolintlint` |
```

---

## Файл: references/testing.md

```markdown
# Тестовый профиль по библиотекам

## Пирамида и доли
- unit (domain, service с моками портов, pricing): ≥ 60 % тестов, запуск < 10 с.
- integration (repo против PostgreSQL в testcontainers; http handlers через `httptest` с реальным роутером и реальным repo): ~ 30 %.
- e2e (walking skeleton: `cmd/api` поднимается целиком, запросы через HTTP, NATS в контейнере): ≤ 10 %, по одному на критичный FR.
- Покрытие: `COVERAGE_MIN=75` (NFR-011 сопровождаемость), считается по `internal/...` без `cmd/`.

## Именование и расположение
- Unit — рядом с кодом: `internal/service/order_test.go`, пакет `service_test` (внешний, тестирует публичный API).
- Integration — `tests/integration/<слой>_test.go`, build tag `//go:build integration`.
- e2e — `tests/e2e/`, tag `e2e`.
- Имена: `TestOrderService_Create_RejectsEmptyOrder`; кейсы таблиц — читаемые фразы.

## Что считается интеграционным тестом
Тест, который использует реальный PostgreSQL, NATS или HTTP-сервер. Все остальное — unit. Интеграционные не мокают инфраструктуру.

## Команды
```
go test ./internal/... -race -coverprofile=cover.out                  # unit
go test -tags=integration ./tests/integration/... -race               # integration
go test -tags=e2e ./tests/e2e/...                                     # e2e
```

---

### testing (stdlib) — Go 1.23
Источник: Context7 /golang/go (pkg testing), проверено 2026-10-29.
Рекомендация документации: таблично-управляемые тесты с `t.Run`; `t.Parallel()` в подтестах без общего состояния; `t.Cleanup` вместо ручного teardown; `t.TempDir()` для файлов; `-race` всегда.
Что мокать: порты сервиса (интерфейсы `OrderRepo`, `Publisher`, `Clock`) — ручные фейки в `internal/service/mocks_test.go`, без кодогенерации.
Что не мокать: `domain` (чистые функции), валидатор.
Типичные ошибки: захват переменной цикла в `t.Parallel` (в Go ≥ 1.22 безопасно, но `tc := tc` не нужен и ловится `copyloopvar`); `t.Fatal` из горутины; тест без утверждений.
Пример:
```go
package service_test

func TestOrderService_Create(t *testing.T) {
    t.Parallel()
    cases := []struct {
        name    string
        items   []domain.Item
        wantErr error
    }{
        {"пустой заказ отклоняется", nil, domain.ErrEmptyOrder},
        {"заказ с позицией сохраняется", []domain.Item{{SKU: "A", Qty: 1, Price: 100}}, nil},
    }
    for _, tc := range cases {
        t.Run(tc.name, func(t *testing.T) {
            t.Parallel()
            repo := &fakeOrderRepo{}
            svc := service.NewOrderService(repo, clock.Fixed(time.Date(2026, 1, 1, 0, 0, 0, 0, time.UTC)), slog.New(slog.DiscardHandler))
            _, err := svc.Create(context.Background(), service.CreateOrder{CustomerID: "c1", Items: tc.items})
            if !errors.Is(err, tc.wantErr) {
                t.Fatalf("err = %v, want %v", err, tc.wantErr)
            }
            if tc.wantErr == nil && len(repo.saved) != 1 {
                t.Fatalf("saved = %d, want 1", len(repo.saved))
            }
        })
    }
}
```

### net/http/httptest — Go 1.23
Источник: Context7 /golang/go (pkg net/http/httptest), проверено 2026-10-29.
Рекомендация: `httptest.NewRecorder()` + реальный `chi.Router` для тестов handlers (без сети); `httptest.NewServer` — только для e2e и для фейков внешних систем (платёжный провайдер, служба доставки).
Что мокать: внешние системы — `httptest.NewServer` с нужными ответами и проверкой полученного тела/подписи.
Что не мокать: роутер chi, middleware, JSON-кодирование.
Типичные ошибки: не вызывать `defer srv.Close()`; проверять только статус без тела; передавать `nil` body в POST.
Пример:
```go
func TestCreateOrderHandler_Returns201(t *testing.T) {
    t.Parallel()
    svc := service.NewOrderService(&fakeOrderRepo{}, clock.Fixed(now), slog.New(slog.DiscardHandler))
    r := httpx.NewRouter(httpx.Deps{Orders: svc, Log: slog.New(slog.DiscardHandler)})

    body := strings.NewReader(`{"customer_id":"c1","items":[{"sku":"A","qty":1}]}`)
    req := httptest.NewRequest(http.MethodPost, "/v1/orders", body)
    req.Header.Set("Content-Type", "application/json")
    rec := httptest.NewRecorder()

    r.ServeHTTP(rec, req)

    if rec.Code != http.StatusCreated {
        t.Fatalf("status = %d, body = %s", rec.Code, rec.Body.String())
    }
    var resp struct{ ID string `json:"id"` }
    if err := json.NewDecoder(rec.Body).Decode(&resp); err != nil || resp.ID == "" {
        t.Fatalf("bad body: %s", rec.Body.String())
    }
}
```

### go-chi/chi v5.1
Источник: Context7 /go-chi/chi, проверено 2026-10-29.
Рекомендация: роутер — обычный `http.Handler`, тестируется через `httptest` без запуска сервера; `chi.NewRouteContext()` + `context.WithValue(ctx, chi.RouteCtxKey, rctx)` только если handler тестируется в обход роутера (не рекомендуется — теряется проверка маршрутов). Middleware тестируются как функции `func(http.Handler) http.Handler` с `httptest`.
Что мокать: ничего из chi.
Что не мокать: роутер, `chi.URLParam` — проходить через реальный маршрут.
Типичные ошибки: тест handler напрямую без роутера → `chi.URLParam` возвращает "" ; `r.Use` после маршрутов паникует при старте — ловится e2e-тестом `TestRouterBuilds`.
Пример: см. httptest выше; для middleware:
```go
func TestRequestID_SetsHeader(t *testing.T) {
    h := middleware.RequestID(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
        if middleware.GetReqID(r.Context()) == "" { t.Error("empty request id") }
    }))
    rec := httptest.NewRecorder()
    h.ServeHTTP(rec, httptest.NewRequest(http.MethodGet, "/", nil))
}
```

### jackc/pgx v5.7
Источник: Context7 /jackc/pgx, проверено 2026-10-29.
Рекомендация документации: репозитории тестируются против реального PostgreSQL; pgx не предоставляет моков, а сторонние (pgxmock) проверяют текст SQL, а не поведение БД — не использовать. Использовать `pgxpool`, `pgx.CollectRows`, именованные аргументы `pgx.NamedArgs` при ≥ 4 параметрах.
Что мокать: ничего на уровне драйвера. Интерфейс `service.OrderRepo` мокается в unit-тестах сервиса.
Что не мокать: пул, запросы, транзакции, маппинг ошибок `pgconn.PgError`.
Типичные ошибки: общий пул между параллельными тестами без изоляции → используй одну БД на пакет и `TRUNCATE ... RESTART IDENTITY CASCADE` в `t.Cleanup`, или транзакцию на тест с откатом (тогда repo принимает `pgx.Tx`-совместимый интерфейс `DBTX`); забытый `rows.Close()`; `QueryRow` без обработки `pgx.ErrNoRows`.
Пример (tests/integration/order_repo_test.go):
```go
//go:build integration

var pool *pgxpool.Pool

func TestMain(m *testing.M) {
    ctx := context.Background()
    pg, err := postgres.Run(ctx, "postgres:16-alpine",
        postgres.WithDatabase("app"), postgres.WithUsername("app"), postgres.WithPassword("app"),
        testcontainers.WithWaitStrategy(wait.ForLog("database system is ready to accept connections").WithOccurrence(2)))
    if err != nil { log.Fatal(err) }
    dsn, _ := pg.ConnectionString(ctx, "sslmode=disable")
    pool, err = pgxpool.New(ctx, dsn)
    if err != nil { log.Fatal(err) }
    if err := migrate.Up(ctx, pool, "../../migrations"); err != nil { log.Fatal(err) } // обёртка над goose
    code := m.Run()
    pool.Close(); _ = pg.Terminate(ctx)
    os.Exit(code)
}

func TestPgOrderRepo_SaveAndGet(t *testing.T) {
    ctx := context.Background()
    t.Cleanup(func() { _, _ = pool.Exec(ctx, "TRUNCATE orders, order_items RESTART IDENTITY CASCADE") })
    r := repo.NewPgOrderRepo(pool)
    order := domain.MustOrder("o1", "c1", []domain.Item{{SKU: "A", Qty: 2, Price: 50}}, time.Now())

    if err := r.Save(ctx, order); err != nil { t.Fatal(err) }
    got, err := r.Get(ctx, order.ID)
    if err != nil { t.Fatal(err) }
    if got.Total() != 100 { t.Fatalf("total = %d, want 100", got.Total()) }

    _, err = r.Get(ctx, "missing")
    if !errors.Is(err, domain.ErrNotFound) { t.Fatalf("err = %v, want ErrNotFound", err) }
}
```

### testcontainers-go v0.33 (+ modules/postgres, modules/nats)
Источник: Context7 /testcontainers/testcontainers-go, проверено 2026-10-29.
Рекомендация: модуль `modules/postgres` с `postgres.Run(ctx, image, opts...)`; wait-стратегия по логу с `WithOccurrence(2)` (PostgreSQL перезапускается при инициализации); один контейнер на тест-пакет через `TestMain`; `Terminate` в конце; для скорости — `postgres.WithSQLDriver`/снапшоты (`Snapshot`/`Restore`) между тестами.
Что мокать: ничего.
Что не мокать: контейнер и есть реальная зависимость.
Типичные ошибки: контейнер на каждый тест (медленно, ~2 с); отсутствие wait-стратегии → `connection refused`; забытый `Terminate` → мусор контейнеров; запуск без Docker в CI — проверять `DOCKER_HOST`/`TESTCONTAINERS_RYUK_DISABLED` в check.sh, не пропускать тесты молча.
Пример для NATS:
```go
nc, err := natsmod.Run(ctx, "nats:2.10-alpine", natsmod.WithArgument("jetstream", ""))
uri, _ := nc.ConnectionString(ctx)
```

### pressly/goose v3.22
Источник: Context7 /pressly/goose, проверено 2026-10-29.
Рекомендация: миграции — SQL-файлы с `-- +goose Up` / `-- +goose Down`; применяются в интеграционных тестах через `goose.NewProvider(goose.DialectPostgres, db, fs)` + `provider.Up(ctx)` на пустую БД; тест `TestMigrations_UpDownUp` проверяет обратимость.
Что мокать: ничего.
Типичные ошибки: миграция с данными (бизнес-логика) — запрещено; отсутствие `Down`; порядковый конфликт номеров в параллельных ветках — использовать timestamp-имена `20261029120000_create_orders.sql`.

### nats-io/nats.go v1.37 (JetStream)
Источник: Context7 /nats-io/nats.go, проверено 2026-10-29.
Рекомендация: тестировать publisher/consumer против реального NATS в контейнере (см. testcontainers); для unit-тестов сервиса — интерфейс `Publisher` с фейком. Consumer — durable, `AckExplicit`, тест на повторную доставку при `Nak`.
Что мокать: интерфейс `service.Publisher` в unit; сам NATS — нет.
Типичные ошибки: тест завершается до доставки сообщения — ждать через канал с таймаутом `select { case <-got: case <-time.After(5*time.Second): t.Fatal }`; не очищать stream между тестами.

### go-playground/validator v10.22
Источник: Context7 /go-playground/validator, проверено 2026-10-29.
Рекомендация: один `*validator.Validate` на приложение (создаётся в `transport/http`, передаётся в handlers); тесты DTO — таблица «вход → ожидаемые поля с ошибкой» через `validator.ValidationErrors` и `FieldError.Field()`.
Что не мокать: валидатор.
Типичные ошибки: `validator.New()` в каждом запросе (дорого — кэширует структуры); проверка только «есть ошибка», без поля.

### log/slog — Go 1.23
Источник: Context7 /golang/go (pkg log/slog), проверено 2026-10-29.
Рекомендация: в тестах — `slog.New(slog.DiscardHandler)` (Go ≥ 1.24) или `slog.New(slog.NewTextHandler(io.Discard, nil))`; для проверки факта логирования — собственный handler, пишущий в `bytes.Buffer`, или `slog.NewJSONHandler(&buf, nil)` и разбор JSON. Тест маскирования: ключ `password` → значение `***`.
Что мокать: ничего; логгер инжектируется.
Типичные ошибки: `slog.SetDefault` в тестах (глобальное состояние, гонки при `t.Parallel`).

### golangci-lint v1.61 / gofumpt v0.7 / govulncheck
Источник: Context7 /golangci/golangci-lint, /mvdan/gofumpt; official docs golang.org/x/vuln; проверено 2026-10-29.
Запускаются только из `scripts/check.sh`. Тесты линтера не пишутся; изменение `.golangci.yml` — через перегенерацию профиля.
```

---

## Файл: configs/.golangci.yml

```yaml
# Копируется в корень репозитория. Источник правил: references/style.md, references/anti-patterns.md.
run:
  timeout: 5m
  tests: true
  build-tags: [integration, e2e]

linters:
  disable-all: true
  enable:
    - errcheck
    - govet
    - staticcheck
    - unused
    - ineffassign
    - gosimple
    - gofumpt
    - gci
    - goimports
    - revive
    - gocritic
    - gosec
    - errorlint
    - nilerr
    - rowserrcheck
    - sqlclosecheck
    - bodyclose
    - contextcheck
    - copyloopvar
    - depguard
    - forbidigo
    - gochecknoglobals
    - gochecknoinits
    - funlen
    - gocyclo
    - nolintlint
    - testifylint
    - thelper
    - tparallel
    - unparam
    - wrapcheck

linters-settings:
  funlen:
    lines: 60
    statements: 40
  gocyclo:
    min-complexity: 15
  gci:
    sections: [standard, default, prefix(<module-path>)]
  nolintlint:
    require-explanation: true
    require-specific: true
  wrapcheck:
    ignoreSigs: ["fmt.Errorf("]
    ignorePackageGlobs: ["<module-path>/internal/domain"]
  forbidigo:
    forbid:
      - p: '^panic$'
        msg: "panic запрещён вне main (anti-patterns #6)"
      - p: '^os\.Exit$'
        msg: "os.Exit только в cmd/*/main.go"
      - p: '^log\.(Fatal|Fatalf|Fatalln|Print|Printf|Println)$'
        msg: "используй slog через инжектированный логгер"
      - p: '^fmt\.Print(ln|f)?$'
        msg: "вывод в stdout только через slog"
      - p: '^http\.DefaultClient$'
        msg: "клиент без таймаута (anti-patterns G7)"
      - p: '^time\.Now$'
        pkg: '^<module-path>/internal/(domain|service)'
        msg: "время только через platform/clock (anti-patterns #20)"
      - p: '^context\.Background$'
        pkg: '^<module-path>/internal/'
        msg: "контекст приходит снаружи (anti-patterns G-ctx)"
    analyze-types: true
  depguard:
    rules:
      domain:
        files: ["**/internal/domain/**"]
        deny:
          - pkg: "<module-path>/internal/service"
            desc: "domain не импортирует service"
          - pkg: "<module-path>/internal/repo"
            desc: "domain не импортирует repo"
          - pkg: "<module-path>/internal/transport"
            desc: "domain не импортирует transport"
          - pkg: "github.com/jackc/pgx"
            desc: "domain не знает о БД"
          - pkg: "net/http"
            desc: "domain не знает о HTTP"
      service:
        files: ["**/internal/service/**"]
        deny:
          - pkg: "<module-path>/internal/repo"
            desc: "service зависит от интерфейсов, не от repo"
          - pkg: "<module-path>/internal/transport"
            desc: "service не импортирует transport"
          - pkg: "github.com/jackc/pgx"
            desc: "SQL только в repo"
          - pkg: "net/http"
            desc: "HTTP только в transport"
      repo:
        files: ["**/internal/repo/**"]
        deny:
          - pkg: "<module-path>/internal/service"
            desc: "repo не импортирует service"
          - pkg: "<module-path>/internal/transport"
            desc: "repo не импортирует transport"
      transport:
        files: ["**/internal/transport/**"]
        deny:
          - pkg: "<module-path>/internal/repo"
            desc: "transport не обращается к repo напрямую"
          - pkg: "github.com/jackc/pgx"
            desc: "SQL только в repo"
  gosec:
    excludes: []
  revive:
    rules:
      - name: exported
        arguments: [checkPrivateReceivers, disableStutteringCheck]
      - name: unused-parameter
      - name: context-as-argument
      - name: error-strings
      - name: error-naming
      - name: receiver-naming
      - name: var-naming

issues:
  exclude-use-default: false
  max-issues-per-linter: 0
  max-same-issues: 0
  exclude-rules:
    - path: _test\.go
      linters: [funlen, gochecknoglobals, wrapcheck, forbidigo]
    - path: cmd/.*/main\.go
      linters: [forbidigo, gochecknoglobals]
```

---

## Файл: scripts/check.sh

```bash
#!/usr/bin/env bash
# Единственный разрешённый способ проверки кода на этапах 4–5.
# Использование: bash .claude/skills/stack-profile/scripts/check.sh [--fast]
set -euo pipefail
cd "$(dirname "$0")/../../../.."

FAST=0
[[ "${1:-}" == "--fast" ]] && FAST=1
COVERAGE_MIN=75   # NFR-011
MODULE="$(go list -m)"

step() { echo; echo "==> $1"; }
fail() { echo; echo "FAIL: $1"; exit 1; }

step "format (gofumpt -l)"
unformatted="$(gofumpt -l . || true)"
if [[ -n "$unformatted" ]]; then
  echo "$unformatted"
  fail "format: файлы не отформатированы (gofumpt -w .)"
fi

step "lint (golangci-lint)"
golangci-lint run ./... || fail "lint"

step "types (go vet, go build)"
go vet ./... || fail "vet"
go build ./... || fail "build"

step "unit (go test -race internal/...)"
go test ./internal/... -race -count=1 -coverprofile=cover.out -covermode=atomic || fail "unit"

if [[ $FAST -eq 0 ]]; then
  step "integration (testcontainers)"
  docker info >/dev/null 2>&1 || fail "integration: Docker недоступен (нужен для testcontainers)"
  go test -tags=integration ./tests/integration/... -race -count=1 -coverprofile=cover.integration.out -coverpkg="$MODULE/internal/..." || fail "integration"
  step "e2e"
  go test -tags=e2e ./tests/e2e/... -count=1 || fail "e2e"
else
  echo "SKIPPED integration (--fast)"
fi

step "coverage (>= ${COVERAGE_MIN}%)"
if [[ $FAST -eq 0 && -f cover.integration.out ]]; then
  # объединение профилей: заголовок из первого, строки из обоих
  { head -n1 cover.out; tail -q -n +2 cover.out cover.integration.out; } > cover.merged.out
  prof=cover.merged.out
else
  prof=cover.out
fi
cov="$(go tool cover -func="$prof" | awk '/^total:/ {gsub("%","",$3); print int($3)}')"
echo "coverage: ${cov}%"
(( cov >= COVERAGE_MIN )) || fail "coverage ${cov}% < ${COVERAGE_MIN}%"

if [[ -f api/openapi.yaml ]]; then
  step "contract (openapi.yaml)"
  if command -v oapi-codegen >/dev/null 2>&1 && [[ -f api/oapi-codegen.yaml ]]; then
    tmp="$(mktemp)"
    oapi-codegen -config api/oapi-codegen.yaml api/openapi.yaml > "$tmp" || fail "contract: генерация"
    diff -q "$tmp" internal/transport/http/gen/api.gen.go >/dev/null || fail "contract: internal/transport/http/gen/api.gen.go расходится с api/openapi.yaml (перегенерируй)"
    rm -f "$tmp"
  else
    python3 -c 'import sys,yaml' 2>/dev/null && python3 - <<'PY' || echo "contract: валидатор OpenAPI не установлен — проверь в CI"
import yaml, sys
d = yaml.safe_load(open("api/openapi.yaml", encoding="utf-8"))
assert str(d.get("openapi","")).startswith("3."), "openapi должен быть 3.x"
assert d.get("paths"), "нет paths"
print("openapi.yaml: структура валидна")
PY
  fi
fi

step "deps (govulncheck)"
govulncheck ./... || fail "deps: найдены уязвимости"

echo
echo "OK: all checks passed"
```

---

## Файл: configs/README.md (куда копировать)

```
.golangci.yml  → корень репозитория
gofumpt — конфига нет, флаги в check.sh (-extra не используется)
go.mod: директива `go 1.23`, `toolchain` фиксирован
```
