# Пример сгенерированного профиля: Python + FastAPI + SQLAlchemy (async) + PostgreSQL

## Содержание

- Файл: SKILL.md
- Файл: references/style.md
- Файл: references/anti-patterns.md
- Файл: references/testing.md
- Файл: configs/ruff.toml
- Файл: configs/mypy.ini
- Файл: configs/pytest.ini
- Файл: scripts/check_layers.py
- Файл: scripts/check.sh
- Файл: configs/README.md (куда копировать)

Полное содержимое всех файлов `.claude/skills/stack-profile/` для стека из ADR-001 вида
«Python 3.12 + FastAPI + SQLAlchemy 2 async + asyncpg + PostgreSQL 16 + контейнер». Версии и даты — иллюстрация
формата: при генерации каждая строка «Проверено» заполняется результатом реального вызова Context7.

---

## Файл: SKILL.md

```markdown
---
name: stack-profile
description: Используй при любом написании, изменении, ревью или тестировании кода в src/ и tests/ этого проекта — профиль задаёт версии (Python, FastAPI, SQLAlchemy, pydantic), структуру пакетов, правила слоёв, обработку ошибок, логирование structlog и единственный способ проверки scripts/check.sh. Триггеры: «реализуй T-NNN», «ревью PR», «напиши тесты», «ruff/mypy ругается». Не используй для выбора стека и для правки самого профиля (stack-profile-generator).
metadata:
  version: "1.0.0"
  stage: "4"
  agents: [implementer, reviewer, qa]
---

# Профиль стека: Python + FastAPI + SQLAlchemy + PostgreSQL

Сгенерирован stack-profile-generator 2026-10-29 из docs/decisions/ADR-001-stack.md и docs/03-architecture.md (раздел 5: api, worker, db, queue).

## Когда применять
Перед первой строкой кода в задаче, перед ревью и перед запуском тестов. Отклонение от профиля — только через ADR.

## Версии

| Библиотека | Версия | Назначение | Источник | Проверено |
|---|---|---|---|---|
| Python | 3.12.x | рантайм | Context7 /python/cpython | 2026-10-29 |
| fastapi | 0.115.x | HTTP-фреймворк | Context7 /fastapi/fastapi | 2026-10-29 |
| uvicorn[standard] | 0.32.x | ASGI-сервер | Context7 /encode/uvicorn | 2026-10-29 |
| pydantic | 2.9.x | DTO, валидация | Context7 /pydantic/pydantic | 2026-10-29 |
| pydantic-settings | 2.6.x | конфигурация из env | Context7 /pydantic/pydantic-settings | 2026-10-29 |
| sqlalchemy[asyncio] | 2.0.x | ORM Core/ORM 2.0 style, async | Context7 /sqlalchemy/sqlalchemy | 2026-10-29 |
| asyncpg | 0.30.x | драйвер PostgreSQL | Context7 /magicstack/asyncpg | 2026-10-29 |
| alembic | 1.13.x | миграции | Context7 /sqlalchemy/alembic | 2026-10-29 |
| httpx | 0.27.x | HTTP-клиент (внешние системы и тесты) | Context7 /encode/httpx | 2026-10-29 |
| nats-py | 2.9.x | клиент NATS JetStream | Context7 /nats-io/nats.py | 2026-10-29 |
| structlog | 24.4.x | структурированные логи | Context7 /hynek/structlog | 2026-10-29 |
| pytest | 8.3.x | тесты | Context7 /pytest-dev/pytest | 2026-10-29 |
| pytest-asyncio | 0.24.x | async-тесты | Context7 /pytest-dev/pytest-asyncio | 2026-10-29 |
| pytest-cov | 5.0.x | покрытие | Context7 /pytest-dev/pytest-cov | 2026-10-29 |
| testcontainers[postgres] | 4.8.x | интеграционные тесты | Context7 /testcontainers/testcontainers-python | 2026-10-29 |
| respx | 0.21.x | мок внешних HTTP (httpx) | Context7 /lundberg/respx | 2026-10-29 |
| ruff | 0.7.x | линтер + форматтер | Context7 /astral-sh/ruff | 2026-10-29 |
| mypy | 1.13.x | типы (strict) | Context7 /python/mypy | 2026-10-29 |
| pip-audit | 2.7.x | сканер уязвимостей | Context7 /pypa/pip-audit | 2026-10-29 |
| uv | 0.4.x | управление зависимостями, lock | Context7 /astral-sh/uv | 2026-10-29 |

## Структура проекта

```
src/app/
├── main.py                  # контейнер api: create_app(), композиция зависимостей через lifespan
├── worker.py                # контейнер worker: подписка на queue
├── domain/                  # dataclasses/модели домена, инварианты, доменные исключения; без импортов из других слоёв
├── service/                 # бизнес-сценарии (FR-NNN), транзакции (UnitOfWork); зависит от domain и Protocol-портов
│   └── pricing.py           # правило скидок (NFR-011: один модуль)
├── repo/                    # реализации портов на SQLAlchemy; только запросы и маппинг
│   └── tables.py            # Table/mapped_class объявления
├── transport/
│   ├── http/                # APIRouter-ы, схемы pydantic (DTO), маппинг исключений → HTTP, deps.py (Depends)
│   └── nats/                # publisher и consumer
├── platform/
│   ├── config.py            # Settings (pydantic-settings)
│   ├── logging.py           # structlog с маскированием
│   ├── db.py                # engine/sessionmaker фабрики (создаются в lifespan)
│   └── clock.py             # Protocol Clock
migrations/                  # alembic
api/openapi.yaml             # контракт (замороженный, T-000); сверяется с app.openapi()
tests/
├── unit/                    # service, domain, pricing; порты — фейки
├── integration/             # repo и http через реальный PostgreSQL (testcontainers)
└── e2e/                     # walking skeleton
```

## Правила слоёв

| Из \ В | transport | service | repo | domain | platform |
|---|---|---|---|---|---|
| transport | — | да | нет | да (типы) | да |
| service | нет | — | через Protocol в service/ports.py | да | clock, logging |
| repo | нет | нет | — | да | db |
| domain | нет | нет | нет | — | нет |
| main/worker | да | да | да (композиция) | да | да |

Проверяется `ruff` правилом `TID251` (banned-api) и `import-linter`-подобной проверкой в check.sh (`scripts/check_layers.py`).

## Обработка ошибок
- Доменные исключения — иерархия от `domain.errors.DomainError` (`OrderNotFound`, `EmptyOrder`, `AlreadyExists`) с полями.
- `service` не ловит `Exception`; ловит только конкретные типы и переупаковывает `sqlalchemy.exc.IntegrityError` → `AlreadyExists` в `repo`.
- Маппинг на HTTP — только в `transport/http/errors.py` через `app.add_exception_handler(DomainError, handler)`; тело — RFC 9457 `application/problem+json`. Голых `HTTPException` в service нет.
- Запрещены `except:` и `except Exception:` без `raise` (ruff `BLE001`, `E722`).
- `asyncio.CancelledError` не глотается.

## Логирование
- Только `structlog` через `platform/logging.get_logger(component)`; `logging.basicConfig` и `print` запрещены (ruff `T201`).
- Контекст запроса (`trace_id` из `X-Request-ID`) кладётся в `structlog.contextvars` в middleware.
- Маскируемые ключи: `password`, `token`, `authorization`, `card`, `phone`, `email` (threat-model DF-01 I, DF-07 I) — процессор в `platform/logging.py`.

| Событие | Уровень | Поля |
|---|---|---|
| HTTP-запрос завершён | info | method, path, status, duration_ms, trace_id |
| внешний вызов провалился после повторов | error | provider, attempts, error |
| доменная ошибка 4xx | warning | op, error |

## Конфигурация
`platform/config.Settings(BaseSettings)` с `model_config = SettingsConfigDict(env_prefix="APP_", frozen=True)`; обязательные поля без default → приложение не стартует при отсутствии переменной. Экземпляр создаётся один раз в `lifespan`, передаётся через `app.state`/Depends, не импортируется как глобальный объект.

## Запрещено
- Module-level объекты с состоянием: `engine = create_async_engine(...)`, `settings = Settings()` на уровне модуля (anti-patterns #1–2; ловит `scripts/check_layers.py` + ревью).
- Session/engine в handlers (SQL вне `repo`); доменная логика в роутерах (ловит `TID251`, ревью).
- `except:`/`except Exception` без `raise`; `pass` в except (ruff `E722`, `BLE001`, `S110`).
- `sys.exit`/`os._exit` вне `main.py`/`worker.py`; `assert` для валидации в проде (ruff `S101`).
- f-string/конкатенация в SQL (`text(f"...")`) (ruff `S608`).
- `datetime.now()`/`uuid4()` в `domain`/`service` — только через `platform/clock` и инжектированный генератор (ruff `DTZ`, `TID251`).
- Внешний HTTP без `timeout` (httpx по умолчанию 5 с — не отключать `timeout=None`); `requests` запрещён (`TID251`).
- `# noqa`/`# type: ignore` без кода правила и причины с T-NNN (ruff `PGH004`, `RUF100`).
- `Any` в публичных сигнатурах (mypy `disallow_any_explicit` в strict).
- Любая проверка кода, кроме `scripts/check.sh`.

## Проверка
```
bash .claude/skills/stack-profile/scripts/check.sh          # полная
bash .claude/skills/stack-profile/scripts/check.sh --fast   # без интеграционных тестов
```
Exit ≠ 0 — задача не переходит в in_review.

## Так / не так
Так:
```python
class OrderService:
    def __init__(self, uow: UnitOfWork, clock: Clock, log: BoundLogger) -> None:
        self._uow, self._clock, self._log = uow, clock, log

    async def create(self, cmd: CreateOrder) -> Order:
        order = Order.new(cmd.customer_id, cmd.items, now=self._clock.now())
        async with self._uow as uow:
            await uow.orders.save(order)
            await uow.commit()
        return order
```
Не так:
```python
engine = create_async_engine(os.environ["DB_DSN"])  # глобальное состояние, env при импорте

@router.post("/orders")
async def create_order(body: dict):               # dict вместо схемы, SQL в handler
    async with engine.begin() as conn:
        await conn.execute(text(f"INSERT INTO orders VALUES ('{body['id']}')"))
```

## Ворота
- `check.sh` без `--fast` → exit 0.
- `scripts/check_layers.py` чист.
- Новая зависимость — только через перегенерацию профиля после ADR; `uv.lock` обновлён.

## Ссылки
- references/style.md, references/anti-patterns.md, references/testing.md, configs/ruff.toml, configs/mypy.ini, configs/pytest.ini.
```

---

## Файл: references/style.md

```markdown
# Стиль Python для проекта (выжимка PEP 8, PEP 484/695, документации FastAPI и SQLAlchemy 2.0 — только то, что не ловит ruff/mypy)

Источник: Context7 /python/peps (PEP 8), /fastapi/fastapi (Bigger Applications, Dependencies, Testing), /sqlalchemy/sqlalchemy (2.0 ORM Querying Guide, asyncio), /pydantic/pydantic (v2 Models); проверено 2026-10-29.

## 1. Схемы pydantic — только в transport; domain — dataclasses/обычные классы
Так: `transport/http/schemas.py: class OrderIn(BaseModel): model_config = ConfigDict(extra="forbid", strict=True)` → маппинг в `domain.Order` в handler.
Не так: `domain/order.py: class Order(BaseModel)` (домен зависит от транспортной библиотеки; `extra="ignore"` по умолчанию пропускает лишние поля — mass assignment).

## 2. Зависимости FastAPI — через `Annotated` и фабрики в `deps.py`
Так:
```python
OrderSvc = Annotated[OrderService, Depends(get_order_service)]

@router.post("/orders", status_code=201, response_model=OrderOut)
async def create_order(body: OrderIn, svc: OrderSvc) -> OrderOut: ...
```
Не так: импорт сервиса как глобального объекта внутри роутера.

## 3. Один `APIRouter` на ресурс, подключение в `create_app()`; никаких декораторов на `app` в модулях роутеров

## 4. `response_model` явно у каждого эндпоинта; возвращаемый тип функции совпадает с ним

## 5. SQLAlchemy 2.0 style: `select()` + `session.execute()`/`scalars()`, никаких `session.query()`
Так: `result = await session.scalars(select(OrderRow).where(OrderRow.id == order_id))`
Не так: `session.query(OrderRow).filter_by(id=order_id).first()` (legacy 1.x API).

## 6. Async session — `async_sessionmaker(expire_on_commit=False)`; сессия живёт один запрос/одно сообщение; создаётся в UnitOfWork, не в роутере

## 7. Типы: все публичные функции аннотированы; `TypeAlias`/`type X = ...` (PEP 695) для составных типов; `Protocol` для портов
Так: `class OrderRepo(Protocol): async def save(self, order: Order) -> None: ...`

## 8. Исключения: имена без суффикса `Error` только для доменных (`OrderNotFound`), с `Error` — для инфраструктурных (`RepoError`)

## 9. Именование: модули и пакеты `snake_case`, единственное число (`repo`, `service`, не `services`/`utils`/`helpers`/`models`); константы `UPPER_CASE` только для настоящих констант

## 10. Импорты: абсолютные `from app.domain.order import Order`; относительные запрещены (ruff `TID252`)

## 11. `async def` для всех эндпоинтов и репозиториев; блокирующие вызовы (`time.sleep`, sync-драйверы) запрещены (ruff `ASYNC`)

## 12. Размеры: функция ≤ 60 строк (ruff `PLR0915` statements=40), сложность ≤ 10 (`C901`), файл ≤ 500 строк (check_layers.py)

## 13. Docstring — только где поведение неочевидно; тип и смысл параметров — в аннотациях, не в docstring
```

---

## Файл: references/anti-patterns.md

```markdown
# Анти-паттерны стека Python + FastAPI + SQLAlchemy

Базовые 20 из stack-profile-generator/references/anti-patterns-base.md + специфичные (источник: документация через Context7, проверено 2026-10-29).

| # | Анти-паттерн | Почему | Замена | Ловит |
|---|---|---|---|---|
| P1 | `create_async_engine`/`Settings()` на уровне модуля | соединение/чтение env при импорте; тесты не могут подменить | фабрики в `platform/db.py`, вызов в `lifespan`; хранение в `app.state` | `scripts/check_layers.py` (module-level call to banned factories) |
| P2 | `Depends(get_session)` прямо в роутере и запросы в теле эндпоинта | SQL в transport | `Depends(get_order_service)`; сессия внутри UnitOfWork | `TID251` на `sqlalchemy` в `transport/` |
| P3 | pydantic-модель с `extra="ignore"`/без `strict` для входа | mass assignment, тихие приведения типов (DF-01 T) | `ConfigDict(extra="forbid", strict=True)` в базовом классе `transport/http/schemas.BaseIn` | ревью + тест на лишнее поле → 422 |
| P4 | Возврат ORM-объекта из эндпоинта без `response_model` | утечка полей (I) | `response_model=OrderOut`, маппинг явный | ревью |
| P5 | `session.commit()` в repo | repo решает границы транзакции | commit только в `UnitOfWork.commit()` из service | ревью |
| P6 | `expire_on_commit=True` (default) с async | `MissingGreenlet` при доступе к атрибутам после commit | `async_sessionmaker(expire_on_commit=False)` | ревью |
| P7 | Lazy-load связей в async (`order.items` без `selectinload`) | `MissingGreenlet` | `select(...).options(selectinload(OrderRow.items))` | ревью |
| P8 | `text(f"... {x}")` | инъекция | `text("... :x").bindparams(x=x)` или Core-выражения | ruff `S608` |
| P9 | `httpx.AsyncClient()` на каждый запрос к внешней системе | нет пула, медленно | один клиент на приложение в `lifespan`, `timeout=httpx.Timeout(5.0)` | ревью |
| P10 | `BackgroundTasks` для бизнес-операций (отправка платежа) | теряется при рестарте (NFR-008) | публикация в NATS (ADR-002) | ревью |
| P11 | `HTTPException` в service/domain | связывает домен с HTTP | доменное исключение + handler в `transport/http/errors.py` | `TID251` на `fastapi` в `service/`, `domain/` |
| P12 | `async def` эндпоинт с блокирующим вызовом (sync-драйвер, `time.sleep`, `requests`) | блокировка event loop | async-библиотеки; CPU-bound → `run_in_executor` | ruff `ASYNC1xx`, `TID251` (`requests`) |
| P13 | Мок `AsyncSession` в тестах repo | тест не проверяет SQL | repo — только интеграционно (testcontainers) | ревью |
| P14 | Фикстура `event_loop` переопределена вручную | конфликт с pytest-asyncio ≥ 0.23 | `asyncio_mode = "auto"` + `loop_scope` в конфиге | `pytest` warning → ошибка (`-W error`) |
| P15 | `TestClient` (sync) для async-приложения с lifespan | lifespan не запускается, зависимостей нет | `httpx.AsyncClient(transport=ASGITransport(app=app))` + `LifespanManager` или ручной `async with app.router.lifespan_context(app)` | ревью |
| P16 | Общая БД между тестами без очистки | флаки | транзакция на тест с rollback (`session.begin_nested` + `join_transaction_mode="create_savepoint"`) или `TRUNCATE` в фикстуре | ревью |
| P17 | `datetime.now()` без tz / `datetime.utcnow()` | naive datetime, deprecated | `clock.now()` → `datetime.now(tz=UTC)` | ruff `DTZ` |
| P18 | `# type: ignore` без кода | скрывает все ошибки | `# type: ignore[attr-defined]  # причина, T-NNN` | ruff `PGH003` |
| P19 | `Optional[X]`/`List[X]` вместо `X | None`/`list[X]` | устаревший синтаксис | PEP 604/585 | ruff `UP` |
| P20 | `alembic revision --autogenerate` без ревью диффа и `downgrade` | необратимость, пропущенные индексы | ревью миграции; тест `upgrade head → downgrade base → upgrade head` | тест в integration |
```

---

## Файл: references/testing.md

```markdown
# Тестовый профиль по библиотекам

## Пирамида и доли
- unit (domain, service с фейками портов, pricing): ≥ 60 %, запуск < 10 с.
- integration (repo через testcontainers; http через `httpx.AsyncClient(ASGITransport)` с реальным repo и БД): ~ 30 %.
- e2e (walking skeleton: uvicorn + NATS в контейнерах): ≤ 10 %, по одному на критичный FR.
- Покрытие: `COVERAGE_MIN=80` (NFR-011), `--cov=app --cov-branch`, исключая `app/main.py`, `app/worker.py`, миграции.

## Именование и расположение
- `tests/unit/test_<module>.py`, `tests/integration/test_<layer>_<thing>.py`, `tests/e2e/test_<fr>.py`.
- Функции: `test_<what>_<condition>_<expected>`: `test_create_order_empty_items_raises_empty_order`.
- Маркеры: `@pytest.mark.integration`, `@pytest.mark.e2e` (регистрируются в pytest.ini; `--strict-markers`).

## Что считается интеграционным тестом
Любой тест с PostgreSQL/NATS/ASGI-приложением целиком. Остальное — unit. Интеграционные не мокают инфраструктуру.

## Команды
```
pytest tests/unit -q                                           # unit
pytest tests/integration -q -m integration                     # integration
pytest tests/e2e -q -m e2e                                     # e2e
```

---

### pytest 8.3
Источник: Context7 /pytest-dev/pytest, проверено 2026-10-29.
Рекомендация: фикстуры с явной областью (`scope="session"` для контейнера, `function` для сессии БД); `conftest.py` на уровень каталога; параметризация `@pytest.mark.parametrize` с `ids`; `-W error` в конфиге, чтобы предупреждения библиотек (deprecated API SQLAlchemy/pydantic) падали тестами.
Что мокать: порты сервиса (`OrderRepo`, `Publisher`, `Clock`) — ручные фейки в `tests/unit/fakes.py`; `unittest.mock` только для внешних SDK без async-интерфейса.
Что не мокать: domain, pydantic-схемы.
Типичные ошибки: `autouse` фикстуры с побочными эффектами; тест без `assert`; фикстура возвращает мутируемый объект с `scope="session"`.
Пример:
```python
# tests/unit/test_order_service.py
import pytest
from app.domain.errors import EmptyOrder
from app.domain.order import Item
from app.service.order import CreateOrder, OrderService
from tests.unit.fakes import FakeClock, FakeUnitOfWork

@pytest.mark.parametrize(
    ("items", "expected_exc"),
    [([], EmptyOrder), ([Item(sku="A", qty=1, price=100)], None)],
    ids=["empty-rejected", "single-item-saved"],
)
async def test_create_order(items: list[Item], expected_exc: type[Exception] | None) -> None:
    uow = FakeUnitOfWork()
    svc = OrderService(uow, FakeClock("2026-01-01T00:00:00Z"), log=structlog.get_logger())
    if expected_exc:
        with pytest.raises(expected_exc):
            await svc.create(CreateOrder(customer_id="c1", items=items))
        assert uow.orders.saved == []
    else:
        order = await svc.create(CreateOrder(customer_id="c1", items=items))
        assert uow.orders.saved == [order]
        assert uow.committed
```

### pytest-asyncio 0.24
Источник: Context7 /pytest-dev/pytest-asyncio, проверено 2026-10-29.
Рекомендация: `asyncio_mode = "auto"` в `pytest.ini` (все `async def test_*` — асинхронные без декоратора); `asyncio_default_fixture_loop_scope = "session"` для session-фикстур (engine, контейнер); не переопределять фикстуру `event_loop` (удалена/deprecated).
Что мокать: ничего.
Типичные ошибки: смешивание `scope="session"` фикстуры с function-scoped loop → `RuntimeError: attached to a different loop`; забытый `await` (ruff `RUF006`/mypy `unused-coroutine`).
Пример (pytest.ini): см. configs/pytest.ini.

### httpx 0.27 — `httpx.AsyncClient` + `ASGITransport`
Источник: Context7 /encode/httpx и /fastapi/fastapi (Async Tests), проверено 2026-10-29.
Рекомендация FastAPI: для async-приложений — `httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")`; lifespan запускается вручную через `async with app.router.lifespan_context(app)` (или asgi-lifespan `LifespanManager`), иначе зависимости из `app.state` не инициализированы.
Что мокать: внешние HTTP-системы — через `respx` (см. ниже); ASGI-приложение — не мокать.
Что не мокать: роутинг, валидацию pydantic, exception handlers.
Типичные ошибки: `TestClient` (sync) с async-зависимостями; проверка только `status_code` без тела; забытый `base_url`.
Пример:
```python
# tests/integration/conftest.py
@pytest.fixture(scope="session")
async def app(pg_dsn: str) -> AsyncIterator[FastAPI]:
    application = create_app(Settings(db_dsn=pg_dsn, nats_url="nats://unused", _env_file=None))
    async with application.router.lifespan_context(application):
        yield application

@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield c

# tests/integration/test_http_orders.py
@pytest.mark.integration
async def test_create_order_returns_201(client: httpx.AsyncClient) -> None:
    r = await client.post("/v1/orders", json={"customer_id": "c1", "items": [{"sku": "A", "qty": 1}]})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["id"]
    assert body["status"] == "created"

@pytest.mark.integration
async def test_create_order_unknown_field_returns_422(client: httpx.AsyncClient) -> None:
    r = await client.post("/v1/orders", json={"customer_id": "c1", "items": [], "price": 1})
    assert r.status_code == 422
```

### respx 0.21 (мок внешних HTTP для httpx)
Источник: Context7 /lundberg/respx, проверено 2026-10-29.
Рекомендация: `@respx.mock` / `respx.mock(base_url=...)` как контекст; `route = respx.post("/payments").mock(return_value=httpx.Response(201, json={...}))`; `assert route.called`, проверка `route.calls.last.request.content`.
Что мокать: платёжный провайдер, служба доставки, почтовый шлюз (DF-05, DF-08).
Типичные ошибки: `assert_all_called=True` по умолчанию падает на незадействованных маршрутах — задавать явно; забытый `respx.mock` → реальный запрос в сеть.

### SQLAlchemy 2.0 (asyncio) + asyncpg 0.30
Источник: Context7 /sqlalchemy/sqlalchemy (asyncio, Session Basics → Joining a Session into an External Transaction), /magicstack/asyncpg; проверено 2026-10-29.
Рекомендация документации: тесты репозиториев — против реальной БД; изоляция — внешняя транзакция с откатом: `conn.begin()` → `AsyncSession(bind=conn, join_transaction_mode="create_savepoint")` → после теста `trans.rollback()`. Так код repo может вызывать `commit()` (savepoint), а тест откатывает всё.
Что мокать: ничего из SQLAlchemy/asyncpg.
Что не мокать: сессию, engine, запросы, маппинг `IntegrityError`.
Типичные ошибки: `expire_on_commit=True`; lazy-load в async; `engine` с `scope="function"` (медленно) — engine session-scoped, connection+transaction function-scoped; `NullPool` не нужен при одном loop.
Пример:
```python
# tests/integration/conftest.py
@pytest.fixture(scope="session")
async def engine(pg_dsn: str) -> AsyncIterator[AsyncEngine]:
    eng = create_async_engine(pg_dsn)
    await run_migrations(pg_dsn)         # alembic upgrade head
    yield eng
    await eng.dispose()

@pytest.fixture
async def session(engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    async with engine.connect() as conn:
        trans = await conn.begin()
        async with AsyncSession(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False) as s:
            yield s
        await trans.rollback()

# tests/integration/test_repo_orders.py
@pytest.mark.integration
async def test_save_and_get(session: AsyncSession) -> None:
    repo = PgOrderRepo(session)
    order = Order.new("c1", [Item("A", 2, 50)], now=datetime(2026, 1, 1, tzinfo=UTC))
    await repo.save(order)
    await session.commit()                                   # savepoint
    got = await repo.get(order.id)
    assert got.total() == 100
    with pytest.raises(OrderNotFound):
        await repo.get(OrderId("missing"))
```

### testcontainers-python 4.8 (`testcontainers[postgres]`)
Источник: Context7 /testcontainers/testcontainers-python, проверено 2026-10-29.
Рекомендация: `PostgresContainer("postgres:16-alpine", driver="asyncpg")` как session-фикстура; `get_connection_url()` возвращает DSN с нужным драйвером (`postgresql+asyncpg://`); контейнер — контекстный менеджер (`with` → `stop()` автоматически). Один контейнер на сессию.
Что мокать: ничего.
Типичные ошибки: контейнер на каждый тест; отсутствие Docker в CI без явной ошибки — check.sh проверяет `docker info`; `ryuk` отключён не там, где нужно.
Пример:
```python
@pytest.fixture(scope="session")
def pg_dsn() -> Iterator[str]:
    with PostgresContainer("postgres:16-alpine", driver="asyncpg") as pg:
        yield pg.get_connection_url()
```

### pydantic 2.9
Источник: Context7 /pydantic/pydantic (Models, Strict mode, Validators, Testing), проверено 2026-10-29.
Рекомендация: тесты схем — `Model.model_validate(data)` и `pytest.raises(ValidationError) as ei` с проверкой `ei.value.errors()[0]["loc"]`/`["type"]`; `model_dump(mode="json")` для сравнения с ожидаемым JSON; `TypeAdapter` для списков.
Что не мокать: валидацию.
Типичные ошибки: сравнение `exc.errors()` целиком (хрупко — зависит от версии и `url`); забытый `extra="forbid"` → тест на лишнее поле не падает; смешивание v1 API (`.dict()`, `.parse_obj`, `@validator`) — ruff `PD`/pydantic deprecation как ошибка через `-W error`.
Пример:
```python
def test_order_in_rejects_unknown_field() -> None:
    with pytest.raises(ValidationError) as ei:
        OrderIn.model_validate({"customer_id": "c1", "items": [], "price": 1})
    assert ei.value.errors()[0]["type"] == "extra_forbidden"
    assert ei.value.errors()[0]["loc"] == ("price",)
```

### pydantic-settings 2.6
Источник: Context7 /pydantic/pydantic-settings, проверено 2026-10-29.
Рекомендация: в тестах — `Settings(_env_file=None, **overrides)` или `monkeypatch.setenv`; тест «обязательная переменная отсутствует → `ValidationError`».
Типичные ошибки: `Settings()` на уровне модуля (P1) делает `monkeypatch` бесполезным.

### alembic 1.13
Источник: Context7 /sqlalchemy/alembic, проверено 2026-10-29.
Рекомендация: тест `test_migrations_roundtrip`: `upgrade head` → `downgrade base` → `upgrade head` на пустой БД; `alembic check` (сравнение моделей с БД) в check.sh после `upgrade head`.
Типичные ошибки: `autogenerate` без ревью; бизнес-данные в миграции.

### nats-py 2.9 (JetStream)
Источник: Context7 /nats-io/nats.py, проверено 2026-10-29.
Рекомендация: unit — порт `Publisher` с фейком; integration — реальный NATS в контейнере (`DockerContainer("nats:2.10-alpine").with_command("-js")`), durable consumer, `ack()` явно, тест повторной доставки при `nak()`.
Типичные ошибки: `await js.publish` до коммита транзакции (P10/ADR-002); тест завершается до доставки — ждать `asyncio.wait_for(fut, 5)`.

### structlog 24.4
Источник: Context7 /hynek/structlog (Testing), проверено 2026-10-29.
Рекомендация: `structlog.testing.capture_logs()` как контекст → список словарей событий; тест маскирования: `{"password": "x"}` → `"***"`; в тестах `structlog.configure(processors=[...])` не трогать — использовать `capture_logs`.
Что мокать: ничего.
Пример:
```python
def test_password_is_masked() -> None:
    log = get_logger("test")
    with capture_logs() as cap:
        log.info("login", password="secret")
    assert cap[0]["password"] == "***"
```

### ruff 0.7 / mypy 1.13 / pip-audit 2.7 / uv 0.4
Источник: Context7 /astral-sh/ruff, /python/mypy, /pypa/pip-audit, /astral-sh/uv; проверено 2026-10-29.
Запускаются только из `scripts/check.sh`. Изменение конфигов — через перегенерацию профиля.
```

---

## Файл: configs/ruff.toml

```toml
# Копируется в корень репозитория. Источник правил: references/style.md, references/anti-patterns.md.
target-version = "py312"
line-length = 100
src = ["src", "tests"]

[lint]
select = [
  "E", "W", "F", "I", "N", "UP", "B", "A", "C4", "C90", "SIM", "RET", "ARG", "PIE", "PL",
  "RUF", "ASYNC", "S", "BLE", "T20", "DTZ", "PGH", "TID", "PTH", "ERA", "ISC", "FBT", "PT", "TRY", "EM",
]
ignore = [
  "TRY003", "EM101", "EM102",   # сообщения исключений инлайн допустимы для доменных ошибок
  "PLR2004",                     # magic numbers — ревью
  "S104",                        # bind 0.0.0.0 в контейнере
]

[lint.per-file-ignores]
"tests/**" = ["S101", "ARG001", "ARG002", "PLR0913", "FBT001", "S106", "S105"]
"src/app/main.py" = ["T201"]
"src/app/worker.py" = ["T201"]
"migrations/**" = ["E501", "N999", "ERA001"]

[lint.mccabe]
max-complexity = 10

[lint.pylint]
max-args = 6
max-statements = 40
max-branches = 10

[lint.isort]
known-first-party = ["app"]
force-single-line = false

[lint.flake8-tidy-imports]
ban-relative-imports = "all"

[lint.flake8-tidy-imports.banned-api]
"requests".msg = "используй httpx.AsyncClient (anti-patterns P12)"
"datetime.datetime.utcnow".msg = "используй clock.now() (anti-patterns P17)"
"datetime.datetime.now".msg = "в domain/service — только через platform.clock; в platform — datetime.now(tz=UTC)"
"uuid.uuid4".msg = "генератор ID инжектируется (anti-patterns #20)"
"logging.basicConfig".msg = "логирование настраивается в platform.logging"
"fastapi.HTTPException".msg = "в service/domain — доменные исключения; в transport — через errors.py (anti-patterns P11)"
"fastapi.BackgroundTasks".msg = "бизнес-операции — через NATS (anti-patterns P10)"

[lint.flake8-pytest-style]
fixture-parentheses = false
mark-parentheses = false

[format]
quote-style = "double"
docstring-code-format = true
```

Правила слоёв, которые ruff не выражает (banned-api действует глобально), проверяет `scripts/check_layers.py`:
- `src/app/domain/**` не импортирует `app.service`, `app.repo`, `app.transport`, `app.platform`, `sqlalchemy`, `fastapi`, `pydantic`.
- `src/app/service/**` не импортирует `app.repo`, `app.transport`, `sqlalchemy`, `fastapi`.
- `src/app/transport/**` не импортирует `app.repo`, `sqlalchemy`.
- Module-level вызовы `create_async_engine(`, `Settings(`, `async_sessionmaker(`, `httpx.AsyncClient(` вне `platform/` и `main.py`/`worker.py` → ошибка.
- Файл > 500 строк → ошибка.

---

## Файл: configs/mypy.ini

```ini
[mypy]
python_version = 3.12
strict = true
plugins = pydantic.mypy
mypy_path = src
packages = app
namespace_packages = true
explicit_package_bases = true
warn_unreachable = true
disallow_any_explicit = true
disallow_any_generics = true
enable_error_code = ignore-without-code, redundant-expr, truthy-bool, possibly-undefined, unused-awaitable

[pydantic-mypy]
init_forbid_extra = true
init_typed = true
warn_required_dynamic_aliases = true

[mypy-tests.*]
disallow_any_explicit = false

[mypy-testcontainers.*]
ignore_missing_imports = true

[mypy-respx.*]
ignore_missing_imports = true
```

---

## Файл: configs/pytest.ini

```ini
[pytest]
testpaths = tests
pythonpath = src
asyncio_mode = auto
asyncio_default_fixture_loop_scope = session
addopts = -ra --strict-markers --strict-config -W error -W "ignore::DeprecationWarning:pkg_resources"
markers =
    integration: тесты с реальным PostgreSQL/NATS (testcontainers)
    e2e: сквозные тесты через поднятое приложение
filterwarnings =
    error
```

---

## Файл: scripts/check_layers.py

```python
#!/usr/bin/env python3
"""Проверка правил слоёв и module-level состояния (то, что ruff не выражает). Только stdlib."""
import ast
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[4]
SRC = ROOT / "src" / "app"
DENY = {
    "domain": {"app.service", "app.repo", "app.transport", "app.platform", "sqlalchemy", "fastapi", "pydantic"},
    "service": {"app.repo", "app.transport", "sqlalchemy", "fastapi"},
    "repo": {"app.service", "app.transport", "fastapi"},
    "transport": {"app.repo", "sqlalchemy"},
}
BANNED_MODULE_LEVEL_CALLS = {"create_async_engine", "Settings", "async_sessionmaker", "AsyncClient", "get_logger"}
ALLOWED_MODULE_LEVEL_FILES = {"main.py", "worker.py"}
MAX_LINES = 500


def layer_of(path: pathlib.Path) -> str | None:
    rel = path.relative_to(SRC).parts
    return rel[0] if rel and rel[0] in DENY else None


def main() -> int:
    errors: list[str] = []
    for py in SRC.rglob("*.py"):
        text = py.read_text(encoding="utf-8")
        lines = text.count("\n") + 1
        if lines > MAX_LINES:
            errors.append(f"{py}:1: файл {lines} строк > {MAX_LINES}")
        tree = ast.parse(text, filename=str(py))
        layer = layer_of(py)
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
                for n in names:
                    for banned in DENY.get(layer or "", ()):
                        if n == banned or n.startswith(banned + "."):
                            errors.append(f"{py}:{node.lineno}: слой {layer} импортирует {n} (запрещено матрицей слоёв)")
        if py.name not in ALLOWED_MODULE_LEVEL_FILES and "platform" not in py.parts:
            for node in tree.body:
                targets = []
                if isinstance(node, (ast.Assign, ast.AnnAssign)):
                    targets = [node.value]
                elif isinstance(node, ast.Expr):
                    targets = [node.value]
                for v in targets:
                    if isinstance(v, ast.Call):
                        fn = v.func
                        name = fn.id if isinstance(fn, ast.Name) else getattr(fn, "attr", "")
                        if name in BANNED_MODULE_LEVEL_CALLS:
                            errors.append(f"{py}:{node.lineno}: module-level вызов {name}() — глобальное состояние (anti-patterns P1)")
    for e in errors:
        print(e)
    print(f"{len(errors)} problem(s)" if errors else "OK")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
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
COVERAGE_MIN=80   # NFR-011
export PYTHONWARNINGS=error

step() { echo; echo "==> $1"; }
fail() { echo; echo "FAIL: $1"; exit 1; }

step "deps lock (uv sync --frozen)"
uv sync --frozen --all-extras || fail "deps lock: uv.lock не соответствует pyproject.toml (uv lock)"

step "format (ruff format --check)"
uv run ruff format --check src tests || fail "format: запусти ruff format src tests"

step "lint (ruff check)"
uv run ruff check src tests || fail "lint"

step "layers (check_layers.py)"
uv run python .claude/skills/stack-profile/scripts/check_layers.py || fail "layers"

step "types (mypy --strict)"
uv run mypy || fail "types"

step "unit (pytest tests/unit)"
uv run pytest tests/unit -q --cov=app --cov-branch --cov-report= || fail "unit"

if [[ $FAST -eq 0 ]]; then
  step "integration (testcontainers)"
  docker info >/dev/null 2>&1 || fail "integration: Docker недоступен (нужен для testcontainers)"
  uv run pytest tests/integration -q -m integration --cov=app --cov-branch --cov-append --cov-report= || fail "integration"
  step "e2e"
  uv run pytest tests/e2e -q -m e2e || fail "e2e"
else
  echo "SKIPPED integration (--fast)"
fi

step "coverage (>= ${COVERAGE_MIN}%)"
uv run coverage report --omit="src/app/main.py,src/app/worker.py,migrations/*" --fail-under="$COVERAGE_MIN" || fail "coverage < ${COVERAGE_MIN}%"

if [[ -f api/openapi.yaml ]]; then
  step "contract (api/openapi.yaml == app.openapi())"
  uv run python - <<'PY' || fail "contract: api/openapi.yaml расходится с приложением"
import json, sys, yaml
from app.main import create_app
from app.platform.config import Settings
app = create_app(Settings(db_dsn="postgresql+asyncpg://x:x@localhost/x", nats_url="nats://localhost", _env_file=None))
generated = app.openapi()
frozen = yaml.safe_load(open("api/openapi.yaml", encoding="utf-8"))
if json.dumps(generated["paths"], sort_keys=True) != json.dumps(frozen["paths"], sort_keys=True):
    print("paths отличаются: обнови контракт через T-000-процедуру (ADR), не правь код под себя")
    sys.exit(1)
print("openapi.yaml совпадает с приложением")
PY
fi

step "deps (pip-audit)"
uv run pip-audit --strict --progress-spinner off || fail "deps: найдены уязвимости"

echo
echo "OK: all checks passed"
```

---

## Файл: configs/README.md (куда копировать)

```
ruff.toml   → корень репозитория
mypy.ini    → корень репозитория
pytest.ini  → корень репозитория
pyproject.toml: [project] requires-python = ">=3.12,<3.13"; все зависимости с верхними границами; uv.lock в репозитории
```
