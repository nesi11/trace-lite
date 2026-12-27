// Главная страница: история одного дела, которая движется вместе с прокруткой.
// Все суммы, счета и даты берём из открытого файла.
"use strict";

const clamp = (value, low = 0, high = 1) => Math.min(high, Math.max(low, value));
const lerp = (from, to, part) => from + (to - from) * part;
const part = (p, from, to) => clamp((p - from) / (to - from));   // какая доля отрезка from–to пройдена
const smooth = x => x * x * (3 - 2 * x);
const calmMotion = matchMedia("(prefers-reduced-motion: reduce)");

const WHEEL = 29;            // радиус колеса в размерах машины
const VIEW = 1200;           // расстояние до камеры, то же число в perspective в style.css
const DAY_MS = 86400000;
// Доли прокрутки: погрузка монеты, дорога, разворот, двери, пролёт внутрь
const LOAD = 0.26, ROAD = 0.68, TURN = 0.79, DOORS = 0.87;

/* Монета вместо буквы C */
function coinLetter(cls) {
  return svg("svg", { viewBox: "0 0 100 100", class: cls, "aria-hidden": "true" },
    svg("circle", { cx: 50, cy: 50, r: 46, fill: "#ffc64b", stroke: "#19294c", "stroke-width": 6 }),
    svg("path", { d: "M67 34a24 24 0 1 0 0 32", fill: "none", stroke: "#19294c", "stroke-width": 12, "stroke-linecap": "round" }));
}

/* Машина: коробка из плоских граней. Нос смотрит вправо, двери слева */
function buildVan() {
  const face = (cls, w, h, move, ...inside) => {
    const node = document.createElement("div");
    node.className = "face " + cls;
    node.style.cssText = `width:${w}px;height:${h}px;margin:${-h / 2}px 0 0 ${-w / 2}px;transform:${move}`;
    node.append(...inside);
    return node;
  };
  const wheels = [];
  const wheel = (x, z) => {
    const disc = svg("svg", { viewBox: "-30 -30 60 60" },
      svg("circle", { r: 27, fill: "#19294c" }), svg("circle", { r: 14, fill: "#dfe9f8" }),
      svg("path", { d: "M0-13V13M-13 0H13", stroke: "#19294c", "stroke-width": 4 }));
    wheels.push(disc);
    return face("wheel", WHEEL * 2, WHEEL * 2, `translate3d(${x}px,78px,${z}px)`, disc);
  };
  const name = document.createElement("b");
  name.append("TRA", coinLetter("coin-inline"), "E");
  const cab = svg("svg", { viewBox: "0 0 90 118" }, svg("path", { d: "M14 14H58L78 52H14z", fill: "#dff0ff", stroke: "#19294c", "stroke-width": 5, "stroke-linejoin": "round" }),
    svg("path", { d: "M16 66H32", stroke: "#19294c", "stroke-width": 5, "stroke-linecap": "round" }), svg("circle", { cx: 80, cy: 88, r: 6, fill: "#ffc64b" }));
  const leftDoor = face("door left", 70, 150, ""), rightDoor = face("door right", 70, 150, "");
  leftDoor.style.margin = rightDoor.style.margin = "0";
  const roof = face("body top", 280, 140, "");
  const van = document.createElement("div");
  van.className = "van";
  van.append(
    face("inside", 278, 148, "translate3d(-50px,0,-68px)"), face("inside", 278, 148, "translate3d(-50px,0,68px)"),
    face("inside bottom", 278, 138, "translate3d(-50px,73px,0) rotateX(90deg)"), face("inside end", 138, 148, "translate3d(88px,0,0) rotateY(-90deg)"),
    face("cargo", 74, 74, "translate3d(50px,32px,0) rotateY(-90deg)", coinLetter("coin-face")),
    face("body flank", 280, 150, "translate3d(-50px,0,70px)", name), face("body flank", 280, 150, "translate3d(-50px,0,-70px)"),
    face("cab", 90, 118, "translate3d(135px,16px,66px)", cab), face("cab", 90, 118, "translate3d(135px,16px,-66px)"),
    face("cab", 132, 118, "translate3d(180px,16px,0) rotateY(90deg)"), face("cab", 90, 132, "translate3d(135px,-43px,0) rotateX(90deg)"),
    face("body", 140, 150, "translate3d(90px,0,0) rotateY(90deg)"), roof,
    face("frame", 140, 150, "translate3d(-190px,0,0) rotateY(-90deg)", leftDoor, rightDoor),
    wheel(-125, 72), wheel(120, 72), wheel(-125, -72), wheel(120, -72));
  return { van, wheels, leftDoor, rightDoor, roof };
}

/* Остановки на дороге: по одной на каждый перевод дела */
function roadStops(item) {
  const rows = item.tx_ids.map(id => state.byId.get(id)).sort((a, b) => a.timestamp.localeCompare(b.timestamp));
  const wait = i => Math.round((new Date(rows[i].timestamp) - new Date(rows[i - 1].timestamp)) / 60000);
  const last = rows[rows.length - 1];
  return [
    h("article", { class: "stop first" }, h("h2", {}, `Проследим за ${money(rows[0].amount)}`),
      h("p", { class: "lead" }, `${item.kind} из открытого файла. ${calmMotion.matches ? "Листайте вправо, чтобы пройти весь путь." : "Листайте вниз, и машина поедет по следу денег."}`)),
    ...rows.map((row, i) => h("article", { class: "stop card" },
      h("p", { class: "mute" }, i ? `Перевод ${i + 1}, через ${wait(i)} мин` : "Перевод 1, начало"),
      h("h3", {}, money(row.amount)), h("p", { class: "way" }, `${row.sender_account} → ${row.receiver_account}`),
      h("div", { class: "row" }, badge(row.risk_score, true), h("span", { class: "mute" }, inTable(row.timestamp))))),
    h("article", { class: "stop last" }, h("h2", {}, `Последний получатель: ${last.receiver_account}`),
      h("p", { class: "lead" }, item.story),
      h("a", { class: "btn", href: "#cases/" + encodeURIComponent(item.key) }, "Открыть это дело"))];
}

function vanStory(item) {
  const { van, wheels, leftDoor, rightDoor, roof } = buildVan();
  const coin = h("div", { class: "hang-coin" }), cable = h("div", { class: "cable" }), hook = h("div", { class: "hang" }, cable, coin);
  coin.append(coinLetter("coin-face"));
  const gap = h("span", { class: "gap" }), word = h("div", { class: "word", "aria-hidden": "true" }, h("span", {}, "TRA"), gap, h("span", {}, "E"));
  const track = h("div", { class: "track" }, roadStops(item)), city = h("div", { class: "city", "aria-hidden": "true" });
  for (let i = 0; i < 26; i++) city.append(h("i", { style: `height:${34 + (i * 37) % 61}%;width:${70 + (i * 53) % 60}px` }));
  const clip = h("div", { class: "hang-clip", "aria-hidden": "true" }, hook), space = h("div", { class: "space", "aria-hidden": "true" });
  space.append(van);
  const lower = h("div", { class: "lower" }, h("div", { class: "asphalt" }), track), dark = h("div", { class: "dark" }), dusk = h("div", { class: "dark" });
  const stage = h("div", { class: "stage" }, city, word, lower, dusk, space, clip, dark);
  const box = h("section", { class: "story", "aria-label": "Путь денег по одному делу" }, stage);
  let size = null;

  function measure() {
    const width = stage.clientWidth, height = stage.clientHeight, road = height * 0.56;
    const letter = gap.getBoundingClientRect(), frame = stage.getBoundingClientRect();
    size = { width, height, road, k: Math.min(width / 520, height / 560, 1.45), way: Math.max(0, track.scrollWidth - width),
      letter: letter.width, x: letter.left - frame.left + letter.width / 2, y: letter.top - frame.top + letter.height / 2 };
    coin.style.width = coin.style.height = letter.width + "px";
  }
  function draw(p, time) {
    const { width, height, road, k, way } = size;
    const up = smooth(part(p, 0.02, 0.1)), across = smooth(part(p, 0.09, 0.16)), down = smooth(part(p, 0.16, 0.225)), away = smooth(part(p, 0.235, LOAD));
    const drive = part(p, LOAD, ROAD), turn = smooth(part(p, ROAD, TURN)), open = smooth(part(p, TURN, DOORS)), fly = part(p, DOORS, 0.985);

    // Крюк: длина троса между короткой и длинной, лёгкое качание
    const stand = road - 107 * k, short = height * 0.2, inside = stand - 10 * k;
    const cargoX = width / 2 - 47 * k;
    const long = lerp(lerp(size.y, short, up), inside, down);
    const length = away ? lerp(long, -size.letter, away) : long;
    hook.style.transform = `translateX(${lerp(size.x, cargoX, across)}px) rotate(${Math.sin(time * 2) * 0.03 * up * (1 - down * 0.8)}rad)`;
    cable.style.height = Math.max(0, length) + "px";
    coin.style.transform = `translate(-50%,-50%) scale(${lerp(1, Math.min(1, 92 * k / size.letter), across)})`;
    coin.style.opacity = away > 0 ? 0 : 1;
    // Нижний край окна совпадает с крышей машины: монета уходит внутрь кузова
    clip.style.height = (down > 0 ? stand - 72 * k : height) + "px";
    clip.style.visibility = away >= 1 ? "hidden" : "visible";
    word.style.opacity = 1 - part(p, 0.08, 0.14);

    // Дорога едет вбок, колёса крутятся на пройденное расстояние
    const enter = smooth(part(p, 0.07, 0.15)), distance = drive * way, start = (width / 2 + 260 * k) * (1 - enter);
    track.style.transform = `translateX(${-distance}px)`;
    lower.style.setProperty("--road", -distance + "px");
    city.style.transform = `translateX(${-distance * 0.25}px)`;
    const angle = (distance - start) / (WHEEL * k);
    wheels.forEach(wheel => { wheel.style.transform = `rotate(${angle}rad)`; });
    lower.style.transform = `translateY(${turn * 60}%)`;
    lower.style.opacity = city.style.opacity = 1 - turn;
    lower.style.visibility = turn >= 1 ? "hidden" : "visible";

    // Машина: сначала боком, потом дверями к нам, потом летим сквозь кузов
    const big = lerp(k, Math.min(width / 300, height / 330, 2.3), turn);
    van.style.transform = `translate3d(${-start}px,${lerp(stand - height / 2, 0, turn)}px,${fly * fly * (VIEW + 60)}px) scale3d(${big},${big},${big}) rotateX(${lerp(-9, 0, turn)}deg) rotateY(${lerp(20, 90, turn)}deg)`;
    roof.style.transform = `translate3d(${lerp(-330, -50, away)}px,-74px,0) rotateX(90deg)`;
    roof.style.opacity = part(away, 0, 0.5);
    roof.classList.toggle("ceiling", turn > 0.6);
    leftDoor.style.transform = `rotateY(${-110 * open}deg)`;
    rightDoor.style.transform = `rotateY(${110 * open}deg)`;
    dusk.style.opacity = smooth(open);   // вокруг темнеет, пока открываются двери
    dark.style.opacity = part(fly, 0.72, 0.97);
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
  lines(rows.slice(-4000), "rgb(140 170 220 / .16)", 1);
  lines(risky, "#ff6f85", 2.6);
  for (const [account, spot] of places) {
    pen.fillStyle = hot.has(account) ? "#ff6f85" : "#8fa6cf";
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
    h("div", {}, h("h2", {}, "Как росла картина"), h("div", { class: "counter" }, h("span", {}, "День"), count, h("span", {}, `из ${total}`)), date,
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

/* Башня: каждый этаж открывает своё дело */
function caseTower() {
  const floors = state.cases.slice(0, 15), info = h("div", { class: "card floor-info" });
  const code = i => "Дело " + String(i + 1).padStart(2, "0");
  const building = h("div", { class: "building" }), links = floors.map((item, i) => {
    const link = h("a", { class: "floor " + LEVELS[levelOf(item.risk)], href: "#cases/" + encodeURIComponent(item.key), "aria-label": `${code(i)}: ${item.kind}, риск ${item.risk}`,
      onmouseenter: () => pick(i), onfocus: () => pick(i), onclick: event => {
        if (calmMotion.matches || event.ctrlKey || event.metaKey || event.shiftKey) return;
        event.preventDefault();
        building.style.transformOrigin = `50% ${(i + 0.5) / floors.length * 100}%`;
        building.classList.add("enter");
        setTimeout(() => { if (building.isConnected) go("cases", item.key); }, 420);
      } }, h("span", {}, code(i)));
    return link;
  });
  building.append(...links);
  function pick(i) {
    const item = floors[i];
    links.forEach((link, n) => link.classList.toggle("lit", n === i));
    info.replaceChildren(h("p", { class: "mute" }, code(i)), h("div", { class: "row" }, badge(item.risk), h("h3", {}, `${item.kind}: ${money(item.amount)}`)), h("p", {}, item.story),
      h("a", { class: "btn", href: "#cases/" + encodeURIComponent(item.key) }, "Войти в дело"));
  }
  pick(0);
  return h("section", { class: "wrap page tower", "aria-label": "Башня дел" }, h("div", { class: "tower-text" }, h("h2", {}, "Выберите этаж, внутри дело"),
    h("p", { class: "lead" }, `Сверху самый высокий риск. ${state.cases.length > floors.length ? `Здесь первые ${floors.length} из ${state.cases.length}, остальные в разделе «Дела».` : ""}`), info),
  h("div", { class: "tower-side" }, h("img", { class: "owl", src: "owl.svg", alt: "" }), building, h("div", { class: "ground" })));
}

/* Собираем историю и двигаем её прокруткой */
function homeStory() {
  const chain = state.cases.find(c => c.kind === "Цепочка посредников") || state.cases.find(c => c.tx_ids.length > 1);
  const scenes = [chain && vanStory(chain), daysStory()].filter(Boolean);
  const root = h("div", { class: "tale" + (calmMotion.matches ? " still" : "") }, scenes.map(s => s.box), state.cases.length ? caseTower() : null);
  if (calmMotion.matches) { scenes.forEach(s => { if (s.box.classList.contains("days")) s.draw(1); }); return root; }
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
