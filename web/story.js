// Главная страница: история одного дела, которая движется вместе с прокруткой.
// Все суммы, счета и даты берём из открытого файла.
"use strict";

const clamp = (value, low = 0, high = 1) => Math.min(high, Math.max(low, value));
const lerp = (from, to, part) => from + (to - from) * part;
const part = (p, from, to) => clamp((p - from) / (to - from));   // какая доля отрезка from–to пройдена
const smooth = x => x * x * (3 - 2 * x);
const calmMotion = matchMedia("(prefers-reduced-motion: reduce)");

const DAY_MS = 86400000;
const LIFT = 0.26;     // доля прокрутки, на которой поток поднялся, дальше едем вбок
const RED = "#ff3a1d";

/* Поток: толщина ленты равна сумме перевода, счета стоят слева направо по порядку переводов */
function flowScene(item) {
  const rows = item.tx_ids.map(id => state.byId.get(id)).sort((a, b) => a.timestamp.localeCompare(b.timestamp));
  const column = new Map(), sums = new Map(), first = rows[0].sender_account;
  // В кольце деньги приходят на тот же счёт: ставим его второй раз, в конце потока. Невидимый знак отличает копию
  if (item.kind === "Кольцо") rows.forEach((row, i) => { if (row.receiver_account === first) rows[i] = { ...row, receiver_account: first + "\u200b" }; });
  for (const row of rows) {
    if (!column.has(row.sender_account)) column.set(row.sender_account, 0);
    column.set(row.receiver_account, Math.max(column.get(row.receiver_account) || 0, column.get(row.sender_account) + 1));
    for (const [account, side] of [[row.sender_account, "sent"], [row.receiver_account, "got"]]) {
      const sum = sums.get(account) || { sent: 0, got: 0 };
      sum[side] += row.amount;
      sums.set(account, sum);
    }
  }
  const columns = [];
  column.forEach((place, account) => (columns[place] ||= []).push(account));
  return { item, rows, column, columns, sums, most: Math.max(...[...sums.values()].map(s => Math.max(s.sent, s.got))) };
}
function placeScene(scene, left, width, height, thick, spread = 1) {
  const { columns, column, rows, sums } = scene, wave = columns.every(list => list.length === 1), spots = new Map();
  columns.forEach((list, c) => list.forEach((account, i) => spots.set(account, {
    x: left + width * lerp(0.24, 0.79, c / (columns.length - 1)),
    y: wave ? (c % 2 ? 0.05 : -0.05) * height : (i - (list.length - 1) / 2) * spread * Math.min(0.17 * height, 0.5 * height / Math.max(1, list.length - 1)) })));
  scene.gap = width * 0.55 / (columns.length - 1);
  // Ленты у счёта лежат стопкой, сверху те, что приходят сверху
  const out = new Map(), into = new Map(), slot = (used, account, total, size) => {
    const from = used.get(account) ?? -total / 2;
    used.set(account, from + size);
    return from + size / 2;
  };
  const order = [...rows].sort((a, b) => spots.get(a.sender_account).y + spots.get(a.receiver_account).y - spots.get(b.sender_account).y - spots.get(b.receiver_account).y);
  scene.ribbons = order.map(row => {
    const a = spots.get(row.sender_account), b = spots.get(row.receiver_account), size = Math.max(2, row.amount * thick);
    // Часть денег остаётся у посредника, поэтому к его счёту лента сужается до суммы, которую он отправил дальше
    const { got, sent } = sums.get(row.receiver_account), keep = sent && sent < got ? sent / got : 1;
    return { row, size, end: size * keep, x0: a.x, x1: b.x, y0: a.y + slot(out, row.sender_account, sums.get(row.sender_account).sent * thick, size),
      y1: b.y + slot(into, row.receiver_account, got * keep * thick, size * keep) };
  });
  scene.sources = columns[0].map(account => ({ account, ...spots.get(account), size: sums.get(account).sent * thick }));
  scene.sinks = [...column.keys()].filter(account => !sums.get(account).sent).map(account => ({ account, ...spots.get(account), size: sums.get(account).got * thick, sum: sums.get(account).got }));
  scene.middle = [...column.keys()].filter(account => sums.get(account).sent && sums.get(account).got).map(account => ({ account, ...spots.get(account), size: Math.max(sums.get(account).sent, sums.get(account).got) * thick }));
  Object.assign(scene, { left, width });
}
function flowStory(items) {
  const scenes = items.map(flowScene), canvas = h("canvas", { "aria-hidden": "true" }), pen = canvas.getContext("2d");
  const title = h("h1", {}, "Куда ушли деньги");
  const intro = h("div", { class: "flow-intro" }, h("p", {}, "TRACE Lite проверяет переводы, собирает подозрительные в дела и объясняет каждую оценку. Решение принимает человек."),
    h("div", { class: "row" }, h("a", { class: "btn", href: "#cases" }, "Разобрать дела"), h("button", { type: "button", class: "btn quiet", onclick: chooseFile }, "Загрузить свой CSV")));
  const captions = scenes.map(({ item }) => h("article", { class: "flow-caption" }, h("h2", {}, item.kind), h("div", {}, h("p", {}, item.story),
    h("a", { class: "linkish", href: "#cases/" + encodeURIComponent(item.key) }, `Открыть дело, риск ${item.risk}`))));
  const stage = h("div", { class: "stage" }, canvas, h("div", { class: "flow-title" }, title, intro), captions);
  const box = h("section", { class: "flow", style: `height:${260 + scenes.length * 130}vh`, "aria-label": "Потоки денег из открытого файла" }, stage);
  let size = null, born = null;

  function measure() {
    const width = stage.clientWidth, height = stage.clientHeight, long = Math.max(width, 980), scale = Math.min(devicePixelRatio || 1, 2);
    canvas.width = width * scale; canvas.height = height * scale;
    const thick = (width < 700 ? 0.17 : 0.24) * height / Math.max(...scenes.map(s => s.most));
    scenes.forEach((scene, i) => placeScene(scene, i * long, long, height, thick));
    captions.forEach((caption, i) => { caption.style.left = i * long + "px"; caption.style.width = width + "px"; });
    size = { thick, width, height, long, scale, inset: parseFloat(getComputedStyle(title.parentNode).paddingLeft), way: scenes.length * long - width, ink: getComputedStyle(document.body).color };
  }
  // Изгиб в начале ленты, дальше она прямая: там стоит сумма
  const bend = (r, t) => lerp(r.y0, r.y1, smooth(Math.min(1, t / 0.45))), half = (r, t) => lerp(r.size, r.end, t) / 2;
  function ribbon(r) {
    const steps = 40;
    pen.beginPath();
    for (let i = 0; i <= steps; i++) pen.lineTo(lerp(r.x0 - 0.5, r.x1 + 0.5, i / steps), bend(r, i / steps) - half(r, i / steps));
    for (let i = steps; i >= 0; i--) pen.lineTo(lerp(r.x0 - 0.5, r.x1 + 0.5, i / steps), bend(r, i / steps) + half(r, i / steps));
    pen.fill();
  }
  function write(text, x, y, px, color, align, big) {
    pen.font = big ? `900 ${px}px "Sofia Condensed"` : `600 ${px}px Onest`;
    pen.fillStyle = color; pen.textAlign = align;
    pen.fillText(text, x, y + px * 0.34);
  }
  function draw(p, time) {
    const { width, height, long, scale, way, ink } = size;
    born ??= time;
    const lift = smooth(part(p, 0.05, LIFT)), pan = smooth(part(p, LIFT + 0.05, 0.96)) * way;
    title.parentNode.style.transform = `translateY(${-lift * height}px)`;
    title.parentNode.style.visibility = lift >= 1 ? "hidden" : "visible";
    captions.forEach(caption => { caption.style.transform = `translateX(${-pan}px)`; caption.style.opacity = part(p, LIFT - 0.12, LIFT - 0.02); caption.style.visibility = p > LIFT - 0.12 ? "visible" : "hidden"; });
    placeScene(scenes[0], 0, long, height, size.thick, lerp(0.75, 1, lift));   // под заголовком ветки сжаты, при прокрутке расходятся
    pen.setTransform(scale, 0, 0, scale, 0, 0);
    pen.clearRect(0, 0, width, height);
    pen.save();
    pen.beginPath(); pen.rect(0, 0, (time - born) * width * 0.75, height); pen.clip();   // при открытии поток вливается слева
    pen.translate(-pan, height * lerp(width < 700 ? 0.88 : 0.79, 0.66, lift));
    scenes.forEach((scene, n) => {
      if (scene.left > pan + width || scene.left + long < pan) return;
      const wide = scene.sources.every(s => s.size > 30), start = n ? scene.left + long * 0.06 : -40, end = scene.left + long * 0.955;
      pen.fillStyle = RED;
      scene.ribbons.forEach(ribbon);
      if (wide) scene.sources.forEach(s => pen.fillRect(start, s.y - s.size / 2, s.x - start + 1, s.size));
      scene.sinks.forEach(s => {
        const tip = Math.min(s.size * 0.42, 60);
        pen.beginPath(); pen.moveTo(s.x - 1, s.y - s.size / 2); pen.lineTo(end - tip, s.y - s.size / 2); pen.lineTo(end, s.y); pen.lineTo(end - tip, s.y + s.size / 2); pen.lineTo(s.x - 1, s.y + s.size / 2); pen.fill();
      });
      // Светлые штрихи бегут по ленте в сторону денег
      pen.fillStyle = "rgb(255 255 255 / .5)";
      scene.ribbons.forEach((r, i) => {
        for (let j = 0; j < Math.max(1, Math.round(r.size / 16)); j++) {
          const t = ((j * 0.379 + i * 0.217 + time * 0.16) % 1), side = ((j * 0.618) % 1 - 0.5) * 0.8;
          pen.fillRect(lerp(r.x0, r.x1, t), bend(r, t) + side * r.size, 18, 2);
        }
      });
      const px = Math.min(clamp(height * 0.055, 24, 46), scene.gap * 0.17);
      const last = new Set(scene.sinks.map(s => s.account + s.sum));   // единственный перевод на последний счёт подписан в самой стрелке
      scene.ribbons.forEach(r => { if (r.size > px * 0.95 && !last.has(r.row.receiver_account + r.row.amount)) write(money(r.row.amount), r.x1 - 14, r.y1, px, "#fff", "right", true); });
      if (wide) scene.sources.forEach(s => write(s.account, Math.max(start + 14, scene.left + size.inset), s.y, 17, "#0b0d10", "left"));
      else scene.sources.forEach(s => write(`${s.account}, ${money(scene.sums.get(s.account).sent)}`, s.x - 12, s.y, 15, ink, "right"));
      scene.middle.forEach(s => write(s.account, s.x - scene.gap * 0.28, s.y + s.size / 2 + 18, 15, ink, "center"));
      scene.sinks.forEach(s => {
        const inside = s.size > px * 0.95, room = end - s.x - 22 - Math.min(s.size * 0.42, 60) / 2;
        if (inside) write(money(s.sum), s.x + 22, s.y, Math.min(px, room / 3.8), "#fff", "left", true);
        write(inside ? s.account : `${s.account}, ${money(s.sum)}`, s.x + 22, s.y + s.size / 2 + 18, 15, ink, "left");
      });
    });
    pen.restore();
  }
  return { box, stage, measure, draw };
}

/* Счётчик дней и один и тот же граф в пять разных дней */
const FRAMES = 5;
function accountPlaces() {
  const places = new Map(), groups = state.cases.filter(c => c.accounts.length > 2).slice(0, 16);
  groups.forEach((item, g) => {
    const centre = { x: 130 + (g % 4) * 245 + (Math.floor(g / 4) % 2) * 26, y: 105 + Math.floor(g / 4) * 163 };
    item.accounts.forEach((account, i) => {
      const turn = i / item.accounts.length * Math.PI * 2 - Math.PI / 2;
      if (!places.has(account)) places.set(account, { x: centre.x + Math.cos(turn) * 62, y: centre.y + Math.sin(turn) * 52 });
    });
  });
  state.accounts.forEach(({ account }, i) => {
    if (places.has(account)) return;
    const turn = i * 2.39996, reach = Math.sqrt((i + 0.5) / state.accounts.length);
    places.set(account, { x: 500 + Math.cos(turn) * reach * 480, y: 350 + Math.sin(turn) * reach * 335 });
  });
  return places;
}
function drawFrame(canvas, places, rows) {
  const scale = 1.6, pen = canvas.getContext("2d");
  canvas.width = 1000 * scale; canvas.height = 700 * scale;
  pen.scale(scale, scale);
  const risky = rows.filter(row => row.risk_score >= 70), hot = new Set(risky.flatMap(row => [row.sender_account, row.receiver_account]));
  const lines = (list, color, width) => {
    pen.strokeStyle = color; pen.lineWidth = width; pen.beginPath();
    for (const row of list) { const a = places.get(row.sender_account), b = places.get(row.receiver_account); pen.moveTo(a.x, a.y); pen.lineTo(b.x, b.y); }
    pen.stroke();
  };
  lines(rows.slice(-4000), "rgb(230 236 240 / .13)", 1);
  lines(risky, RED, 2.6);
  for (const [account, spot] of places) {
    pen.fillStyle = hot.has(account) ? RED : "#8b979d";
    pen.beginPath(); pen.arc(spot.x, spot.y, hot.has(account) ? 6.5 : 3, 0, Math.PI * 2); pen.fill();
  }
}
function daysStory() {
  const tx = state.transactions, first = new Date(tx[0].timestamp.slice(0, 10)), dayOf = time => Math.round((new Date(time.slice(0, 10)) - first) / DAY_MS) + 1;
  const total = dayOf(tx[tx.length - 1].timestamp);
  if (total < FRAMES) return null;
  const places = accountPlaces(), numbers = tx.map(row => dayOf(row.timestamp));
  const frames = Array.from({ length: FRAMES }, (_, i) => {
    const until = Math.round(1 + i / (FRAMES - 1) * (total - 1)), canvas = h("canvas", {});
    drawFrame(canvas, places, tx.filter((row, n) => numbers[n] <= until));
    return canvas;
  });
  // Четыре отметки: первые дни, когда появились разные схемы
  const kinds = new Map();
  [...state.cases].sort((a, b) => a.start.localeCompare(b.start)).forEach(c => { if (c.tx_ids.length > 1 && !kinds.has(c.kind)) kinds.set(c.kind, c); });
  const wanted = ["Сбор и вывод", "Кольцо", "Цепочка посредников", "Разделили и собрали"];
  const picked = [...kinds.values()].sort((a, b) => wanted.includes(b.kind) - wanted.includes(a.kind)).slice(0, 4).sort((a, b) => a.start.localeCompare(b.start));
  const marks = picked.map(c => ({ day: dayOf(c.start), node: h("li", {}, h("b", {}, c.kind), h("span", {}, `день ${dayOf(c.start)}`)) }));
  const digits = String(total).length < 3 ? 2 : String(total).length;
  const count = h("b", {}), date = h("p", { class: "date" }), seen = h("dd", {}), found = h("dd", {}), bar = h("i", {});
  const stage = h("div", { class: "stage" }, h("div", { class: "wrap days-grid" },
    h("div", {}, h("h2", {}, "День за днём"), h("div", { class: "counter" }, h("span", {}, "День"), count, h("span", {}, `из ${total}`)), date,
      h("dl", {}, h("div", {}, h("dt", {}, "Операций"), seen), h("div", {}, h("dt", {}, "С высоким риском"), found)),
      h("div", { class: "days-bar" }, bar), h("ol", { class: "marks" }, marks.map(m => m.node))),
    h("div", { class: "frames", role: "img", "aria-label": "Граф всех счетов: с каждым днём красных связей больше" }, frames)));
  const box = h("section", { class: "days", "aria-label": "Счётчик дней" }, stage);
  let shown = 0;
  function draw(p) {
    const place = clamp(part(p, 0.04, 0.9)), today = Math.round(1 + place * (total - 1));
    const at = place * (FRAMES - 1);   // новый кадр проявляется поверх старого, поэтому картинка не темнеет
    frames.forEach((frame, i) => { frame.style.opacity = i > at ? clamp(at - i + 1) : at - i < 1 ? 1 : 0; });
    bar.style.width = place * 100 + "%";
    if (today === shown) return;
    shown = today;
    count.textContent = String(today).padStart(digits, "0");
    date.textContent = day(new Date(first.getTime() + (today - 1) * DAY_MS).toISOString());
    const rows = tx.filter((row, n) => numbers[n] <= today);
    seen.textContent = number(rows.length);
    found.textContent = number(rows.filter(row => row.risk_score >= 70).length);
    marks.forEach(m => m.node.classList.toggle("on", today >= m.day));
  }
  return { box, stage, measure() {}, draw };
}

/* Выбор дела: длина полосы равна сумме, наведите и нажмите */
function casePicker() {
  const items = state.cases.slice(0, 15), most = Math.max(...items.map(c => c.amount)), info = h("div", { class: "pick-info" });
  const code = i => "Дело " + String(i + 1).padStart(2, "0");
  const links = items.map((item, i) => h("a", { class: "lane", href: "#cases/" + encodeURIComponent(item.key), "aria-label": `${code(i)}: ${item.kind}, ${money(item.amount)}, риск ${item.risk}`,
    onmouseenter: () => pick(i), onfocus: () => pick(i) }, h("i", { style: `width:${Math.max(14, item.amount / most * 100)}%` }, h("span", {}, code(i)))));
  function pick(i) {
    const item = items[i];
    links.forEach((link, n) => link.classList.toggle("lit", n === i));
    info.replaceChildren(h("p", { class: "huge" }, money(item.amount)), h("div", { class: "row" }, badge(item.risk), h("h3", {}, `${code(i)}. ${item.kind}`)), h("p", {}, item.story),
      h("a", { class: "btn", href: "#cases/" + encodeURIComponent(item.key) }, "Открыть дело"));
  }
  pick(0);
  return h("section", { class: "lanes", "aria-label": "Выбор дела" }, h("div", { class: "lanes-text" }, h("h2", {}, "С чего начать"),
    h("p", { class: "lead" }, `Чем длиннее полоса, тем больше денег в деле. Сверху самый высокий риск.${state.cases.length > items.length ? ` Здесь ${items.length} из ${state.cases.length}, остальные в разделе «Дела».` : ""}`), info), h("div", { class: "lanes-list" }, links));
}

/* Собираем историю и двигаем её прокруткой */
function homeStory() {
  let items = ["Разделили и собрали", "Цепочка посредников", "Сбор и вывод"].map(kind => state.cases.find(c => c.kind === kind)).filter(Boolean);
  if (!items.length) items = state.cases.slice(0, 1);   // в файле нет этих схем: показываем самое рискованное дело
  const first = items.length ? flowStory(items) : null, days = daysStory(), scenes = [first, days].filter(Boolean);
  const root = h("div", { class: "tale" + (calmMotion.matches ? " still" : "") }, first && first.box, numbersBand(), days && days.box, state.cases.length ? casePicker() : null);
  if (calmMotion.matches) {   // без движения: первый кадр потока и последний день
    root.start = () => { const show = () => { if (first) { first.measure(); first.draw(0, 0); first.draw(0, 99); } }; show(); document.fonts.ready.then(show); };
    if (days) days.draw(1);
    return root;
  }
  let last = 0;
  const now = scenes.map(() => null);
  const measure = () => scenes.forEach(s => s.measure());
  function frame(time) {
    if (!root.isConnected) { removeEventListener("resize", measure); return; }
    const passed = Math.min(100, time - last);
    last = time;
    scenes.forEach((scene, i) => {
      const place = scene.box.getBoundingClientRect();
      if (place.bottom < 0 || place.top > innerHeight) { now[i] = null; return; }
      const goal = clamp(-place.top / (place.height - scene.stage.clientHeight));
      now[i] = now[i] === null ? goal : lerp(now[i], goal, 1 - Math.exp(-passed / 90));   // плавно догоняем прокрутку
      if (Math.abs(goal - now[i]) < 0.0002) now[i] = goal;
      scene.draw(now[i], time / 1000);
    });
    requestAnimationFrame(frame);
  }
  root.start = () => { measure(); addEventListener("resize", measure); document.fonts.ready.then(measure); requestAnimationFrame(frame); };
  return root;
}
