---
title: UX-аудит
status: draft
iteration: 1
build: abc1234
auditor: qa
result: pass with debt
---

# UX-аудит итерации 1

## Контур проверки
- URL: https://staging.example.test
- Commit: abc1234
- Дата: 2026-02-10
- Браузеры: Chromium 122, WebKit (mobile)
- Viewport'ы: mobile 390×844, tablet 1024×768, desktop 1440×900 (из design/tokens.json breakpoint.*)

## Сценарии (Playwright)
| Поток | Viewport | Результат | Шаг падения | Скриншот |
|---|---|---|---|---|
| FLOW-01 | mobile | pass | — | docs/ux/audit/1/FLOW-01-mobile.png |
| FLOW-01 | tablet | pass | — | docs/ux/audit/1/FLOW-01-tablet.png |
| FLOW-01 | desktop | pass | — | docs/ux/audit/1/FLOW-01-desktop.png |
| FLOW-02 | mobile | fail | SCR-05: кнопка «Сохранить» перекрыта клавиатурой (F-012) | docs/ux/audit/1/FLOW-02-mobile.png |
| FLOW-02 | tablet | pass | — | docs/ux/audit/1/FLOW-02-tablet.png |
| FLOW-02 | desktop | pass | — | docs/ux/audit/1/FLOW-02-desktop.png |

## Доступность (axe-core)
critical/serious: 1
| Экран | Viewport | Правило axe | Impact | Элемент | Исправление |
|---|---|---|---|---|---|
| SCR-03 | mobile | button-name | serious | `button.icon-btn:nth-child(2)` | добавить aria-label «Удалить карту» (F-013) |
| SCR-01 | desktop | color-contrast | moderate | `.badge--muted` | использовать fg.muted вместо primitive.gray.400 |

## Эвристики Нильсена
| # | Эвристика | Экран | Элемент | Находка | Серьёзность | Предложение |
|---|---|---|---|---|---|---|
| 1 | Видимость статуса системы | SCR-03 | кнопка «Оплатить» | после нажатия 2–4 с нет индикации, повторные нажатия создают дубли | 3 | Button.loading + блокировка до ответа (F-014) |
| 2 | Соответствие реальному миру | SCR-01 | без замечаний | — | 0 | — |
| 3 | Свобода и контроль | SCR-02 | ссылка «Назад» | при возврате теряется введённый адрес | 3 | хранить форму в сессии (сквозное правило flows.md) (F-015) |
| 4 | Согласованность и стандарты | SCR-01 | без замечаний | — | 0 | — |
| 5 | Предотвращение ошибок | SCR-03 | поле «Номер карты» | нет маски, пробелы приводят к ошибке банка | 2 | Input variant card с маской |
| 6 | Узнавание вместо припоминания | SCR-02 | без замечаний | — | 0 | — |
| 7 | Гибкость и эффективность | SCR-02 | без замечаний | — | 0 | — |
| 8 | Эстетика и минимализм | SCR-01 | без замечаний | — | 0 | — |
| 9 | Распознавание ошибок | SCR-02 | ошибка «адрес вне зоны» | текст совпадает с flows.md, фокус не переходит к полю | 2 | фокус на поле после ошибки |
| 10 | Справка и документация | SCR-03 | без замечаний | — | 0 | — |

## Core Web Vitals (Lighthouse)
| Экран | Viewport | LCP | INP | CLS | Performance |
|---|---|---|---|---|---|
| SCR-01 | mobile | 2.1 с | 180 мс (lab/TBT) | 0.04 | 88 |
| SCR-01 | desktop | 1.2 с | 90 мс (lab/TBT) | 0.02 | 96 |
| SCR-03 | mobile | 3.1 с (F-016) | 210 мс (lab/TBT) (F-016) | 0.06 | 71 |
| SCR-03 | desktop | 1.6 с | 110 мс (lab/TBT) | 0.03 | 92 |

## UX-метрики
| ID | Метрика | Цель | Измерено | Статус |
|---|---|---|---|---|
| UX-003 | доля завершений FLOW-01 | ≥ 85 % | 100 % (15/15 прогонов) | ок |
| UX-004 | p90 времени FLOW-01 | ≤ 40 с | 31 с | ок |

## Итог
Результат: pass with debt.
Findings: F-012, F-013, F-014, F-015, F-016. Решение о задачах/ui-debt — acceptance по acceptance-tolerances.
