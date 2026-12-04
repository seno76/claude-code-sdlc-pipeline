#!/usr/bin/env node
// Браузерная проверка живого каталога компонентов (design/components/index.html).
//
//   node test_catalog.mjs <catalog.html> [--shots <каталог для снимков>] [--browser <путь к chrome/msedge>]
//
// Нужен пакет playwright-core (npm) и установленный Chrome или Edge (или браузер Playwright).
// Проверки — по контракту скилла design-system (assets/components.md, «Живой каталог»):
//   1. страница открывается без ошибок в консоли и без исключений JS;
//   2. каждый образец [data-cmp][data-variant][data-state] видим, ненулевого размера, не выходит за свою ячейку
//      и не перекрывает соседние образцы;
//   3. каждое состояние визуально отличается от `default` того же варианта (снимки элементов не совпадают);
//   4. в каждом разделе есть живой образец [data-live] и переключатель [data-state-switch]; каждое значение
//      переключателя меняет вид живого образца, «—» возвращает исходный;
//   5. интерактивный компонент реагирует на действия: наведение и фокус с клавиатуры меняют вид;
//   6. тёмная тема меняет вид каждого раздела; снимки каждого раздела в обеих темах — в --shots.
// Exit 0 — всё прошло, 1 — есть ошибки (список «CMP-NN: проблема»), 2 — не запустилось.

import { createRequire } from "node:module";
import { existsSync, mkdirSync } from "node:fs";
import { resolve, join } from "node:path";
import { pathToFileURL } from "node:url";

const require = createRequire(import.meta.url);
let chromium;
try {
  ({ chromium } = require("playwright-core"));
} catch {
  try { ({ chromium } = await import("playwright-core")); } catch {
    console.error("нет пакета playwright-core: npm i playwright-core (или NODE_PATH на его node_modules)");
    process.exit(2);
  }
}

const args = process.argv.slice(2);
const opt = (name) => { const i = args.indexOf(name); return i >= 0 ? args[i + 1] : null; };
const file = args.find((a) => !a.startsWith("--") && args[args.indexOf(a) - 1]?.startsWith("--") !== true);
if (!file || !existsSync(file)) { console.error("укажите путь к каталогу: node test_catalog.mjs design/components/index.html"); process.exit(2); }
const shots = opt("--shots");
if (shots) mkdirSync(shots, { recursive: true });
const candidates = [opt("--browser"), process.env.CATALOG_BROWSER,
  "C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
  "/usr/bin/google-chrome", "/usr/bin/chromium", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"].filter(Boolean);
const executablePath = candidates.find((p) => existsSync(p));

const errors = [];
const fail = (where, msg) => errors.push(`${where}: ${msg}`);

const browser = await chromium.launch(executablePath ? { executablePath } : {});
// Сравнение снимков попиксельно на отдельной странице: побайтное сравнение PNG ненадёжно — одинаковый элемент
// в соседних ячейках сглаживается по-разному из-за дробных координат.
// «Видимо отличается» = доля пикселей, где хоть один канал разошёлся больше чем на DELTA, выше SHARE.
// Живой образец снимается в одном и том же месте, шума сглаживания нет: достаточно разницы в 4 единицы канала
// (оттенок наведения w-hover — 3–6 % яркости) на 0,2 % площади (≈ 2 px кольца фокуса у элемента 28 × 28 — 25 %).
const DELTA = 4;
const SHARE = 0.002;
const cmpPage = await browser.newPage();
async function same(a, b) {
  return cmpPage.evaluate(async ([a64, b64, DELTA, SHARE]) => {
    const load = (s) => new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = "data:image/png;base64," + s; });
    const [ia, ib] = await Promise.all([load(a64), load(b64)]);
    if (Math.abs(ia.width - ib.width) > 1 || Math.abs(ia.height - ib.height) > 1) return false;
    const w = Math.min(ia.width, ib.width), h = Math.min(ia.height, ib.height);
    const px = (img) => { const c = new OffscreenCanvas(w, h); const x = c.getContext("2d"); x.drawImage(img, 0, 0); return x.getImageData(0, 0, w, h).data; };
    const da = px(ia), db = px(ib);
    let diff = 0;
    for (let i = 0; i < da.length; i += 4)
      if (Math.abs(da[i] - db[i]) > DELTA || Math.abs(da[i + 1] - db[i + 1]) > DELTA || Math.abs(da[i + 2] - db[i + 2]) > DELTA) diff++;
    return diff / (w * h) <= SHARE;
  }, [a.toString("base64"), b.toString("base64"), DELTA, SHARE]);
}
const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 });
page.setDefaultTimeout(5000);  // зависшее действие — ошибка компонента, а не ожидание по 30 с
const t0 = Date.now();
const progress = (msg) => console.error(`[${((Date.now() - t0) / 1000).toFixed(0)} с] ${msg}`);
page.on("console", (m) => { if (m.type() === "error") fail("console", m.text()); });
page.on("pageerror", (e) => fail("pageerror", e.message));
await page.goto(pathToFileURL(resolve(file)).href);
await page.waitForLoadState("load");
// анимации останавливаем, чтобы снимки сравнивались детерминированно
await page.addStyleTag({ content: "*,*::before,*::after{animation-play-state:paused!important;transition:none!important;caret-color:transparent!important}" });

// data-na — неприменимые состояния из реестра («-focus (почему)»): их проверки пропускаются
const sections = await page.$$eval("section[id^='CMP-']", (s) => s.map((x) => ({ id: x.id, type: x.dataset.type || "", na: (x.dataset.na || "").split(/\s+/).filter(Boolean) })));
if (!sections.length) fail("каталог", "нет разделов section[id^='CMP-']");

progress(`разделов: ${sections.length}; геометрия`);
// 2. геометрия образцов
const geo = await page.$$eval("[data-cmp][data-state]", (els) => els.map((e) => {
  const r = e.getBoundingClientRect();
  const cell = e.closest("td,th,[data-cell]") || e.parentElement;
  const c = cell.getBoundingClientRect();
  const cs = getComputedStyle(e);
  return { key: `${e.dataset.cmp}.${e.dataset.variant}:${e.dataset.state}`, cmp: e.dataset.cmp,
    x: r.x + scrollX, y: r.y + scrollY, w: r.width, h: r.height,
    cx: c.x + scrollX, cy: c.y + scrollY, cw: c.width, ch: c.height,
    hidden: cs.display === "none" || cs.visibility === "hidden" };
}));
for (const g of geo) {
  if (g.hidden || g.w < 1 || g.h < 1) fail(g.cmp, `${g.key} невидим или нулевого размера`);
  else if (g.x < g.cx - 1 || g.y < g.cy - 1 || g.x + g.w > g.cx + g.cw + 1 || g.y + g.h > g.cy + g.ch + 1)
    fail(g.cmp, `${g.key} выходит за свою ячейку`);
}
for (let i = 0; i < geo.length; i++) for (let j = i + 1; j < geo.length; j++) {
  const a = geo[i], b = geo[j];
  if (a.w < 1 || b.w < 1) continue;
  const ox = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x);
  const oy = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y);
  if (ox > 1 && oy > 1) fail(a.cmp, `${a.key} перекрывается с ${b.key}`);
}

progress("сравнение состояний");
// 3. состояние отличается от default — по вычисленным стилям элемента и всех потомков (с ::before/::after).
// Картинки соседних ячеек сравнивать нельзя: дробные координаты сдвигают сглаживание текста до ~20 % пикселей.
const PROPS = ["color", "background-color", "background-image", "border-top-color", "border-right-color",
  "border-bottom-color", "border-left-color", "border-top-width", "border-top-style", "outline-style", "outline-width",
  "outline-color", "outline-offset", "box-shadow", "opacity", "filter", "transform", "width", "height",
  "font-weight", "text-decoration-line", "visibility", "display", "fill", "stroke"];  // cursor не в счёт: на снимке не виден
const signatures = await page.$$eval("[data-cmp][data-state]", (els, PROPS) => {
  const sig = (el) => {
    const out = [];
    for (const n of [el, ...el.querySelectorAll("*")]) {
      for (const pseudo of [null, "::before", "::after"]) {
        const cs = getComputedStyle(n, pseudo);
        if (pseudo && (cs.content === "none" || cs.content === "normal")) continue;
        out.push(n.tagName + (pseudo || "") + "{" + PROPS.map((p) => cs.getPropertyValue(p)).join(";") + (pseudo ? cs.content : "") + "}");
      }
      if (n.childNodes.length && [...n.childNodes].some((c) => c.nodeType === 3)) out.push("text:" + n.textContent.trim());
    }
    return out.join("|");
  };
  return els.map((e) => [`${e.dataset.cmp}.${e.dataset.variant}:${e.dataset.state}`, sig(e)]);
}, PROPS);
const sigOf = new Map(signatures);
let compared = 0;
for (const [key, s] of signatures) {
  const [base, st] = key.split(":");
  if (st === "default") continue;
  const def = sigOf.get(`${base}:default`);
  const cmp = key.split(".")[0];
  if (def === undefined) { fail(cmp, `${base}: нет образца default для сравнения`); continue; }
  compared++;
  if (s === def) fail(cmp, `${key} выглядит так же, как default (вычисленные стили совпадают)`);
}

// снимок с полями PAD вокруг элемента: кольцо фокуса и тень рисуются снаружи его границ
const PAD = 6;
const shot = async (loc) => {
  // в центр окна, а не «лишь бы виден»: иначе край образца у границы окна, поля PAD обрезаются,
  // и два снимка одного и того же вида получаются разной высоты
  await loc.evaluate((e) => e.scrollIntoView({ block: "center", inline: "center" }));
  const b = await loc.boundingBox();
  if (!b) return Buffer.alloc(0);
  return page.screenshot({ animations: "disabled", clip: { x: Math.max(0, b.x - PAD), y: Math.max(0, b.y - PAD), width: b.width + 2 * PAD, height: b.height + 2 * PAD } });
};

// 4–5. живой образец, переключатель состояний, реакция на действия
for (const { id, type, na } of sections) try {
  progress(`${id}: живой образец`);
  const sec = page.locator(`section[id="${id}"]`);
  const live = sec.locator("[data-live]").first();
  if (!(await live.count())) { fail(id, "нет живого образца [data-live]"); continue; }
  const sw = sec.locator("[data-state-switch]").first();
  if (!(await sw.count())) fail(id, "нет переключателя состояний [data-state-switch]");
  else {
    const values = await sw.locator("option").evaluateAll((o) => o.map((x) => x.value));
    await sw.selectOption("");
    const base = await shot(live);
    for (const v of values) {
      if (!v || v === "default") continue;
      await sw.selectOption(v);
      if (await same(base, await shot(live))) fail(id, `переключатель «${v}» не меняет живой образец`);
    }
    await sw.selectOption("");
    if (!(await same(base, await shot(live)))) fail(id, "«—» не возвращает живой образец в исходный вид");
  }
  if (type === "interactive") {
    const all = live.locator("[data-live-instance]");
    const n = await all.count();
    if (!n) { fail(id, "интерактивный, но нет [data-live-instance]"); continue; }
    // наведение — на каждый экземпляр: элемент, который перекрыт другим, мышью недоступен пользователю
    for (let k = 0; k < n && !na.includes("hover"); k++) {
      const one = all.nth(k);
      const name = await one.getAttribute("data-live-instance");
      await page.mouse.move(0, 0);
      const before = await shot(live);
      try {
        await one.hover({ timeout: 3000 });
      } catch (e) {
        const m = /<([^>]{0,120})>[^<]*intercepts pointer events/.exec(String(e.message));
        fail(id, `экземпляр «${name}» недоступен мышью${m ? `: его перекрывает <${m[1]}>` : ""}`);
        continue;
      }
      if (await same(before, await shot(live))) fail(id, `наведение на «${name}» не меняет вид`);
    }
    if (na.includes("focus")) continue;
    const inst = all.first();
    const before = await shot(live);
    await page.mouse.move(0, 0);
    await inst.evaluate((e) => { e.blur(); });
    // фокус именно с клавиатуры, чтобы сработал :focus-visible
    await inst.evaluate((e) => { const p = e.previousElementSibling || e.parentElement; p.setAttribute("tabindex", "-1"); p.focus(); });
    await page.keyboard.press("Tab");
    const focused = await inst.evaluate((e) => e === document.activeElement || e.contains(document.activeElement));
    if (!focused) fail(id, "живой образец не получает фокус с клавиатуры (Tab)");
    else if (await same(before, await shot(live))) fail(id, "фокус с клавиатуры не виден");
    await page.keyboard.press("Escape");
  }
} catch (e) {
  // сбой одного раздела — ошибка этого компонента, проверка остальных продолжается
  fail(id, `проверка прервана: ${String(e.message).split(/\r?\n/)[0]}`);
  await page.keyboard.press("Escape").catch(() => {});
}

progress("темы и снимки");
// 6. тёмная тема и снимки разделов
const theme = page.locator('[data-global="theme"]').first();
if (!(await theme.count())) fail("каталог", 'нет переключателя темы [data-global="theme"]');
else {
  const light = {};
  await theme.selectOption("light");
  for (const { id } of sections) {
    const loc = page.locator(`section[id="${id}"]`);
    light[id] = await shot(loc);
    if (shots) await loc.screenshot({ path: join(shots, `${id}-light.png`) });
  }
  await theme.selectOption("dark");
  for (const { id } of sections) {
    const loc = page.locator(`section[id="${id}"]`);
    const dark = await shot(loc);
    if (shots) await loc.screenshot({ path: join(shots, `${id}-dark.png`) });
    if (await same(light[id], dark)) fail(id, "тёмная тема не меняет вид раздела");
  }
}

await browser.close();
for (const e of errors) console.log(e);
console.log(`разделов: ${sections.length}, образцов: ${geo.length}, сравнений состояний: ${compared}, ошибок: ${errors.length}`);
process.exit(errors.length ? 1 : 0);
