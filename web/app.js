// PantaRhei karo haritası. Veri: data/<bölge>.js (python -m pantarhei.build_tiles).
// Değerler engelsiz kutunun binde biridir; bölgeler `reference` ile ortak ölçeğe gelir.
{
const $ = id => document.getElementById(id);
const canvas = $('map'), ctx = canvas.getContext('2d');
const MODELS = ['energy_balance', 'faiman', 'sapm'];  // ilk = ana sıcaklık modeli
const RAMP = [[32, 56, 120], [38, 116, 142], [72, 170, 130], [186, 206, 72], [253, 215, 55], [246, 136, 32]];
const PIECE = [{ id: 'A', cls: 'a', color: '#d6127e', dark: '#8c0a52' }, { id: 'B', cls: 'b', color: '#1257c9', dark: '#0a357e' }];
const REASONS = {  // verideki Türkçe gerekçe → sayfada görünen metin
  'merkezde DTM yok': 'no ground height data here (under water or a building)',
  'tabanda DSM/DTM yok': 'ground height data is missing',
  'taban zemin değil': 'something 0.5 m or taller stands here (tree, fence, object)',
  'su': 'water', 'bina': 'building', 'ray': 'rail', 'araç yolu ya da ray yatağı': 'roadway or rail bed',
};
const MATERIALS = { 'Katkısız referans HDPE (DOW DGDB-2480, 0,73 mm)': 'unstabilised reference HDPE (DOW DGDB-2480, 0.73 mm)' };
const regions = {};
let region = null, active = 1, metric = MODELS[0], view = null, history = [];
let pieces = [null, null];  // {key, i, yaw}: bölge, karo, yön indisi (0 → 0°, 1 → 90°)

const num = (v, d = 0) => v.toLocaleString('en-GB', { minimumFractionDigits: d, maximumFractionDigits: d });
const yawOf = p => regions[p.key].yaws[p.yaw];
const absolute = (p, model) => yawOf(p)[model][p.i] * regions[p.key].reference.rates[MODELS.indexOf(model)];
const beamOf = p => yawOf(p).beam[p.i] * regions[p.key].reference.beam_kwh;
const why = (r, i, yaw) => [...new Set(r.reasons[r.yaws[yaw].reason[i]].split('; ')
  .map(t => REASONS[t.replace(/ \(.*\)$/, '')] || 'ground type not known'))].join(', ');
const usable = (r, i, yaw) => r.yaws[yaw].status[i] === '0';

function ramp(t) {
  const x = Math.min(Math.max(t, 0), 1) * (RAMP.length - 1), k = Math.min(Math.floor(x), RAMP.length - 2), f = x - k;
  return RAMP[k].map((c, j) => Math.round(c + f * (RAMP[k + 1][j] - c)));
}

// ---- Bölge verisi ve altlık ----
function loadRegion(key) {
  if (regions[key]) return Promise.resolve(regions[key]);
  return new Promise((done, fail) => {
    const s = document.createElement('script');
    s.src = `data/${encodeURIComponent(key)}.js`;
    s.onload = () => { regions[key] = window.PANTARHEI[key]; prepare(regions[key]); done(regions[key]); };
    s.onerror = () => fail(new Error(key));
    document.body.append(s);
  });
}

const GROUND = { waterdeel: '#a9cbd8', wegdeel: '#cdcfcc', spoor: '#8b8f92', pand: '#a59a92' };
function prepare(r) {
  const { cols, rows } = r.grid, px = 10;  // altlık: 10 piksel/m
  const base = Object.assign(document.createElement('canvas'), { width: cols * px, height: rows * px });
  const c = base.getContext('2d');
  c.fillStyle = '#e6e8dc'; c.fillRect(0, 0, base.width, base.height);
  const poly = g => { c.beginPath(); for (const ring of g.r) { ring.forEach(([x, y], n) => c[n ? 'lineTo' : 'moveTo'](x * px, y * px)); c.closePath(); } };
  const order = Object.keys(GROUND);
  const sorted = [...r.ground].sort((p, q) => order.indexOf(p.c) - order.indexOf(q.c));
  for (const g of sorted) { poly(g); c.fillStyle = GROUND[g.c] || '#cdcfcc'; c.fill('evenodd'); }
  // Yüksek nesneler (DSM − DTM ≥ 0,5 m): yeşilimsi, kuzeybatıdan ışıklı.
  const h = Uint8Array.from(atob(r.heights_dm), ch => ch.charCodeAt(0)), n = 2 * cols;
  for (let y = 0; y < 2 * rows; y++) for (let x = 0; x < n; x++) {
    const v = h[y * n + x];
    if (v === 255 || v < 5) continue;
    const nw = x && y ? h[(y - 1) * n + x - 1] : v, slope = (v - (nw === 255 ? v : nw)) / 40;
    const l = 58 - Math.min(v, 150) / 9 + Math.max(-12, Math.min(12, slope * 12));
    c.fillStyle = `hsl(96 17% ${l}%)`; c.fillRect(x * px / 2, y * px / 2, px / 2, px / 2);
  }
  for (const g of sorted) if (g.c === 'pand') { poly(g); c.fillStyle = GROUND.pand; c.fill('evenodd'); c.strokeStyle = '#6f655e'; c.lineWidth = 2; c.stroke(); }
  r.base = base; r.layers = {};
  r.yaws.forEach(y => { y.sorted = y.energy_balance.filter(v => v !== null).sort((p, q) => p - q); });
}

function layer(r, yaw) {
  const key = metric + yaw;
  if (!r.layers[key]) {
    const { cols, rows } = r.grid, cv = Object.assign(document.createElement('canvas'), { width: cols, height: rows });
    const c = cv.getContext('2d'), im = c.createImageData(cols, rows);
    r.yaws[yaw][metric].forEach((v, i) => { if (v !== null) im.data.set([...ramp(v / 1000), 235], 4 * i); });
    c.putImageData(im, 0, 0); r.layers[key] = cv;
  }
  return r.layers[key];
}

// ---- Çizim ----
const size = () => ({ w: canvas.clientWidth, h: canvas.clientHeight });
function fit() {
  const { w, h } = size(), { cols, rows } = region.grid, s = Math.min((w - 24) / cols, (h - 24) / rows);
  view = { s, x: (w - cols * s) / 2, y: (h - rows * s) / 2, min: s };
}
function clamp() {
  const { w, h } = size(), { cols, rows } = region.grid, m = 60;
  view.x = Math.min(w - m, Math.max(m - cols * view.s, view.x)); view.y = Math.min(h - m, Math.max(m - rows * view.s, view.y));
}
function zoomAt(f, cx, cy) {
  const s = Math.min(60, Math.max(view.min * .8, view.s * f)), k = s / view.s;
  view.x = cx - (cx - view.x) * k; view.y = cy - (cy - view.y) * k; view.s = s; clamp(); draw();
}
let queued = false;
function draw() { if (!queued) { queued = true; requestAnimationFrame(() => { queued = false; paint(); }); } }
function paint() {
  if (!region || !view) return;
  const dpr = window.devicePixelRatio || 1, { w, h } = size();
  if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) { canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr); }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, w, h);
  const { cols, rows } = region.grid, { s, x, y } = view;
  ctx.imageSmoothingEnabled = true; ctx.drawImage(region.base, x, y, cols * s, rows * s);
  const yaw = pieces[active] ? pieces[active].yaw : 0;
  ctx.imageSmoothingEnabled = false; ctx.drawImage(layer(region, yaw), x, y, cols * s, rows * s);
  if (s >= 9) {
    ctx.strokeStyle = `rgba(19,36,46,${Math.min(.28, (s - 7) / 60)})`; ctx.lineWidth = 1; ctx.beginPath();
    for (let i = Math.max(0, Math.floor(-x / s)); i <= Math.min(cols, (w - x) / s); i++) { ctx.moveTo(x + i * s, y); ctx.lineTo(x + i * s, y + rows * s); }
    for (let i = Math.max(0, Math.floor(-y / s)); i <= Math.min(rows, (h - y) / s); i++) { ctx.moveTo(x, y + i * s); ctx.lineTo(x + cols * s, y + i * s); }
    ctx.stroke();
  }
  [1 - active, active].forEach(k => { if (pieces[k] && pieces[k].key === region.key) box(k); });
}
const middle = p => { const c = region.grid.cols; return [view.x + (p.i % c + .5) * view.s, view.y + (Math.floor(p.i / c) + .5) * view.s]; };
function box(k) {
  const p = drag && drag.k === k && drag.ghost ? { ...pieces[k], i: drag.ghost.i } : pieces[k], [cx, cy] = middle(p);
  const [L, W] = region.box_m, m = Math.max(view.s, 9);  // uzakta da görünür kalsın
  const [bw, bh] = p.yaw ? [W * m, L * m] : [L * m, W * m], up = Math.min(.45 * m, 16), st = PIECE[k];
  const bad = drag && drag.k === k && drag.ghost && !drag.ghost.ok;
  ctx.globalAlpha = bad ? .45 : 1;
  ctx.fillStyle = 'rgba(19,36,46,.35)'; ctx.fillRect(cx - bw / 2 + up * .6, cy - bh / 2 + up * .3, bw, bh);
  ctx.fillStyle = st.dark; ctx.fillRect(cx - bw / 2, cy - bh / 2 - up, bw, bh + up);
  ctx.fillStyle = st.color; ctx.fillRect(cx - bw / 2, cy - bh / 2 - up, bw, bh);
  ctx.strokeStyle = '#fff'; ctx.lineWidth = k === active ? 2.5 : 1; ctx.strokeRect(cx - bw / 2, cy - bh / 2 - up, bw, bh + up);
  ctx.fillStyle = '#fff'; ctx.font = `800 ${Math.max(11, Math.min(bw, bh) * .7)}px Overpass,sans-serif`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  ctx.fillText(st.id, cx, cy - up + 1); ctx.globalAlpha = 1;
}

// ---- Panel ----
function neighbourChange(p) {
  const r = regions[p.key], { cols, rows } = r.grid, v = yawOf(p).energy_balance, x = p.i % cols, y = Math.floor(p.i / cols);
  const near = [[1, 0], [-1, 0], [0, 1], [0, -1]].filter(([a, b]) => x + a >= 0 && x + a < cols && y + b >= 0 && y + b < rows)
    .map(([a, b]) => v[(y + b) * cols + x + a]).filter(q => q !== null);
  return near.length ? Math.max(...near.map(q => Math.abs(q / v[p.i] - 1))) * 100 : null;
}
function rdOf(p) { const g = regions[p.key].grid; return [g.x_min + p.i % g.cols + .5, g.y_max - Math.floor(p.i / g.cols) - .5]; }
function wgsOf(p) {
  const r = regions[p.key], [x, y] = rdOf(p), [[ax, bx, cx], [ay, by, cy]] = r.wgs84_to_rd, det = bx * cy - cx * by;
  return [r.center_wgs84[0] + ((x - ax) * cy - cx * (y - ay)) / det, r.center_wgs84[1] + (bx * (y - ay) - by * (x - ax)) / det];
}
function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }
function panel() {
  $('cards').replaceChildren(...pieces.map((p, k) => {
    const b = el('button', 'card ' + PIECE[k].cls); b.id = 'card-' + PIECE[k].cls; b.setAttribute('aria-pressed', k === active);
    b.onclick = () => { active = k; if (pieces[k] && pieces[k].key !== region.key) show(pieces[k].key); update(); $('card-' + PIECE[k].cls).focus(); };
    const top = el('span', 'top'); b.append(top);
    if (!p) { top.append(el('span', '', 'Box ' + PIECE[k].id)); b.append(el('small', '', 'Select it, then tap a tile on the map.')); return b; }
    const pct = yawOf(p).energy_balance[p.i] / 10, sorted = yawOf(p).sorted, slower = 100 * sorted.filter(v => v < pct * 10).length / sorted.length;
    top.append(el('span', '', `Box ${PIECE[k].id}`), el('span', '', `${num(pct)}%`));
    const bar = el('span', 'bar'), fill = el('i'); fill.style.width = Math.min(100, pct) + '%'; bar.append(fill);
    const ch = neighbourChange(p), [la, lo] = wgsOf(p);
    b.append(bar, el('small', '', `Ageing speed compared with an unobstructed spot. ${num(slower)}% of usable tiles are slower.`),
      el('small', '', ch === null ? 'No usable tile next to it.' : ch < 1 ? 'Moving it 1 m barely changes the result.' : `Moving it 1 m changes the result by up to ${num(ch)}%.`),
      el('small', '', `${la.toFixed(6)}, ${lo.toFixed(6)} · ${yawOf(p).yaw_deg ? 'long side north–south' : 'long side east–west'}${$('region').options.length > 1 ? ' · ' + regions[p.key].name : ''}`));
    return b;
  }));
  const [A, B] = pieces;
  if (A && B) {
    const less = MODELS.map(m => 100 * (1 - absolute(B, m) / absolute(A, m))), beam = 100 * (1 - beamOf(B) / beamOf(A));
    const v = less[0], lo = Math.min(...less), hi = Math.max(...less);
    $('verdict').textContent = Math.abs(v) < .5 ? 'A and B age at almost the same speed.' : `B ages ${num(Math.abs(v))}% ${v > 0 ? 'slower' : 'faster'} than A.`;
    const range = num(Math.abs(lo)) === num(Math.abs(hi)) && lo * hi > 0 ? 'All three temperature models agree.'
      : lo * hi < 0 ? 'The temperature models disagree on which one is slower.' : `${num(Math.min(Math.abs(lo), Math.abs(hi)))}–${num(Math.max(Math.abs(lo), Math.abs(hi)))}% depending on the temperature model.`;
    $('band').textContent = `${range} B gets ${num(Math.abs(beam))}% ${beam >= 0 ? 'less' : 'more'} direct sun.`;
  } else { $('verdict').textContent = 'Place both boxes to compare them.'; $('band').textContent = ''; }
  $('undo').disabled = !history.length; $('rotate').disabled = !pieces[active];
}
function update() {
  panel(); draw();
  try { localStorage.setItem('pantarhei-pieces', JSON.stringify({ pieces, active })); } catch { /* kayıt isteğe bağlı */ }
}
const say = t => { $('message').textContent = t; };
function place(k, key, i, yaw) {
  const r = regions[key];
  if (!usable(r, i, yaw)) { say(`Can’t place it here: ${why(r, i, yaw)}.`); draw(); return false; }
  history.push(JSON.stringify(pieces)); if (history.length > 50) history.shift();
  pieces[k] = { key, i, yaw }; say(''); update(); return true;
}
function rotate() {
  const p = pieces[active]; if (!p) return;
  if (!usable(regions[p.key], p.i, 1 - p.yaw)) say(`Can’t rotate it here: ${why(regions[p.key], p.i, 1 - p.yaw)}.`);
  else place(active, p.key, p.i, 1 - p.yaw);
}
function show(key) { region = regions[key]; $('region').value = key; fit(); notes(); draw(); }
function notes() {
  const [L, W, H] = region.box_m, m = s => num(s, 1);
  $('notes').replaceChildren(...[
    `The box is ${m(L)} × ${m(W)} × ${m(H)} m. Material model: ${MATERIALS[region.material] || region.material}. This compares two spots; it does not predict the lifetime of a real product.`,
    'Ageing speed is calculated from UV and surface temperature. 100% is a box with nothing around it.',
    `Weather: ${region.weather}. It is a typical year, not one specific year.`,
    'Height data (AHN4) is from 2020–2022. Buildings and trees added later are missing.',
    'Heights were measured when trees had no leaves. In summer, spots near trees are probably shadier than shown here.',
    'Tiles without colour can’t be used: there is a building, water, rail, a roadway or an obstacle. A coloured tile does not mean you have permission to use it.',
    'The boxes do not shade each other.',
  ].map(t => el('li', '', t)));
}

// ---- Fare, dokunma, klavye ----
let drag = null; const pointers = new Map();
const at = e => { const b = canvas.getBoundingClientRect(); return [e.clientX - b.left, e.clientY - b.top]; };
function tileAt(px, py) {
  const { cols, rows } = region.grid, x = Math.floor((px - view.x) / view.s), y = Math.floor((py - view.y) / view.s);
  return x < 0 || y < 0 || x >= cols || y >= rows ? null : y * cols + x;
}
function pieceAt(px, py) {
  return [active, 1 - active].find(k => {
    const p = pieces[k]; if (!p || p.key !== region.key) return false;
    const [cx, cy] = middle(p), r = Math.max(16, view.s * 1.1); return Math.abs(px - cx) < r && Math.abs(py - cy) < r;
  });
}
canvas.addEventListener('pointerdown', e => {
  if (!region) return;
  canvas.setPointerCapture(e.pointerId); const [x, y] = at(e); pointers.set(e.pointerId, [x, y]); $('tip').hidden = true;
  if (pointers.size > 1) { drag = null; return; }
  const k = pieceAt(x, y); drag = { x, y, vx: view.x, vy: view.y, k, moved: false };
  if (k !== undefined && k !== active) { active = k; update(); }
});
canvas.addEventListener('pointermove', e => {
  if (!region) return;
  const [x, y] = at(e);
  if (pointers.size === 2 && pointers.has(e.pointerId)) {
    const other = [...pointers].find(([id]) => id !== e.pointerId)[1], old = pointers.get(e.pointerId);
    const d = p => Math.hypot(p[0] - other[0], p[1] - other[1]); pointers.set(e.pointerId, [x, y]);
    zoomAt(d([x, y]) / Math.max(1, d(old)), (x + other[0]) / 2, (y + other[1]) / 2); return;
  }
  if (!drag) { hover(x, y, e.pointerType); return; }
  if (Math.hypot(x - drag.x, y - drag.y) > 5) drag.moved = true;
  if (!drag.moved) return;
  if (drag.k === undefined) { view.x = drag.vx + x - drag.x; view.y = drag.vy + y - drag.y; clamp(); }
  else { const i = tileAt(x, y); if (i !== null) drag.ghost = { i, ok: usable(region, i, pieces[drag.k].yaw) }; }
  draw();
});
function release(e, cancelled) {
  pointers.delete(e.pointerId); const d = drag; drag = null; if (!d || cancelled) { draw(); return; }
  if (d.ghost) place(d.k, region.key, d.ghost.i, pieces[d.k].yaw);
  else if (!d.moved && d.k === undefined) { const i = tileAt(d.x, d.y); if (i !== null) place(active, region.key, i, pieces[active] ? pieces[active].yaw : 0); }
  else draw();
}
canvas.addEventListener('pointerup', e => release(e, false));
canvas.addEventListener('pointercancel', e => release(e, true));
canvas.addEventListener('pointerleave', () => { $('tip').hidden = true; });
function hover(x, y, type) {
  const i = tileAt(x, y), tip = $('tip'); if (i === null || type === 'touch') { tip.hidden = true; return; }
  const yaw = pieces[active] ? pieces[active].yaw : 0;
  tip.textContent = usable(region, i, yaw) ? `Ageing ${num(region.yaws[yaw].energy_balance[i] / 10)}% · direct sun ${num(region.yaws[yaw].beam[i] / 10)}%` : `Not usable: ${why(region, i, yaw)}`;
  tip.hidden = false; const { w, h } = size();
  tip.style.left = Math.max(4, Math.min(w - tip.offsetWidth - 4, x + 14)) + 'px'; tip.style.top = Math.max(4, Math.min(h - tip.offsetHeight - 4, y + 14)) + 'px';
}
canvas.addEventListener('wheel', e => { e.preventDefault(); if (region) zoomAt(Math.exp(-e.deltaY * .0016), ...at(e)); }, { passive: false });
canvas.addEventListener('keydown', e => {
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key], p = pieces[active];
  if (step && p && p.key === region.key) {
    e.preventDefault(); const { cols, rows } = region.grid; let x = p.i % cols, y = Math.floor(p.i / cols);
    // Engelin üstünden atlayıp o yöndeki ilk uygun karoya geç.
    do { x += step[0]; y += step[1]; } while (x >= 0 && y >= 0 && x < cols && y < rows && !usable(region, y * cols + x, p.yaw));
    if (x < 0 || y < 0 || x >= cols || y >= rows) say('No usable tile in this direction.'); else place(active, region.key, y * cols + x, p.yaw);
  } else if (e.key === 'r' || e.key === 'R') rotate();
  else if (e.key === '1' || e.key === '2') { active = +e.key - 1; update(); }
});
$('zoom-in').onclick = () => zoomAt(1.5, size().w / 2, size().h / 2);
$('zoom-out').onclick = () => zoomAt(1 / 1.5, size().w / 2, size().h / 2);
$('zoom-fit').onclick = () => { fit(); draw(); };
$('rotate').onclick = rotate;
$('undo').onclick = () => { if (history.length) { pieces = JSON.parse(history.pop()); say(''); update(); } };
$('best').onclick = () => {
  let best = null; region.yaws.forEach((y, yaw) => y.energy_balance.forEach((v, i) => { if (v !== null && (!best || v < best.v)) best = { v, i, yaw }; }));
  place(active, region.key, best.i, best.yaw);
};
$('coord').onsubmit = e => {
  e.preventDefault();
  const text = $('coord-input').value.trim();
  let q = text.split(/\s*;\s*|,\s+|\s+/); if (q.length === 1) q = text.split(',');  // ondalık virgül de geçer: 52,09474 5,06009
  q = q.map(t => Number(t.replace(',', '.')));
  if (q.length !== 2 || q.some(v => !Number.isFinite(v))) { say('Enter two numbers: 52.09474, 5.06009 or 132584, 456327.'); return; }
  let [x, y] = q;
  if (Math.abs(x) <= 90) { const [la0, lo0] = region.center_wgs84, [[ax, bx, cx], [ay, by, cy]] = region.wgs84_to_rd, a = x - la0, b = y - lo0; [x, y] = [ax + bx * a + cx * b, ay + by * a + cy * b]; }
  const g = region.grid, c = Math.floor(x - g.x_min), r = Math.floor(g.y_max - y);
  if (c < 0 || r < 0 || c >= g.cols || r >= g.rows) { say('This point is outside the map.'); return; }
  place(active, region.key, r * g.cols + c, pieces[active] ? pieces[active].yaw : 0);
};
$('metric').onchange = e => { metric = e.target.value; draw(); };
$('region').onchange = async e => { try { await loadRegion(e.target.value); show(e.target.value); update(); } catch { say('Could not load the region data.'); } };
let lastW = 0; const resized = new ResizeObserver(() => { if (region) { if (Math.abs(size().w - lastW) > 1) fit(); lastW = size().w; draw(); } }); resized.observe(canvas);

// ---- Başlangıç ----
const near = (r, q) => {  // sıralı değerlerde q diliminde bir karo; örnek başlangıç yerleşimi
  const y = r.yaws[0], t = y.sorted[Math.floor(q * (y.sorted.length - 1))]; return { key: r.key, i: y.energy_balance.indexOf(t), yaw: 0 };
};
async function start() {
  document.querySelector('#scale i').style.background = `linear-gradient(90deg,${RAMP.map(c => `rgb(${c})`).join()})`;
  const list = window.PANTARHEI_REGIONS || [];
  if (!list.length) { $('verdict').textContent = 'No regions yet. First run: python -m pantarhei.build_tiles'; return; }
  $('region').append(...list.map(r => new Option(r.name, r.key)));
  await loadRegion(list[0].key);
  try {
    const s = JSON.parse(localStorage.getItem('pantarhei-pieces')) || {};
    for (const p of s.pieces || []) if (p && list.some(r => r.key === p.key)) await loadRegion(p.key);
    const good = p => p && regions[p.key] && regions[p.key].yaws[p.yaw] && usable(regions[p.key], p.i, p.yaw);
    if (s.pieces && s.pieces.every(good)) { pieces = s.pieces; active = s.active ? 1 : 0; }
  } catch { /* bozuk kayıt: örnekle başla */ }
  if (!pieces[0]) pieces = [near(regions[list[0].key], .8), near(regions[list[0].key], .25)];
  show(pieces[active].key); update();
}
start().catch(() => { $('verdict').textContent = 'Could not load the region data.'; });
}
