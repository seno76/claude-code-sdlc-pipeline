# Инструменты аудита

## Playwright: три viewport'а
`playwright.config.ts`:
```ts
projects: [
  { name: 'mobile',  use: { viewport: { width: 390,  height: 844 }, isMobile: true, hasTouch: true } },
  { name: 'tablet',  use: { viewport: { width: 1024, height: 768 } } },
  { name: 'desktop', use: { viewport: { width: 1440, height: 900 } } },
]
```
Ширины берутся из `design/tokens.json`: mobile < `breakpoint.sm`, tablet = `breakpoint.md`, desktop ≥ `breakpoint.lg`.
Тесты: `tests/e2e/flows/FLOW-NN.spec.ts`, один `test` на счастливый путь и один на каждую строку таблицы ошибок.
Скриншоты: `docs/ux/audit/<iteration>/FLOW-NN-<project>.png` (`page.screenshot({ fullPage: true })`).
Время сценария для UX-NNN: `Date.now()` до первого действия и после появления экрана результата; в отчёт — p90 по ≥ 5 прогонам.

## axe-core
```ts
import AxeBuilder from '@axe-core/playwright';
const results = await new AxeBuilder({ page })
  .withTags(['wcag2a', 'wcag2aa', 'wcag22aa', 'best-practice'])
  .analyze();
const blocking = results.violations.filter(v => ['critical', 'serious'].includes(v.impact ?? ''));
```
Вызывать после загрузки экрана и после перевода в `empty`/`error`. Тёмная тема: `page.emulateMedia({ colorScheme: 'dark' })`.
В отчёт: `id` правила, `impact`, `nodes[].target` (селектор), `help`.

## Lighthouse
```
npx lighthouse <url> --preset=perf --form-factor=mobile --screenEmulation.mobile --output=json --output-path=docs/ux/audit/<iter>/lh-SCR-NN-mobile.json
npx lighthouse <url> --preset=perf --form-factor=desktop --screenEmulation.disabled --output=json --output-path=docs/ux/audit/<iter>/lh-SCR-NN-desktop.json
```
Минимум 3 прогона, в отчёт — медиана. Поля: `audits['largest-contentful-paint'].numericValue`,
`audits['cumulative-layout-shift'].numericValue`, `audits['total-blocking-time'].numericValue` (прокси INP, помечать «lab/TBT»),
`categories.performance.score`.

## Пороги Core Web Vitals
| Метрика | Хорошо | Требует улучшения | Плохо |
|---|---|---|---|
| LCP | ≤ 2.5 с | 2.5–4.0 с | > 4.0 с |
| INP | ≤ 200 мс | 200–500 мс | > 500 мс |
| CLS | ≤ 0.1 | 0.1–0.25 | > 0.25 |

Превышение «хорошо» на Must-экране → findings F-NNN; на Should — `docs/tech-debt.md (раздел «UI»)`.
