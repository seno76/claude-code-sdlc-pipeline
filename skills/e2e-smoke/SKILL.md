---
name: e2e-smoke
description: "Проверяет критерии приёмки задачи сквозным прогоном через Playwright MCP на трёх брейкпоинтах (375/768/1280) со скриншотами в PR и пишет спеку tests/e2e/T-NNN.spec.ts по шаблону. Используй, когда агент qa на этапе 5 проверяет PR задачи с веб-интерфейсом (в разделе «Файлы» есть фронтенд, шаблоны, экраны); триггеры: «проверь экран», «e2e», «smoke UI», «скриншоты на брейкпоинтах». Не используй для задач без UI, нативного desktop/mobile UI (инструмент UI-тестов из stack-profile), API-контрактов (integration-run), UX-аудита по WCAG (ux-audit) и юнит-тестов компонентов."
metadata:
  version: "1.1.0"
  stage: "5"
  agents: "qa"
---

# Сквозной smoke UI

Скилл проверяет критерии приёмки задачи с интерфейсом глазами пользователя в браузере. Результат — скриншоты на трёх брейкпоинтах в PR и спека `tests/e2e/T-NNN.spec.ts`.

## Когда применять

PR меняет файлы UI (по stack-profile: `src/web/**`, `src/ui/**`, шаблоны, компоненты) или сценарии задачи описывают действия пользователя в браузере (Given «пользователь на странице…»). Smoke — не полный регресс: ровно критерии приёмки задачи, по одному прогону на брейкпоинт.
- Нативный desktop/mobile UI: те же критерии и брейкпоинты заменяются минимальным/типовым размером окна или экрана, а Playwright — инструментом UI-тестов из `.claude/skills/stack-profile/references/testing.md` (например, Appium, WinAppDriver, Espresso/XCUITest).

## Вход

- tasks/T-NNN.md — Gherkin-сценарии с UI-действиями.
- Поднятое окружение из integration-run (URL в `E2E_BASE_URL`) или `docker compose -f infra/docker-compose.test.yml up -d --wait`.
- Playwright MCP (`mcp__playwright__*`: navigate, click, fill, snapshot, screenshot) для исследования и проверки; Playwright Test (`npx playwright test`) для спеки.
- design/tokens.json + docs/03-architecture.md (раздел «Дизайн-система») — имена компонентов и `data-testid`-конвенция (селекторы — только по ней).
- assets/T-NNN.spec.ts из этого скилла.

## Выход

- `tests/e2e/T-NNN.spec.ts` — спека по шаблону: один `test()` на сценарий, `test.describe` на брейкпоинт через `test.use({ viewport })`.
- Скриншоты `tests/reports/e2e/T-NNN/S<n>-<bp>.png` (bp ∈ mobile|tablet|desktop) — приложены в PR в раздел «Скриншоты» комментарием qa.
- Раздел `## E2E smoke T-NNN` в docs/05-test-report.md (таблица критерий × брейкпоинт, ошибки консоли, итог).

## Шаги

1. Из сценариев задачи выпиши шаги When (действия) и Then (видимый результат: текст, URL, состояние элемента). Then без видимого результата («данные сохранены») — проверять через видимое следствие (появление записи в списке) или через API-запрос в тесте; записать, как именно.
2. Открой приложение через Playwright MCP (`browser_navigate`), пройди сценарий вручную один раз на desktop, снимая `browser_snapshot` — чтобы получить реальные роли/имена элементов для селекторов. Селекторы: `getByRole`, `getByLabel`, `getByTestId` по конвенции design-system.md. Запрещены CSS-пути и XPath по структуре.
3. Скопируй assets/T-NNN.spec.ts в tests/e2e/T-NNN.spec.ts, замени ID, заполни по одному `test('S<n>: …')` на сценарий. Каждый тест: действие → `expect(...)` на Then → `page.screenshot({ path: 'tests/reports/e2e/T-NNN/S<n>-<bp>.png', fullPage: true })`.
4. Запусти `E2E_BASE_URL=<url> npx playwright test tests/e2e/T-NNN.spec.ts --reporter=list` — три проекта (mobile 375×812, tablet 768×1024, desktop 1280×800) заданы в шаблоне через `test.describe` + `test.use`.
5. Собери ошибки консоли браузера (`page.on('console')` в шаблоне пишет в `tests/reports/e2e/T-NNN/console.log`): любая `error` — ЗАМЕЧАНИЕ; `error` с stack trace приложения или 4xx/5xx на запросах, нужных сценарию — БЛОКЕР.
6. Проверь на mobile: нет горизонтальной прокрутки (шаблон содержит проверку `scrollWidth <= innerWidth`); интерактивные элементы сценария видимы и кликабельны без зума. Нарушение — БЛОКЕР (критерий приёмки не выполним на брейкпоинте).
7. При падении повтори прогон ещё 2 раза; расхождения — flaky, БЛОКЕР.
8. Приложи 3 скриншота на каждый сценарий в PR (`gh pr comment <N> --body-file` с изображениями или ссылками на артефакты CI). Заполни раздел отчёта, `python3 scripts/validate_artifact.py docs/05-test-report.md`, передай итог в review-verdict.

## Очистка (обязательно)

Шаг не done, пока диск не вернулся к состоянию до прогона (CLAUDE.md, «Правила для всех»). Это не рекомендация.

1. Каждая команда, которая собирает, тестирует или поднимает окружение, запускается через обёртку:
   `python3 scripts/run_clean.py exec --skill e2e-smoke [--keep <отчёт>] -- <команда>`.
   Обёртка снимает базу (файлы и объём рабочей области, каталог сборки), направляет всё временное в
   `.pipeline-tmp/e2e-smoke/<run-id>/` (TMP/TEMP, кэши pip/npm, имя docker-compose проекта) и в `finally` — также при
   ошибке, Ctrl+C, таймауте — удаляет созданное прогоном и сверяет с базой.
2. В выводе обязана быть строка `CLEAN: OK`. `CLEAN: FAIL` (exit 3) — шаг не завершён: в выводе перечислены лишние
   пути с размерами. Игнорируемое git удалено автоматически; оставшееся (новые неигнорируемые файлы, изменённые
   исходники) не удаляй вслепую — разберись, чьё это, и убери своё или эскалируй.
3. Допуск — прирост объёма ≤ 50 МБ и ноль новых путей (обоснование — в шапке `scripts/run_clean.py`).
4. Не трогать: исходники, `.git`, файлы, существовавшие до прогона, пользовательские конфиги, кэши вне репозитория.
   Кэш сборки — только каталоги, объявленные кэшем в stack-profile (примеры: `target/` для Rust, `.gradle/` для Gradle), — постоянный: не удаляется и не
   входит в прирост. Прочий кэш, бывший до прогона, остаётся; удаляется только добавленное прогоном.
5. Результаты этапа сохраняй только в `tests/reports/`, `docs/`, `tasks/` (или передай `--keep <glob>`) — всё
   остальное новое будет удалено.
6. Прогон убит без шанса на очистку — следующий `exec` или `python3 scripts/run_clean.py sweep` дочистит по сохранённой
   базе. Независимая сверка (reviewer/teamlead): `python3 scripts/run_clean.py audit --skill e2e-smoke`.
7. Временные файлы: одноразовое — `.agtmp` в имени и маркер `AGENT-TMP` внутри, удаляется по `until=test|task`; данные, нужные другим тестам, — фикстуры, не временное. Соглашение — `.claude/skills/stack-profile/references/temp-files.md`.
- `npx playwright test` — через обёртку; `test-results/`, `playwright-report/`, `.playwright-mcp/` нового прогона удаляются, скриншоты для PR — только в `tests/reports/e2e/T-NNN/`.
- Браузеры Playwright (`%LOCALAPPDATA%\ms-playwright` на Windows, `~/.cache/ms-playwright` на Linux, `~/Library/Caches/ms-playwright` на macOS) — глобальный кэш вне репозитория: не удалять; если прогон их скачал — указать объём в отчёте.


## Запрещено

- Проверять сценарий на одном брейкпоинте — три обязательны.
- `page.waitForTimeout(…)` как способ дождаться результата — только `expect(...).toBeVisible()` / `toHaveURL` / `waitForResponse`.
- Селекторы по классам/структуре DOM (`.btn-primary`, `div > div:nth-child(2)`).
- Править UI или добавлять `data-testid` в ветку реализатора — отсутствие стабильного селектора у элемента сценария — ЗАМЕЧАНИЕ реализатору.
- Выдавать PASS при `error` в консоли, относящемся к сценарию.

## Разрешено

- Подготовка данных через API/фикстуры в `beforeEach`, а не через UI.
- Один `test` на Scenario Outline с `for` по Examples.

## Желательно

- Маскировать динамические данные на скриншотах (`mask: [page.getByTestId('timestamp')]`) для сравнимости между раундами.
- Сохранять trace (`trace: 'retain-on-failure'`) для упавших тестов.

## Так / не так

Так:
```ts
test('S2: повторный email показывает ошибку', async ({ page }) => {
  await page.goto('/register');
  await page.getByLabel('Email').fill('taken@example.com');
  await page.getByRole('button', { name: 'Зарегистрироваться' }).click();
  await expect(page.getByRole('alert')).toHaveText('Email уже используется');
  await page.screenshot({ path: `tests/reports/e2e/T-014/S2-${bp}.png`, fullPage: true });
});
```

Не так:
```ts
test('регистрация', async ({ page }) => {
  await page.goto('/register');
  await page.click('.form > button');
  await page.waitForTimeout(2000);
  // работает
});
```
(нет привязки к сценарию, селектор по структуре, ожидание таймером, нет expect и скриншота, один брейкпоинт)

## Ворота

- Каждый UI-сценарий задачи имеет тест в tests/e2e/T-NNN.spec.ts и зелёный на трёх брейкпоинтах.
- 3 скриншота на сценарий приложены в PR; консоль без ошибок, относящихся к сценарию; нет flaky.
- Раздел «E2E smoke T-NNN» заполнен; validate_artifact.py без ошибок.
- Общие правила: qa не правит код; спека e2e — артефакт qa, реализатор её не редактирует без согласования в PR.

## Ссылки

- assets/T-NNN.spec.ts — шаблон спеки с тремя брейкпоинтами, сбором консоли и проверкой горизонтальной прокрутки.
