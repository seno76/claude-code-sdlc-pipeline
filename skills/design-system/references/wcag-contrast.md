# WCAG 2.2 AA: контраст

## Пороги
| Что | Минимум AA | Критерий |
|---|---|---|
| Обычный текст (< 24px или < 18.66px bold) | 4.5:1 | 1.4.3 Contrast (Minimum) |
| Крупный текст (≥ 24px или ≥ 18.66px bold) | 3:1 | 1.4.3 |
| Границы полей, иконки, индикаторы состояния | 3:1 | 1.4.11 Non-text Contrast |
| Индикатор фокуса относительно фона | 3:1, площадь ≥ периметр × 2px | 2.4.11 Focus Appearance (AAA) / 2.4.7 Focus Visible (AA) |
| Размер цели касания | 24×24 CSS px минимум | 2.5.8 Target Size (Minimum) |

## Формула (sRGB)
1. Для каждого канала c ∈ {R,G,B} в диапазоне 0..1:
   `c_lin = c/12.92`, если `c ≤ 0.04045`, иначе `((c+0.055)/1.055)^2.4`.
2. Относительная яркость `L = 0.2126·R_lin + 0.7152·G_lin + 0.0722·B_lin`.
3. Контраст `(L1 + 0.05) / (L2 + 0.05)`, где `L1 ≥ L2`.

Реализовано в `scripts/check_tokens.py`; проверяются пары, перечисленные в `meta.contrastPairs` токенов.

## Что проверять в обеих темах
- `fg.default` / `bg.default`, `fg.default` / `bg.surface`
- `fg.muted` / `bg.default`, `fg.muted` / `bg.surface`
- `accent.fg` / `accent.default` (текст на кнопке)
- `danger` / `bg.default`, `success` / `bg.default`, `warning` / `bg.default` — порог 3:1 (не-текст) либо 4.5:1, если используется как текст
- `border` / `bg.default` — 3:1
