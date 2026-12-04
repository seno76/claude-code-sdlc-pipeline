// tests/e2e/T-NNN.spec.ts — smoke по критериям приёмки задачи T-NNN на трёх брейкпоинтах.
// Заполняет qa (скилл e2e-smoke). Один test() на Gherkin-сценарий. Селекторы — только getByRole/getByLabel/getByTestId.
import { test, expect, type Page } from '@playwright/test';
import * as fs from 'node:fs';

const TASK = 'T-NNN';
const BASE_URL = process.env.E2E_BASE_URL ?? 'http://localhost:8080';
const REPORT_DIR = `tests/reports/e2e/${TASK}`;

const BREAKPOINTS = {
  mobile: { width: 375, height: 812 },
  tablet: { width: 768, height: 1024 },
  desktop: { width: 1280, height: 800 },
} as const;

type Bp = keyof typeof BREAKPOINTS;

async function shot(page: Page, scenario: string, bp: Bp) {
  fs.mkdirSync(REPORT_DIR, { recursive: true });
  await page.screenshot({ path: `${REPORT_DIR}/${scenario}-${bp}.png`, fullPage: true });
}

async function expectNoHorizontalScroll(page: Page) {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth,
  );
  expect(overflow, 'горизонтальная прокрутка на брейкпоинте').toBeLessThanOrEqual(0);
}

function collectConsole(page: Page, bp: Bp) {
  fs.mkdirSync(REPORT_DIR, { recursive: true });
  const errors: string[] = [];
  page.on('console', (msg) => {
    if (msg.type() === 'error') {
      const line = `[${bp}] ${msg.text()}`;
      errors.push(line);
      fs.appendFileSync(`${REPORT_DIR}/console.log`, line + '\n');
    }
  });
  page.on('response', (res) => {
    if (res.status() >= 400) {
      fs.appendFileSync(`${REPORT_DIR}/console.log`, `[${bp}] HTTP ${res.status()} ${res.url()}\n`);
    }
  });
  return errors;
}

for (const [bpName, viewport] of Object.entries(BREAKPOINTS) as [Bp, (typeof BREAKPOINTS)[Bp]][]) {
  test.describe(`${TASK} @ ${bpName} ${viewport.width}x${viewport.height}`, () => {
    test.use({ viewport, baseURL: BASE_URL, trace: 'retain-on-failure' });

    let consoleErrors: string[];

    test.beforeEach(async ({ page }) => {
      consoleErrors = collectConsole(page, bpName);
      // Подготовка данных — через API/фикстуры, не через UI:
      // await request.post('/api/test/seed', { data: { ... } });
    });

    test.afterEach(async () => {
      expect(consoleErrors, 'ошибки в консоли браузера').toEqual([]);
    });

    test('S1: <Given/When/Then сценария 1 одной строкой>', async ({ page }) => {
      await page.goto('/<маршрут>');
      // When
      await page.getByLabel('<подпись поля>').fill('<значение>');
      await page.getByRole('button', { name: '<текст кнопки>' }).click();
      // Then — видимый результат из сценария
      await expect(page.getByRole('status')).toHaveText('<ожидаемый текст>');
      await expectNoHorizontalScroll(page);
      await shot(page, 'S1', bpName);
    });

    test('S2: <сценарий 2>', async ({ page }) => {
      await page.goto('/<маршрут>');
      // ...
      await expect(page).toHaveURL(/<ожидаемый-url>/);
      await expectNoHorizontalScroll(page);
      await shot(page, 'S2', bpName);
    });
  });
}
