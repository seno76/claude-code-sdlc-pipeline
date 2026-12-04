#!/usr/bin/env node
// Проверка раскладки веб-интерфейса: ничего не налезает, всё внутри своего контейнера, текст не обрезан,
// ряды выровнены, промежутки одинаковые, элементы на своих местах относительно утверждённого эталона.
//
//   node check_layout.mjs <страница.html|URL> [--scope <css>] [--viewports 375x800,768x1024,1280x800]
//        [--long] [--grid 4] [--golden <файл.json> [--record]] [--browser <chrome/msedge>]
//
//   --scope     корень проверки (по умолчанию body); можно несколько через «;» — каждый проверяется отдельно
//   --long      дополнительный прогон с удлинёнными строками (+40 % к каждому тексту) — ловит обрезку и переносы
//   --grid N    промежутки между соседями ряда должны быть кратны N px (шкала токенов); 0 — не проверять
//   --golden    эталон геометрии: без --record сравнивает (допуск 1 px), с --record записывает текущую
//               геометрию — записывать только после того, как человек утвердил снимок экрана
// Элемент проверки — видимый лист раскладки: [data-cmp], button, input, select, textarea, a, img, svg, label,
// [role], а также блок с собственным текстом. Задуманное наложение помечается data-overlap-ok на общем предке.
// Нужен playwright-core (npm) и Chrome/Edge. Exit 0 — чисто, 1 — нарушения («вьюпорт: проблема»), 2 — не запустилось.

import { createRequire } from "node:module";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const require = createRequire(import.meta.url);
let chromium;
try { ({ chromium } = require("playwright-core")); } catch {
  console.error("нет пакета playwright-core: npm i playwright-core (или NODE_PATH на его node_modules)");
  process.exit(2);
}
const args = process.argv.slice(2);
const opt = (n, d = null) => { const i = args.indexOf(n); return i >= 0 ? args[i + 1] : d; };
const flag = (n) => args.includes(n);
const target = args.find((a, i) => !a.startsWith("--") && !(i > 0 && args[i - 1].startsWith("--") && !["--long", "--record"].includes(args[i - 1])));
if (!target) { console.error("укажите страницу: node check_layout.mjs page.html"); process.exit(2); }
const url = /^https?:|^file:/.test(target) ? target : pathToFileURL(resolve(target)).href;
const scopes = (opt("--scope", "body")).split(";").map((s) => s.trim()).filter(Boolean);
const viewports = opt("--viewports", "375x800,768x1024,1280x800").split(",").map((v) => v.split("x").map(Number));
const grid = Number(opt("--grid", "0"));
const goldenPath = opt("--golden");
const record = flag("--record");
const exe = [opt("--browser"), process.env.CATALOG_BROWSER, "C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", "/usr/bin/google-chrome", "/usr/bin/chromium",
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"].filter(Boolean).find((p) => existsSync(p));

const TOL = 1;  // допуск 1 px: субпиксельное округление браузера, не ошибка раскладки
const errors = [];
const golden = goldenPath && existsSync(goldenPath) && !record ? JSON.parse(readFileSync(goldenPath, "utf-8")) : null;
const recorded = {};

const browser = await chromium.launch(exe ? { executablePath: exe } : {});
for (const long of flag("--long") ? [false, true] : [false]) {
  for (const [w, h] of viewports) {
    const tag = `${w}×${h}${long ? " длинные строки" : ""}`;
    const page = await browser.newPage({ viewport: { width: w, height: h } });
    await page.goto(url);
    await page.addStyleTag({ content: "*,*::before,*::after{transition:none!important;animation:none!important}" });
    if (long) await page.evaluate(() => {
      // псевдолокализация: каждый видимый текст длиннее на 40 % — как в длинных переводах
      const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      for (let n; (n = walk.nextNode());) {
        const t = n.textContent; if (t.trim().length < 2) continue;
        n.textContent = t + " " + "Ж".repeat(Math.ceil(t.trim().length * 0.4));
      }
    });
    const res = await page.evaluate(({ scopes, TOL, grid }) => {
      const out = { errs: [], geo: {} };
      const LEAF = "[data-cmp],button,input,select,textarea,a,img,svg,label,[role]";
      const vis = (e) => { const s = getComputedStyle(e); const r = e.getBoundingClientRect();
        return s.display !== "none" && s.visibility !== "hidden" && +s.opacity > 0 && r.width > 0 && r.height > 0; };
      const ownText = (e) => [...e.childNodes].some((c) => c.nodeType === 3 && c.textContent.trim());
      const name = (e) => {
        const base = e.dataset.cmp ? `${e.dataset.cmp}${e.dataset.variant ? "." + e.dataset.variant : ""}${e.dataset.state ? ":" + e.dataset.state : ""}`
          : e.id ? `#${e.id}` : (e.getAttribute("aria-label") || e.textContent.trim().slice(0, 24) || e.tagName.toLowerCase());
        return `${e.tagName.toLowerCase()}«${base}»`;
      };
      const R = (e) => { const r = e.getBoundingClientRect(); return { x: r.x + scrollX, y: r.y + scrollY, w: r.width, h: r.height }; };
      const inter = (a, b) => Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x) > TOL && Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y) > TOL;
      const clipAncestor = (e) => { for (let p = e.parentElement; p; p = p.parentElement) {
        const s = getComputedStyle(p); if (/(hidden|auto|scroll|clip)/.test(s.overflowX + s.overflowY)) return p; } return null; };
      if (document.scrollingElement.scrollWidth > innerWidth + TOL)
        out.errs.push(`страница шире окна на ${document.scrollingElement.scrollWidth - innerWidth} px — горизонтальная прокрутка`);
      for (const sel of scopes) for (const root of document.querySelectorAll(sel)) {
        const all = [...root.querySelectorAll(LEAF + ",*")].filter((e) => vis(e) && (e.matches(LEAF) || ownText(e)));
        // лист — элемент, внутри которого нет другого элемента проверки (кнопка, а не её значок внутри)
        const leaves = all.filter((e) => !(e.matches("svg *")) && !all.some((o) => o !== e && e.contains(o) && !e.matches("svg")));
        const rects = leaves.map((e) => [e, R(e)]);
        // 1. наложения
        for (let i = 0; i < rects.length; i++) for (let j = i + 1; j < rects.length; j++) {
          const [a, ra] = rects[i], [b, rb] = rects[j];
          if (a.contains(b) || b.contains(a) || !inter(ra, rb)) continue;
          let p = a.parentElement; while (p && !p.contains(b)) p = p.parentElement;
          if (p && p.closest("[data-overlap-ok]")) continue;
          out.errs.push(`${name(a)} налезает на ${name(b)}`);
        }
        for (const [e, r] of rects) {
          // 2. внутри своего контейнера (ближайший предок с обрезкой или корень проверки)
          const box = clipAncestor(e) || root; const rb = R(box);
          if (r.x < rb.x - TOL || r.y < rb.y - TOL || r.x + r.w > rb.x + rb.w + TOL || r.y + r.h > rb.y + rb.h + TOL)
            out.errs.push(`${name(e)} выходит за ${name(box)}`);
          // 3. текст не обрезан (обрезка «…» допустима, только если полный текст доступен подсказкой)
          const s = getComputedStyle(e);
          if ((e.scrollWidth > e.clientWidth + TOL || e.scrollHeight > e.clientHeight + TOL) && e.clientWidth > 0
              && /(hidden|clip)/.test(s.overflowX + s.overflowY) && !(s.textOverflow === "ellipsis" && e.title))
            out.errs.push(`${name(e)}: текст обрезан (${e.scrollWidth}×${e.scrollHeight} в ${e.clientWidth}×${e.clientHeight})`);
          out.geo[`${sel}|${name(e)}`] = [Math.round(r.x), Math.round(r.y), Math.round(r.w), Math.round(r.h)];
        }
        // 4. ряды: выравнивание по центру и одинаковые промежутки между соседями в flex-ряду
        for (const c of [root, ...root.querySelectorAll("*")]) {  // корень тоже может быть рядом
          const s = getComputedStyle(c);
          if (!(s.display.includes("flex") && !s.flexDirection.startsWith("column") && s.flexWrap === "nowrap")) continue;
          const kids = [...c.children].filter(vis).map((k) => [k, R(k)]);
          if (kids.length < 2) continue;
          if (s.alignItems === "center") for (const [k, r] of kids) {
            const cy = kids[0][1].y + kids[0][1].h / 2;
            if (Math.abs(r.y + r.h / 2 - cy) > TOL) out.errs.push(`${name(k)} не выровнен по центру ряда ${name(c)} (${(r.y + r.h / 2 - cy).toFixed(1)} px)`);
          }
          const gaps = kids.slice(1).map(([, r], i) => r.x - (kids[i][1].x + kids[i][1].w));
          const auto = [...c.children].some((k) => /auto/.test(getComputedStyle(k).marginLeft + getComputedStyle(k).marginRight));
          if (!auto && kids.length >= 3 && Math.max(...gaps) - Math.min(...gaps) > TOL && !/space-/.test(s.justifyContent))
            out.errs.push(`${name(c)}: разные промежутки между элементами ряда (${gaps.map((g) => g.toFixed(0)).join(", ")} px)`);
          if (grid) for (const g of gaps) if (g > TOL && Math.abs(g / grid - Math.round(g / grid)) * grid > TOL)
            { out.errs.push(`${name(c)}: промежуток ${g.toFixed(1)} px не кратен шагу ${grid} px`); break; }
        }
      }
      return out;
    }, { scopes, TOL, grid });
    for (const e of [...new Set(res.errs)]) errors.push(`${tag}: ${e}`);
    // 5. на своих местах — сравнение с утверждённым эталоном геометрии
    if (!long) {
      if (record) recorded[`${w}x${h}`] = res.geo;
      else if (golden) {
        const ref = golden[`${w}x${h}`] || {};
        for (const [k, v] of Object.entries(ref)) {
          const now = res.geo[k];
          if (!now) errors.push(`${tag}: ${k} пропал (есть в эталоне)`);
          else if (v.some((x, i) => Math.abs(x - now[i]) > TOL)) errors.push(`${tag}: ${k} сдвинут/изменён: эталон ${v.join(",")} → ${now.join(",")}`);
        }
        for (const k of Object.keys(res.geo)) if (!(k in ref)) errors.push(`${tag}: ${k} — новый элемент, в эталоне его нет`);
      }
    }
    await page.close();
  }
}
await browser.close();
if (record && goldenPath) writeFileSync(goldenPath, JSON.stringify(recorded, null, 1));
for (const e of errors) console.log(e);
console.log(`вьюпортов: ${viewports.length}${flag("--long") ? " ×2 (длинные строки)" : ""}, нарушений: ${errors.length}${record ? `, эталон записан: ${goldenPath}` : golden ? ", сверено с эталоном" : ""}`);
process.exit(errors.length ? 1 : 0);
