/* Рендер BPMN-схемы процесса из window.PROCESS (process-data.js).
   Не правится под конкретный процесс: всё, что меняется, — в данных.
   Раскладка — сетка: дорожка (lane) × колонка (col). Дорожка «Данные» добавляется снизу сама. */
{
const P = window.PROCESS;
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const $ = id => document.getElementById(id);

// Размеры сетки: шаг колонки больше ширины задачи на 40 px — место под изломы стрелок.
const LW = 40, PADX = 30, COLW = 200, TW = 164, TH = 64, R = 18, GD = 27, FILEH = 200, PADR = 40;
const lanes = P.lanes.map(l => ({...l, h: l.h || 160}));
let y = 0; for (const l of lanes) { l.top = y; y += l.h; }
const filesTop = y, H = y + FILEH;
const maxCol = Math.max(...P.nodes.map(n => n.col), ...(P.files || []).map(f => f.col));
const W = LW + PADX + maxCol * COLW + TW + PADR + 40;
const laneOf = id => lanes.find(l => l.id === id);
const cxOf = col => LW + PADX + col * COLW + TW / 2;

const N = {}; for (const n of P.nodes) {
  const l = laneOf(n.lane), cx = cxOf(n.col), cy = l.top + l.h / 2;
  const hw = n.type === 'task' ? TW / 2 : n.type === 'gateway' ? GD : R;
  const hh = n.type === 'task' ? TH / 2 : hw;
  N[n.id] = {...n, cx, cy, L: cx - hw, Rt: cx + hw, T: cy - hh, B: cy + hh};
}
const F = {}; for (const f of P.files || []) F[f.id] = {...f, x: cxOf(f.col) - 15, y: filesTop + 36};
const hasCore = P.nodes.some(n => n.core);

// Связи с данными берутся из входов и выходов узлов: {file:"id"} → пунктир файл ↔ шаг.
const assoc = {};
for (const n of P.nodes) for (const [k, dir] of [['in', 'in'], ['out', 'out']])
  for (const it of n[k] || []) if (it.file && it.line !== false) {
    const key = it.file + '|' + n.id;
    assoc[key] = assoc[key] && assoc[key] !== dir ? 'both' : dir;
  }

function edge(fl) {
  const a = N[fl.from], b = N[fl.to];
  if (fl.back || b.col <= a.col) {           // возврат: вверх над обоими узлами, влево, вниз
    const yr = Math.min(a.T, b.T) - 22;
    return {d: `M${a.cx},${a.T}V${yr}H${b.cx}V${b.T - 2}`, back: true, lx: (a.cx + b.cx) / 2, ly: yr - 6};
  }
  if (Math.abs(a.cy - b.cy) < 1) return {d: `M${a.Rt},${a.cy}H${b.L - 2}`, lx: a.Rt + 6, ly: a.cy - 8};
  const mx = a.Rt + Math.min(20, (b.L - a.Rt) / 2);
  return {d: `M${a.Rt},${a.cy}H${mx}V${b.cy}H${b.L - 2}`, lx: mx - 6, ly: b.cy - 8, end: true};
}

function svg() {
  const s = [];
  s.push(`<svg viewBox="0 0 ${W} ${H}" style="min-width:${Math.round(W * 0.85)}px" role="img" aria-label="${esc('BPMN-схема: ' + P.title)}"><defs>
<marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto"><path d="M0,0L10,5L0,10z" fill="var(--acc)"/></marker>
<marker id="ag" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0L10,5L0,10z" fill="var(--mute)"/></marker>
<g id="doc"><path d="M0,0h22l8,8v30h-30z" fill="var(--bg)" stroke="currentColor" stroke-width="1.6"/><path d="M22,0v8h8" fill="none" stroke="currentColor" stroke-width="1.6"/></g></defs>`);
  // дорожки
  s.push(`<rect x="${LW}" y="${filesTop}" width="${W - LW}" height="${FILEH}" fill="var(--lane)"/>`);
  s.push(`<g stroke="var(--rule)" stroke-width="1.2" fill="none"><rect x="1" y="1" width="${W - 2}" height="${H - 2}"/><line x1="${LW}" y1="1" x2="${LW}" y2="${H - 1}"/>`);
  for (const l of lanes.slice(1)) s.push(`<line x1="1" y1="${l.top}" x2="${W - 1}" y2="${l.top}"/>`);
  s.push(`<line x1="1" y1="${filesTop}" x2="${W - 1}" y2="${filesTop}"/></g><g class="lane-t">`);
  for (const l of lanes) s.push(`<text transform="translate(26 ${l.top + l.h / 2}) rotate(-90)">${esc(l.name)}</text>`);
  s.push(`<text transform="translate(26 ${filesTop + FILEH / 2}) rotate(-90)">${esc(P.filesLane || 'Данные')}</text></g>`);
  // связи с данными — под узлами
  s.push('<g class="as">');
  for (const [k, dir] of Object.entries(assoc)) {
    const [fid, nid] = k.split('|'), f = F[fid], n = N[nid]; if (!f || !n) continue;
    const ends = dir === 'in' ? 'marker-end="url(#ag)"' : dir === 'out' ? 'marker-start="url(#ag)"' : 'marker-start="url(#ag)" marker-end="url(#ag)"';
    s.push(`<path d="M${f.x + 15},${f.y - 2}L${n.cx},${n.B + 2}" ${ends}/>`);
  }
  s.push('</g>');
  // поток
  const labels = [];
  s.push('<g class="fl">');
  for (const fl of P.flows) {
    const e = edge(fl);
    s.push(`<path d="${e.d}"${e.back ? ' stroke-dasharray="7 5"' : ''}/>`);
    if (fl.label) labels.push(`<text x="${e.lx}" y="${e.ly}"${e.back ? ' text-anchor="middle"' : e.end ? ' text-anchor="end"' : ''}>${esc(fl.label)}</text>`);
  }
  s.push(`</g><g class="fl-t">${labels.join('')}</g>`);
  // узлы
  for (const n of Object.values(N)) {
    const cls = ['node', n.type, n.core ? 'core' : hasCore && n.type !== 'start' && n.type !== 'end' ? 'aux' : ''].join(' ');
    const open = (n.in?.length || n.out?.length || n.does) ? ' tabindex="0" role="button"' : '';
    s.push(`<g class="${cls}" data-s="${esc(n.id)}"${open} aria-label="${esc((n.title || n.label || '') + (n.sub ? ': ' + n.sub : ''))}">`);
    if (n.type === 'task') {
      s.push(`<rect x="${n.L}" y="${n.T}" width="${TW}" height="${TH}" rx="10"/>`);
      s.push(`<text x="${n.cx}" y="${n.cy - 6}" class="t1">${esc(n.title)}</text><text x="${n.cx}" y="${n.cy + 13}" class="t2">${esc(n.sub || '')}</text>`);
      if (open) s.push(`<text x="${n.Rt - 10}" y="${n.T + 15}" class="plus">+</text>`);
    } else if (n.type === 'gateway') {
      s.push(`<path d="M${n.cx},${n.T}L${n.Rt},${n.cy}L${n.cx},${n.B}L${n.L},${n.cy}Z"/><text x="${n.cx}" y="${n.cy + 6}" class="gx">×</text>`);
      s.push(`<text x="${n.cx}" y="${n.B + 18}" class="t2 cap">${esc(n.title || '')}</text>`);
    } else {
      s.push(`<circle cx="${n.cx}" cy="${n.cy}" r="${R}"/>`);
      (n.label || '').split('\n').forEach((t, i) => s.push(`<text x="${n.cx}" y="${n.B + 18 + i * 15}" class="t2 cap">${esc(t)}</text>`));
    }
    s.push('</g>');
  }
  // файлы
  for (const f of Object.values(F)) {
    s.push(`<g class="file${f.missing ? ' missing' : ''}" data-f="${esc(f.id)}" tabindex="0" role="button" aria-label="${esc(f.name + ', ' + f.format)}">`);
    s.push(`<rect class="fh" x="${f.x - 35}" y="${f.y - 8}" width="100" height="108" rx="6"/><use href="#doc" transform="translate(${f.x} ${f.y})"/>`);
    s.push(`<text x="${f.x + 15}" y="${f.y + 58}">${esc(f.name)}</text><text x="${f.x + 15}" y="${f.y + 73}" class="fmt">${esc(f.format)}</text>`);
    if (f.missing) s.push(`<text x="${f.x + 15}" y="${f.y + 88}" class="miss">${esc(f.missing === true ? 'нет доступа' : f.missing)}</text>`);
    s.push('</g>');
  }
  s.push('</svg>');
  return s.join('');
}

// Пример данных: f — поля записи [поле, пример, что значит]; tb — таблица; tx — текст как есть.
function block(b) {
  const cap = b.cap ? `<div class="cap">${esc(b.cap)}</div>` : '';
  if (b.t === 'f') return cap + `<div class="xt"><table class="kv"><thead><tr><th>Поле</th><th>Пример</th><th>Что значит</th></tr></thead><tbody>${b.rows.map(r => `<tr><td class="k">${esc(r[0])}</td><td>${esc(r[1])}</td><td>${esc(r[2])}</td></tr>`).join('')}</tbody></table></div>`;
  if (b.t === 'tb') return cap + `<div class="xt"><table><thead><tr>${b.cols.map(c => `<th>${esc(c)}</th>`).join('')}</tr></thead><tbody>${b.rows.map(r => `<tr>${r.map(c => `<td>${esc(c)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
  return cap + `<pre>${esc(b.v)}</pre>`;
}
function fileTemplate(f) {
  return {t: 'tb', cap: 'Шаблон', cols: ['Поле', 'Тип', 'Пример', 'Что значит'], rows: f.fields || []};
}
function item(it) {
  const f = it.file ? F[it.file] : null;
  const name = it.n || f?.name, fmt = it.f || (f ? f.format + (f.desc ? ': ' + f.desc : '') : '');
  const ex = it.ex || (f ? [fileTemplate(f)] : []);
  return `<div class="it"><b>${esc(name)}</b><div class="f">${esc(fmt)}</div>${ex.map(block).join('')}${it.note ? `<p class="n">${esc(it.note)}</p>` : ''}</div>`;
}
function showNode(id) {
  const n = N[id]; if (!n) return;
  const col = (h, a) => `<div><h4>${h}</h4>${a?.length ? a.map(item).join('') : '<p class="note">—</p>'}</div>`;
  $('panel').innerHTML = `<h3>${esc(n.title || n.label)}</h3><p class="who">${esc(n.who || '')}${n.core ? '<span class="tag core">основной шаг</span>' : ''}</p><p>${esc(n.does || '')}</p><div class="cols">${col('Вход', n.in)}${col('Выход', n.out)}</div>`;
  mark('s', id);
}
function showFile(id) {
  const f = F[id]; if (!f) return;
  const users = P.nodes.filter(n => [...(n.in || []), ...(n.out || [])].some(i => i.file === id)).map(n => n.title || n.label);
  $('panel').innerHTML = `<h3>${esc(f.name)} <span class="tag">${esc(f.format)}</span></h3><p class="who">${esc(f.path || '')}</p><p>${esc(f.desc || '')}</p>${block(fileTemplate(f))}${f.example ? block({t: 'tx', cap: 'Пример', v: f.example}) : ''}${f.missing ? `<p class="n miss-t">${esc(f.missing === true ? 'Нет доступа: пример условный.' : f.missing)}</p>` : ''}<p class="note">Используют: ${esc(users.join(', ') || '—')}</p>`;
  mark('f', id);
}
function mark(kind, id) {
  document.querySelectorAll('.on').forEach(e => e.classList.remove('on'));
  document.querySelectorAll(`[data-${kind}="${CSS.escape(id)}"]`).forEach(e => e.classList.add('on'));
  document.querySelectorAll('.chips button').forEach(b => b.setAttribute('aria-pressed', b.dataset[kind] === id));
  try { history.replaceState(null, '', '#' + kind + '-' + id.replace(/[^A-Za-z0-9-]/g, '')); } catch (e) {}
}
function open(el) { if (el.dataset.s) showNode(el.dataset.s); else if (el.dataset.f) showFile(el.dataset.f); }

// таблица этапов — читается без схемы (узкий экран, печать)
function stepsTable() {
  const names = a => (a || []).map(i => i.n || F[i.file]?.name).filter(Boolean).join(', ') || '—';
  return P.nodes.filter(n => n.type === 'task' || n.type === 'gateway').map(n =>
    `<tr><td>${n.type === 'gateway' ? '◇' : esc((n.title || '').split(' ')[0])}</td><td><b>${esc(n.title)}</b>${esc(n.does || '')}</td><td>${esc(n.who || laneOf(n.lane).name)}</td><td>${esc(names(n.in))}</td><td>${esc(names(n.out))}</td></tr>`).join('');
}

document.title = P.title;
$('title').textContent = P.title;
$('lead').textContent = P.lead;
$('in').textContent = P.input; $('out').textContent = P.output;
document.documentElement.style.setProperty('--acc', P.accent || '#2563EB');
$('fig').innerHTML = svg();
$('chips').innerHTML = P.nodes.filter(n => n.does).map(n => `<button type="button" data-s="${esc(n.id)}" aria-pressed="false">${esc(n.chip || n.title || n.label)}</button>`).join('');
$('fchips').innerHTML = (P.files || []).map(f => `<button type="button" data-f="${esc(f.id)}" aria-pressed="false">${esc(f.name)}</button>`).join('');
$('steps').innerHTML = stepsTable();
$('next').textContent = P.next || '';
if (!P.next) $('next-band').hidden = true;
$('date').textContent = P.date ? 'Схема отражает процесс на ' + P.date.split('-').reverse().join('.') + '.' : '';
const onAct = e => { const el = e.target.closest('[data-s],[data-f]'); if (el && !el.closest('#panel')) open(el); };
document.addEventListener('click', onAct);
document.addEventListener('keydown', e => { if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('svg [data-s],svg [data-f]')) { e.preventDefault(); open(e.target); } });
const h = location.hash.match(/^#([sf])-(.+)$/);
const first = P.nodes.find(n => n.type === 'start');
const slug = id => id.replace(/[^A-Za-z0-9-]/g, '');
if (h && h[1] === 's') showNode(P.nodes.find(n => slug(n.id) === h[2])?.id);
if (h && h[1] === 'f') showFile((P.files || []).find(f => slug(f.id) === h[2])?.id);
if (!$('panel').innerHTML && first) showNode(first.id);
}
