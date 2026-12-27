// Рисует граф и проигрывает путь денег: монета едет по стрелкам в порядке времени.
"use strict";

const SVG = "http://www.w3.org/2000/svg";
const NODE_W = 116, NODE_H = 48;
const SPEED = 900;  // сколько миллисекунд монета едет по одной стрелке

function svg(tag, attrs = {}, ...children) {
  const node = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attrs)) node.setAttribute(name, value);
  node.append(...children);
  return node;
}

// Точка на границе прямоугольника счёта, откуда выходит стрелка
function border(node, toward, gap) {
  const dx = toward.x - node.x, dy = toward.y - node.y;
  const scale = Math.min((NODE_W / 2 + gap) / Math.abs(dx || 1e-6), (NODE_H / 2 + gap) / Math.abs(dy || 1e-6));
  return { x: node.x + dx * scale, y: node.y + dy * scale };
}

const cut = text => (text.length > 12 ? text.slice(0, 11) + "…" : text);

/* data: { nodes, edges, steps? } с сервера. options: { focus, onNode, autoplay, zoom, minScale } */
function moneyGraph(data, options = {}) {
  const box = document.createElement("div");
  box.className = "graph";
  const area = document.createElement("div");
  area.className = "graph-area";
  box.append(area);

  const places = new Map(data.nodes.map(n => [n.id, n]));
  const xs = data.nodes.map(n => n.x), ys = data.nodes.map(n => n.y);
  const pad = { x: NODE_W / 2 + 14, y: NODE_H / 2 + 22 };
  const left = Math.min(...xs) - pad.x, top = Math.min(...ys) - pad.y;
  const width = Math.max(...xs) - left + pad.x, height = Math.max(...ys) - top + pad.y;
  const uid = "g" + Math.random().toString(36).slice(2, 8);
  const picture = svg("svg", { viewBox: `${left} ${top} ${width} ${height}`, role: "group",
    "aria-label": `Граф: счетов ${data.nodes.length}, стрелок ${data.edges.length}` });
  const marker = (name, cls) => svg("marker", { id: `${uid}-${name}`, viewBox: "0 0 10 10", refX: 8, refY: 5,
    markerWidth: 13, markerHeight: 13, markerUnits: "userSpaceOnUse", orient: "auto" },
    svg("path", { d: "M0 0 10 5 0 10z", class: cls }));
  picture.append(svg("defs", {}, marker("risk", "tip risk"), marker("calm", "tip")));

  const pairs = new Set(data.edges.map(e => JSON.stringify([e.from, e.to])));
  const edges = new Map(), nodes = new Map();
  const lines = svg("g"), labels = svg("g"), cards = svg("g");
  const showLabels = data.edges.length <= 24;
  for (const edge of data.edges) {
    const a = places.get(edge.from), b = places.get(edge.to), risky = edge.risk >= 70;
    const both = edge.from !== edge.to && pairs.has(JSON.stringify([edge.to, edge.from]));
    let d, middle;
    if (a === b) {  // перевод самому себе рисуем петлёй
      d = `M${a.x - 22} ${a.y - NODE_H / 2} c-14 -40 58 -40 44 -4`;
      middle = { x: a.x, y: a.y - NODE_H / 2 - 28 };
    } else {
      const length = Math.hypot(b.x - a.x, b.y - a.y), bend = both ? 34 : 0;
      const turn = { x: (a.x + b.x) / 2 - (b.y - a.y) / length * bend, y: (a.y + b.y) / 2 + (b.x - a.x) / length * bend };
      const start = border(a, turn, 2), end = border(b, turn, 5);
      d = `M${start.x} ${start.y} Q${turn.x} ${turn.y} ${end.x} ${end.y}`;
      middle = { x: (start.x + 2 * turn.x + end.x) / 4, y: (start.y + 2 * turn.y + end.y) / 4 };
    }
    const line = svg("path", { d, class: "edge" + (risky ? " risk" : ""),
      "marker-end": `url(#${uid}-${risky ? "risk" : "calm"})` });
    line.append(svg("title", {}, `${edge.from} → ${edge.to}, ${edge.amount}, переводов: ${edge.count}`));
    lines.append(line);
    let label = null;
    if (showLabels && (risky || data.steps)) {
      const under = edge.count > 1 ? `переводов: ${edge.count}` : edge.time;
      label = svg("g", { class: "sum", transform: `translate(${middle.x} ${middle.y})` },
        svg("rect", { x: -48, y: -19, width: 96, height: 38, rx: 10 }),
        svg("text", { y: -3 }, edge.amount), svg("text", { y: 13, class: "when" }, under));
      labels.append(label);
    }
    edges.set(JSON.stringify([edge.from, edge.to]), { line, label });
  }
  const levels = { "высокий": "high", "средний": "mid", "низкий": "low" };
  for (const node of data.nodes) {
    const card = svg("g", { class: `node ${levels[node.level]}` + (node.id === options.focus ? " focus" : ""),
      transform: `translate(${node.x - NODE_W / 2} ${node.y - NODE_H / 2})` });
    card.append(svg("title", {}, `${node.id}: риск ${node.risk}, ${node.level}`),
      svg("rect", { class: "edge3d", y: 5, width: NODE_W, height: NODE_H, rx: 14 }),
      svg("rect", { class: "face", width: NODE_W, height: NODE_H, rx: 14 }),
      svg("text", { x: NODE_W / 2, y: 21 }, cut(node.id)),
      svg("text", { x: NODE_W / 2, y: 38, class: "score" }, `риск ${node.risk}`));
    if (options.onNode) {
      card.setAttribute("role", "button");
      card.setAttribute("tabindex", "0");
      card.setAttribute("aria-label", `Счёт ${node.id}, риск ${node.risk}. Показать связи`);
      card.addEventListener("click", () => options.onNode(node.id));
      card.addEventListener("keydown", event => {
        if (event.key === "Enter" || event.key === " ") { event.preventDefault(); options.onNode(node.id); }
      });
    }
    cards.append(card);
    nodes.set(node.id, card);
  }
  const coin = svg("g", { class: "coin", visibility: "hidden" }, svg("circle", { r: 13 }),
    svg("path", { d: "M-5 -6h10M-5 -2h10M0 -2v9" }));
  picture.append(lines, labels, cards, coin);
  area.append(picture);

  // Размер: вписываем в рамку, но не мельче, чем можно прочитать
  let zoom = 1;
  function fit() {
    const room = area.clientWidth;
    if (!room) return;
    const scale = Math.min(options.maxScale || 1.1, Math.max(options.minScale || 0.62, room / width)) * zoom;
    picture.setAttribute("width", width * scale);
    picture.setAttribute("height", height * scale);
  }
  function center() {
    const home = places.get(options.focus);
    if (!home) return;
    const scale = picture.clientWidth / width;
    area.scrollLeft = (home.x - left) * scale - area.clientWidth / 2;
    area.scrollTop = (home.y - top) * scale - area.clientHeight / 2;
  }
  let placed = false;
  new ResizeObserver(() => { fit(); if (!placed && area.clientWidth) { placed = true; center(); } }).observe(area);

  const tools = document.createElement("div");
  if (options.zoom !== false) {
    tools.className = "zoom";
    for (const [sign, name, step] of [["+", "Крупнее", 1.25], ["−", "Мельче", 0.8]]) {
      const button = document.createElement("button");
      button.type = "button"; button.textContent = sign; button.setAttribute("aria-label", name);
      button.onclick = () => { zoom = Math.min(3, Math.max(0.4, zoom * step)); fit(); center(); };
      tools.append(button);
    }
  }

  const steps = data.steps || [];
  if (steps.length > 1) box.append(player());
  (box.querySelector(".player") || box).append(tools);
  return box;

  function player() {
    const panel = document.createElement("div");
    panel.className = "player";
    const play = document.createElement("button");
    play.type = "button"; play.className = "btn"; play.textContent = "Показать по шагам";
    const seek = document.createElement("input");
    seek.type = "range"; seek.min = 1; seek.max = steps.length; seek.value = steps.length;
    seek.setAttribute("aria-label", "Шаг пути денег");
    const text = document.createElement("p");
    text.setAttribute("aria-live", "polite");
    text.textContent = `Всего переводов: ${steps.length}. Нажмите кнопку, и монета пройдёт весь путь.`;
    panel.append(play, seek, text);

    const calm = matchMedia("(prefers-reduced-motion: reduce)");
    let run = 0, playing = false;  // run меняется при каждом запуске и паузе, старый показ сам остановится

    function show(count) {
      const seenEdges = new Set(), seenNodes = new Set([steps[0].from]);
      steps.slice(0, count).forEach(s => {
        seenEdges.add(JSON.stringify([s.from, s.to])); seenNodes.add(s.from); seenNodes.add(s.to);
      });
      edges.forEach(({ line, label }, key) => {
        line.classList.toggle("off", !seenEdges.has(key));
        if (label) label.classList.toggle("off", !seenEdges.has(key));
      });
      nodes.forEach((card, id) => card.classList.toggle("off", !seenNodes.has(id)));
      seek.value = Math.max(1, count);
    }
    function tell(index) {
      const s = steps[index];
      text.replaceChildren();
      const main = document.createElement("b");
      main.textContent = `${s.from} → ${s.to}, ${s.amount}`;
      text.append(`Шаг ${index + 1} из ${steps.length}. `, main, ` ${s.time}${s.passed ? ", " + s.passed : ""}`);
    }
    function follow(point) {  // на узком экране прокручиваем граф за монетой
      const scale = picture.clientWidth / width, x = (point.x - left) * scale;
      if (x < area.scrollLeft + 60 || x > area.scrollLeft + area.clientWidth - 60) area.scrollLeft = x - area.clientWidth / 2;
    }
    function ride(line, mine) {
      return new Promise(done => {
        const length = line.getTotalLength(), started = performance.now();
        coin.setAttribute("visibility", "visible");
        (function frame(now) {
          if (mine !== run || !box.isConnected) return done();
          const part = Math.min(1, Math.max(0, (now - started) / SPEED));
          const point = line.getPointAtLength(length * part * part * (3 - 2 * part));
          coin.setAttribute("transform", `translate(${point.x} ${point.y})`);
          follow(point);
          if (part < 1) requestAnimationFrame(frame); else done();
        })(started);
      });
    }
    const wait = time => new Promise(done => setTimeout(done, time));
    function stop() {
      run += 1; playing = false;
      play.textContent = "Показать по шагам";
      coin.setAttribute("visibility", "hidden");
    }
    async function start() {
      const mine = ++run;
      playing = true; play.textContent = "Пауза";
      const from = Number(seek.value) >= steps.length ? 0 : Number(seek.value);
      show(from);
      for (let i = from; i < steps.length; i += 1) {
        tell(i);
        const { line } = edges.get(JSON.stringify([steps[i].from, steps[i].to]));
        line.classList.remove("off");
        if (!calm.matches) await ride(line, mine);
        if (mine !== run || !box.isConnected) return;
        show(i + 1);
        nodes.get(steps[i].to).classList.add("hit");
        await wait(calm.matches ? 1500 : 450);
        nodes.get(steps[i].to).classList.remove("hit");
        if (mine !== run || !box.isConnected) return;
      }
      stop();
    }
    play.onclick = () => (playing ? stop() : start());
    seek.oninput = () => { stop(); show(Number(seek.value)); tell(Number(seek.value) - 1); };
    if (options.autoplay && !calm.matches) setTimeout(() => { if (box.isConnected && !run) start(); }, 700);
    return panel;
  }
}
