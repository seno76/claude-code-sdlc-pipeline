---
title: Дизайн-система
status: draft
iteration: 1
adr: ADR-NNN
tokens: design/tokens.json
---

# Дизайн-система

## Решение
Выбор: <Material 3 | Apple HIG | shadcn + свои токены | своя>. Обоснование — `docs/decisions/ADR-NNN.md`.

## Компоненты
| Компонент | Источник | Варианты | Состояния | Экраны |
|---|---|---|---|---|
| Button | shadcn | primary, secondary, ghost, danger | default, hover, focus-visible, active, disabled, loading | SCR-01, SCR-02, SCR-03 |
| Input | shadcn | text, number, password | default, hover, focus-visible, disabled, invalid | SCR-02, SCR-03 |
| Skeleton | свой | line, block, card | — | все |
| EmptyState | свой | с действием / без | — | SCR-01 |
| ErrorState | свой | inline, page | — | все |

## Состояния экранов
| Экран | Состояние | Компонент | Текст | Действие |
|---|---|---|---|---|
| SCR-01 | loading | Skeleton (3 карточки) | — | кнопки заблокированы |
| SCR-01 | empty | EmptyState | «Корзина пуста» | кнопка «В каталог» → SCR-00 |
| SCR-01 | error | ErrorState page | «Не удалось загрузить корзину. Повторить» | кнопка повтора |
| SCR-02 | loading | Spinner в кнопке | — | форма доступна |
| SCR-02 | empty | н/п | форма | — |
| SCR-02 | error | ErrorState inline под полем | текст из docs/ux/flows.md | фокус на поле |

## Контраст (WCAG 2.2 AA)
| Пара | Light | Dark | Порог |
|---|---|---|---|
| fg.default / bg.default | 17.4:1 | 18.1:1 | 4.5 |
| fg.muted / bg.default | 7.6:1 | 7.1:1 | 4.5 |
| accent.fg / accent.default | 5.2:1 | 7.3:1 | 4.5 |
Значения вычислены `check_tokens.py`; таблица обновляется при изменении токенов.

## Брейкпоинты и сетка
| Брейкпоинт | Ширина | Колонки | Поля | Навигация |
|---|---|---|---|---|
| base | < 640px | 4 | space.4 | нижняя панель |
| sm | ≥ 640px | 8 | space.6 | нижняя панель |
| md | ≥ 1024px | 12 | space.8 | боковая панель свёрнутая |
| lg | ≥ 1280px | 12, max 1200px | space.8 | боковая панель развёрнутая |

## Тёмная тема
Переключение: `prefers-color-scheme` + ручной переключатель в настройках; значение хранится локально.
Все цвета — через семантические токены с `light`/`dark`.
