// Страница TRACE Lite. Данные и оценки считает сервер, здесь только показ.
"use strict";

const main = document.getElementById("main"), messages = document.getElementById("messages");
const LEVELS = { "высокий": "high", "средний": "mid", "низкий": "low" };
const LIMITS = { "высокий": "70–100", "средний": "40–69", "низкий": "0–39" };
const PAGE_SIZE = 100;
let state = null;       // открытый файл
let work = {};          // статусы, заметки и отметки аналитика по этому файлу
let query = { view: "tx", levels: ["высокий", "средний"], text: "", sort: "risk_score", down: true, picked: null, shown: PAGE_SIZE };
let accountSteps = 1;
let drawing = 0;        // номер показа: ответ сервера для уже закрытой страницы не рисуем

/* Помощники */
// Текст всегда вставляем как текст, поэтому имя счёта из чужого файла не станет кодом
function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (name === "class") node.className = value;
    else node.setAttribute(name, value === true ? "" : value);
  }
  node.append(...children.flat().filter(child => child !== null && child !== undefined && child !== false));
  return node;
}
const number = value => Math.round(value).toLocaleString("ru-RU");
const money = value => number(value) + "\u00a0₸";
const levelOf = score => (score >= 70 ? "высокий" : score >= 40 ? "средний" : "низкий");
const day = time => `${time.slice(8, 10)}.${time.slice(5, 7)}.${time.slice(0, 4)}`;
const inTable = time => (state.oneYear ? `${day(time).slice(0, 5)}, ${time.slice(11, 16)}` : moment(time));
const moment = time => `${day(time)}, ${time.slice(11, 16)}`;
function plural(count, one, few, many) {
  const tail = count % 100 > 10 && count % 100 < 20 ? 0 : count % 10;
  return `${number(count)} ${tail === 1 ? one : tail > 1 && tail < 5 ? few : many}`;
}
function lasted(item) {
  const minutes = Math.round((new Date(item.end) - new Date(item.start)) / 60000);
  return minutes < 1 ? "" : minutes < 120 ? `${minutes} мин` : minutes < 2880 ? `${Math.round(minutes / 60)} ч` : `${Math.round(minutes / 1440)} дн.`;
}
const badge = (score, small) => h("span", { class: `badge ${LEVELS[levelOf(score)]}${small ? " s" : ""}`, title: `Риск ${score} из 100` }, String(score));
const go = (...parts) => { location.hash = parts.map(encodeURIComponent).join("/"); };

async function ask(url, options) {
  let answer;
  try { answer = await fetch(url, options); } catch (error) { throw new Error("Сервер не отвечает. Проверьте, что программа запущена."); }
  if (!answer.ok) {
    const body = await answer.json().catch(() => ({}));
    throw new Error(body.error || "Ошибка на сервере. Попробуйте ещё раз.");
  }
  return answer;
}
const api = (name, params = {}) => ask(`/api/${name}?` + new URLSearchParams({ file: state.file, ...params })).then(a => a.json());

function say(text, kind = "") {
  const line = h("div", { class: `note-line ${kind}` }, h("span", {}, text), h("button", { type: "button", onclick: () => line.remove() }, "Скрыть"));
  messages.append(line);
}

// Память браузера: статусы и заметки переживут обновление страницы
function remember() {
  try { localStorage.setItem("trace-work-" + state.file, JSON.stringify(work)); } catch (error) { /* память закрыта, работаем без неё */ }
}
function recall() {
  let saved = null;
  try { saved = JSON.parse(localStorage.getItem("trace-work-" + state.file)); } catch (error) { /* начинаем заново */ }
  work = { statuses: {}, notes: {}, marked: [], ...saved };
}

/* Общие части */
function scoreView(score) {
  const name = levelOf(score);
  return h("div", {}, h("div", { class: `big ${LEVELS[name]}` }, h("b", {}, String(score)), h("span", {}, `из 100, ${name}`)),
    h("div", { class: `meter ${LEVELS[name]}`, "aria-hidden": "true" },
      ["низкий", "средний", "высокий"].map(l => h("i", { class: l === name ? "on" : "" })),
      h("b", { style: `left:${score}%` }), h("span", { style: "left:40%" }, "40"), h("span", { style: "left:70%" }, "70")));
}
const reasonsView = reasons => h("ul", { class: "reasons" }, reasons.map(text => h("li", {}, text)));

function segmented(name, options, chosen, onpick) {
  return h("div", { class: "seg", role: "group", "aria-label": name }, options.map(([value, text]) =>
    h("button", { type: "button", "aria-pressed": String(value === chosen), onclick: event => {
      event.currentTarget.parentNode.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", String(b === event.currentTarget)));
      onpick(value);
    } }, text)));
}
function caseCard(item, current) {
  const status = work.statuses[item.key];
  const facts = [money(item.amount), plural(item.tx_ids.length, "операция", "операции", "операций"), lasted(item)].filter(Boolean).join(", ");
  return h("a", { class: "case" + (status === "Закрыто" ? " done" : ""), href: "#cases/" + encodeURIComponent(item.key), "aria-current": current ? "true" : null },
    badge(item.risk), h("span", {}, h("strong", {}, item.kind), h("small", {}, facts),
      status && status !== state.statuses[0] ? h("span", { class: "state" }, status) : null));
}
function rowsTable(ids) {
  const rows = ids.map(id => state.byId.get(id)).sort((a, b) => a.timestamp.localeCompare(b.timestamp)).slice(0, PAGE_SIZE);
  return h("div", {}, h("div", { class: "scroll", tabindex: "0", role: "region", "aria-label": "Таблица операций" }, h("table", {}, h("thead", {}, h("tr", {},
    ["Риск", "Операция", "Когда", "От кого", "Кому"].map(t => h("th", {}, t)), h("th", { class: "num" }, "Сумма"), h("th", {}, "Главная причина"))),
    h("tbody", {}, rows.map(row => h("tr", {}, h("td", {}, badge(row.risk_score, true)), h("td", { class: "name" }, row.transaction_id),
      h("td", { class: "nowrap" }, inTable(row.timestamp)), h("td", { class: "name" }, accountLink(row.sender_account)),
      h("td", { class: "name" }, accountLink(row.receiver_account)), h("td", { class: "num" }, money(row.amount)), h("td", { class: "why" }, row.reasons[0])))))),
    ids.length > PAGE_SIZE ? h("p", { class: "mute small-text" }, `Показаны первые ${PAGE_SIZE} из ${number(ids.length)}.`) : null);
}
const accountLink = account => h("button", { type: "button", class: "linkish", title: "Показать связи счёта", onclick: () => go("graph", "account", account) }, account);
const legend = () => h("div", { class: "legend" }, [["#cf2f49", "высокий риск"], ["#a85800", "средний"], ["#586a8a", "низкий"]].map(([color, text]) =>
  h("span", {}, h("i", { style: `background:${color}` }), text)), h("span", {}, "Красная стрелка: операция с риском 70+"));

function reportButton(body) {
  return h("button", { type: "button", class: "btn violet", onclick: async event => {
    const button = event.currentTarget;
    button.disabled = true;
    try {
      const answer = await ask("/api/report", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ file: state.file, ...body() }) });
      const link = h("a", { href: URL.createObjectURL(await answer.blob()), download: "trace-lite-report.pdf" });
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 10000);
    } catch (error) { say(error.message, "bad"); }
    button.disabled = false;
  } }, "Скачать отчёт PDF");
}
function markButton(id) {
  const button = h("button", { type: "button", class: "btn", onclick: () => {
    work.marked = work.marked.includes(id) ? work.marked.filter(x => x !== id) : [...work.marked, id];
    remember(); label();
    const list = document.getElementById("marked");
    if (list) list.replaceWith(markedView());
  } });
  function label() {
    const on = work.marked.includes(id);
    button.textContent = on ? "Снять отметку" : "Отметить для проверки";
    button.classList.toggle("quiet", on);
  }
  label();
  return button;
}
const markedView = () => h("p", { id: "marked", hidden: !work.marked.length }, h("b", {}, `Отмечено для проверки (${work.marked.length}): `), work.marked.join(", "));
// Граф приходит с сервера чуть позже страницы
async function fill(place, request, draw) {
  const mine = drawing;
  place.replaceChildren(h("p", { class: "mute" }, "Рисую граф…"));
  try {
    const data = await request;
    if (mine === drawing) place.replaceChildren(...[draw(data)].flat());
  } catch (error) { if (mine === drawing) place.replaceChildren(h("p", {}, error.message)); }
}
const openAccount = account => go("graph", "account", account);

/* Список с поиском. options: [{ value, title, note, risk, group }] */
function picker(id, options, chosen, onpick) {
  const now = options.find(o => o.value === chosen) || options[0];
  const line = option => [badge(option.risk, true), h("span", { class: "pick-text" }, h("b", {}, option.title), h("small", {}, option.note))];
  const button = h("button", { type: "button", id, class: "pick-button", "aria-haspopup": "listbox", "aria-expanded": "false", onclick: () => (panel.hidden ? open() : close()) },
    line(now), h("span", { class: "chevron", "aria-hidden": "true" }));
  const search = h("input", { class: "field", type: "search", placeholder: options[0].group ? "Найти счёт или сумму" : "Найти счёт", role: "combobox", "aria-label": "Поиск в списке", "aria-expanded": "true", "aria-controls": id + "-list", autocomplete: "off", oninput: () => draw() });
  const list = h("div", { class: "pick-list", role: "listbox", id: id + "-list", "aria-label": "Варианты" });
  const panel = h("div", { class: "pick-panel", hidden: true, tabindex: "-1" }, search, list); // tabindex: без него нажатие мышью уводит фокус, и список закрывается до выбора
  const box = h("div", { class: "picker" }, button, panel);
  const squeeze = text => text.toLowerCase().replace(/\s/g, "");
  let rows = [], active = 0;

  function mark(index) {
    if (!rows.length) return;
    active = Math.max(0, Math.min(rows.length - 1, index));
    rows.forEach((row, i) => row.classList.toggle("active", i === active));
    rows[active].scrollIntoView({ block: "nearest" });
    search.setAttribute("aria-activedescendant", rows[active].id);
  }
  function draw() {
    const text = squeeze(search.value), found = options.filter(o => squeeze(o.title + o.note).includes(text)), shown = found.slice(0, PAGE_SIZE);
    rows = [];
    let group = null;
    list.replaceChildren(...shown.flatMap((option, i) => {
      const row = h("div", { class: "pick-row", role: "option", id: `${id}-${i}`, "aria-selected": String(option === now), onclick: () => { close(); onpick(option.value); } }, line(option));
      rows.push(row);
      const title = option.group && option.group !== group ? h("div", { class: "pick-group", role: "presentation" }, option.group) : null;
      group = option.group;
      return title ? [title, row] : [row];
    }));
    if (!found.length) list.append(h("p", { class: "mute pick-note" }, "Ничего не нашлось. Попробуйте другой счёт или сумму."));
    if (found.length > shown.length) list.append(h("p", { class: "mute pick-note" }, `Показаны первые ${PAGE_SIZE} из ${number(found.length)}. Остальные ищите через поиск.`));
    search.removeAttribute("aria-activedescendant");
    mark(text ? 0 : Math.max(0, shown.indexOf(now)));
  }
  function open() {
    panel.hidden = false; button.setAttribute("aria-expanded", "true");
    search.value = ""; draw(); search.focus({ preventScroll: true });
  }
  function close() { panel.hidden = true; button.setAttribute("aria-expanded", "false"); }
  search.addEventListener("keydown", event => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") { event.preventDefault(); mark(active + (event.key === "ArrowDown" ? 1 : -1)); }
    else if (event.key === "Enter" && rows.length) { event.preventDefault(); rows[active].click(); }
    else if (event.key === "Escape") { event.preventDefault(); close(); button.focus(); }
  });
  box.addEventListener("focusout", event => { if (event.relatedTarget && !box.contains(event.relatedTarget)) close(); });
  box.closeIfOutside = target => { if (!panel.hidden && !box.contains(target)) close(); };
  return box;
}

/* Главная */
function homePage() {
  const { transactions: tx, accounts, cases } = state;
  const times = tx.map(t => t.timestamp), first = times[0], last = times[times.length - 1];
  const risky = tx.filter(t => t.risk_score >= 70).length;
  const story = cases.find(c => c.kind === "Разделили и собрали") || cases.find(c => c.tx_ids.length > 1);
  const place = h("div", { style: "min-height:236px" });
  if (story) fill(place, api("case", { key: story.key }), data => moneyGraph(data, { autoplay: true, zoom: false, minScale: 0.5, onNode: openAccount }));
  const tale = homeStory();
  const page = h("div", {}, h("section", { class: "wrap hero" },
    h("div", {}, h("h1", {}, "Найди, куда ушли деньги"),
      h("p", { class: "lead" }, "TRACE Lite проверяет переводы, собирает подозрительные в дела и простыми словами объясняет каждую оценку. Решение принимает человек."),
      h("div", { class: "row" }, h("a", { class: "btn", href: "#cases" }, "Разобрать дела"), h("button", { type: "button", class: "btn violet", onclick: chooseFile }, "Загрузить свой CSV"))),
    h("div", {}, h("img", { class: "owl", src: "owl.svg", alt: "" }),
      h("div", { class: "card" }, story ? [h("h3", {}, `${story.kind}: ${money(story.amount)}`), h("p", { class: "mute small-text" }, `Дело из открытого файла, риск ${story.risk}`), place]
        : [h("h3", {}, "Схем из нескольких операций не найдено"), h("p", { class: "mute" }, "Отдельные операции со средним риском смотрите в разделе «Операции».")]))),
  h("section", { class: "band" }, h("div", { class: "wrap" },
    h("h2", {}, cases.length ? `${plural(risky, "рискованная операция", "рискованные операции", "рискованных операций")}, а разобрать нужно ${plural(cases.length, "дело", "дела", "дел")}` : "Операций с высоким риском нет"),
    h("dl", { class: "facts" }, [["Всего операций", number(tx.length)], ["Счетов", number(accounts.length)], ["Общая сумма", money(tx.reduce((sum, t) => sum + t.amount, 0))], ["Период", `${day(first).slice(0, 5)} – ${day(last)}`]]
      .map(([name, value]) => h("div", {}, h("dt", {}, name), h("dd", {}, value)))),
    h("div", { class: "three" }, cases.slice(0, 3).map(c => caseCard(c))))),
  tale,
  h("section", { class: "wrap page" }, h("h2", {}, "Как получается оценка"),
    h("div", { class: "how", style: "margin-top:24px" },
      h("div", { class: "card strong" }, h("h3", {}, "Сильный признак даёт 70 и больше"), h("p", {}, "Это целая схема: цепочка посредников, кольцо, сбор и вывод, дробление, ночная серия.")),
      h("div", { class: "card weak" }, h("h3", {}, "Слабые признаки дают не больше 65"), h("p", {}, "Ночь, новый счёт или крупная сумма бывают и у честных людей, поэтому одних их мало.")))));
  page.addEventListener("shown", () => tale.start && tale.start());
  return page;
}

/* Дела */
function casesPage(key) {
  const { cases } = state;
  if (!cases.length) return simple("Дел нет", "Операций с высоким риском в этом файле не найдено. Средний риск смотрите в разделе «Операции».");
  const item = cases.find(c => c.key === key) || cases[0];
  const list = h("div", { class: "list" }), bar = h("i"), counter = h("p", { class: "lead" });
  function refresh() {
    const place = list.scrollTop, closed = cases.filter(c => work.statuses[c.key] === "Закрыто").length;
    list.replaceChildren(...cases.map(c => caseCard(c, c === item)));
    list.scrollTop = place;
    bar.style.width = `${closed / cases.length * 100}%`;
    counter.textContent = `Закрыто ${closed} из ${cases.length}. Начните с верхних: у них самый высокий риск.`;
  }
  refresh();
  const graph = h("div", { style: "min-height:180px" });
  if (item.tx_ids.length > 1) fill(graph, api("case", { key: item.key }), data => [moneyGraph(data, { onNode: openAccount }), h("div", { style: "margin-top:12px" }, legend())]);
  const note = h("textarea", { id: "note", maxlength: 2000, placeholder: "Например: клиент подтвердил покупку машины", oninput: () => { work.notes[item.key] = note.value; remember(); } });
  note.value = work.notes[item.key] || "";
  const status = () => work.statuses[item.key] || state.statuses[0];
  const time = item.tx_ids.length > 1 ? `${moment(item.start)} – ${moment(item.end)}` : moment(item.start);
  const page = h("section", { class: "page" }, h("div", { class: "wrap" },
    h("div", {}, h("h1", {}, "Дела"), counter), h("div", { class: "progress" }, bar),
    h("div", { class: "split" }, list, h("article", { class: "card detail", id: "detail" },
      h("div", { class: "head" }, h("div", {}, h("h2", {}, item.kind), h("p", {}, item.story), h("p", { class: "mute small-text" }, time)), scoreView(item.risk)),
      item.tx_ids.length > 1 ? graph : h("div", { class: "row" }, item.accounts.map(a => h("button", { type: "button", class: "btn quiet", onclick: () => openAccount(a) }, `Связи ${a}`))),
      h("div", { class: "work" }, h("div", {}, h("span", { class: "label" }, "Статус"), segmented("Статус", state.statuses.map(s => [s, s]), status(), value => { work.statuses[item.key] = value; remember(); refresh(); })),
        h("div", {}, h("label", { class: "label", for: "note" }, "Заметка"), note)),
      h("div", { class: "row" }, reportButton(() => ({ case: item.key, status: status(), note: note.value }))),
      h("div", {}, h("h3", { style: "margin-bottom:8px" }, "Операции по порядку времени"), rowsTable(item.tx_ids))))));
  page.addEventListener("shown", () => {
    const now = list.querySelector("[aria-current]");
    if (now) list.scrollTop = now.offsetTop - list.offsetTop - 60;
    if (key && innerWidth <= 1080) document.getElementById("detail").scrollIntoView();
  });
  return page;
}

/* Операции и счета */
function risksPage() {
  const table = h("div", { class: "card" }), side = h("aside", { class: "card side", "aria-label": "Почему такая оценка" }), chips = h("div", { class: "chips", role: "group", "aria-label": "Уровень риска" });
  const isTx = () => query.view === "tx", idOf = row => (isTx() ? row.transaction_id : row.account);
  const columns = () => (isTx() ? [["risk_score", "Риск"], ["transaction_id", "Операция"], ["sender_account", "От кого"], ["receiver_account", "Кому"], ["amount", "Сумма", "num"], ["timestamp", "Когда"], [null, "Почему"]]
    : [["risk_score", "Риск"], ["account", "Счёт"], ["sent_sum", "Отправил", "num"], ["received_sum", "Получил", "num"], [null, "Почему"]]);

  function draw() {
    const source = isTx() ? state.transactions : state.accounts, text = query.text.trim().toLowerCase();
    const found = source.filter(row => query.levels.includes(row.risk_level) && (!text || (isTx()
      ? [row.transaction_id, row.sender_account, row.receiver_account, row.city, row.channel] : [row.account]).some(v => v.toLowerCase().includes(text))));
    const sign = query.down ? -1 : 1, field = query.sort;
    found.sort((a, b) => sign * (typeof a[field] === "number" ? a[field] - b[field] : String(a[field]).localeCompare(String(b[field]))));
    const counts = {};
    source.forEach(row => { counts[row.risk_level] = (counts[row.risk_level] || 0) + 1; });
    chips.replaceChildren(...Object.keys(LEVELS).map(level => h("button", { type: "button", class: "chip", "aria-pressed": String(query.levels.includes(level)), onclick: () => {
      query.levels = query.levels.includes(level) ? query.levels.filter(l => l !== level) : [...query.levels, level];
      query.shown = PAGE_SIZE; draw();
    } }, `${level[0].toUpperCase()}${level.slice(1)} ${LIMITS[level]}: ${number(counts[level] || 0)}`)));
    if (!found.length) {
      table.replaceChildren(h("h3", {}, "Ничего не нашлось"), h("p", { class: "mute" }, "Включите другой уровень риска или измените поиск."));
      side.hidden = true;
      return;
    }
    const picked = found.find(row => idOf(row) === query.picked) || found[0];
    const pick = row => { query.picked = idOf(row); draw(); if (innerWidth <= 1080) side.scrollIntoView({ block: "start" }); };
    const cells = row => (isTx() ? [h("td", { class: "name" }, row.sender_account), h("td", { class: "name" }, row.receiver_account), h("td", { class: "num" }, money(row.amount)), h("td", { class: "nowrap" }, inTable(row.timestamp))]
      : [h("td", { class: "num" }, money(row.sent_sum)), h("td", { class: "num" }, money(row.received_sum))]);
    table.replaceChildren(h("div", { class: "scroll" }, h("table", {}, h("thead", {}, h("tr", {}, columns().map(([name, title, cls]) =>
      h("th", { class: cls, "aria-sort": name === query.sort ? (query.down ? "descending" : "ascending") : null }, name ? h("button", { type: "button", onclick: () => {
        query.down = name === query.sort ? !query.down : true; query.sort = name; draw();
      } }, title + (name === query.sort ? (query.down ? " ↓" : " ↑") : "")) : title)))),
    h("tbody", {}, found.slice(0, query.shown).map(row => h("tr", { class: "pick", "aria-selected": String(row === picked), onclick: () => pick(row) },
      h("td", {}, badge(row.risk_score, true)), h("td", { class: "name" }, h("button", { type: "button", class: "linkish" }, idOf(row))), cells(row), h("td", { class: "why" }, row.reasons[0])))))),
    found.length > query.shown ? h("button", { type: "button", class: "btn quiet", style: "margin-top:16px", onclick: () => { query.shown += PAGE_SIZE; draw(); } }, `Показать ещё, всего ${number(found.length)}`) : null);
    side.hidden = false;
    const accounts = isTx() ? [...new Set([picked.sender_account, picked.receiver_account])] : [picked.account];
    const age = picked.sender_account_age_days;
    side.replaceChildren(...[h("h3", {}, `${isTx() ? "Операция" : "Счёт"} ${idOf(picked)}`), scoreView(picked.risk_score), reasonsView(picked.reasons),
      isTx() && h("p", { class: "small-text mute" }, `${moment(picked.timestamp)}. ${picked.city}, канал ${picked.channel}. Счёту отправителя ${age === null ? "неизвестно сколько дней" : plural(age, "день", "дня", "дней")}.`),
      !isTx() && h("p", { class: "small-text mute" }, `Отправил ${plural(picked.sent_count, "раз", "раза", "раз")}, получил ${plural(picked.received_count, "раз", "раза", "раз")}.`),
      h("div", { class: "stack" }, markButton(idOf(picked)),
        isTx() && picked.amount >= state.big_amount && h("button", { type: "button", class: "btn violet", onclick: () => go("graph", "path", picked.transaction_id) }, "Найти, куда ушли деньги"),
        accounts.map(a => h("button", { type: "button", class: "btn quiet", onclick: () => openAccount(a) }, `Связи ${a}`)))].filter(Boolean));
  }
  const search = h("input", { class: "field", type: "search", placeholder: "Счёт, операция или город", "aria-label": "Поиск", oninput: () => { query.text = search.value; query.shown = PAGE_SIZE; draw(); } });
  search.value = query.text;
  draw();
  return h("section", { class: "page" }, h("div", { class: "wrap" },
    h("div", { class: "tools" }, h("h1", {}, "Операции и счета"), h("a", { class: "btn quiet", href: `/api/results.csv?file=${state.file}`, download: "results.csv" }, "Скачать results.csv")),
    h("div", { class: "tools" }, h("div", { class: "row" }, segmented("Что показать", [["tx", "Операции"], ["accounts", "Счета"]], query.view, value => {
      query = { ...query, view: value, sort: "risk_score", down: true, picked: null, shown: PAGE_SIZE }; draw();
    }), chips), search), markedView(), h("div", { class: "with-side" }, table, side)));
}

/* Граф */
function graphPage(mode = "path", id = "") {
  const modes = segmented("Что показать", [["path", "Путь денег"], ["account", "Счёт и соседи"]], mode, value => go("graph", value));
  const body = h("div", {});
  const page = h("section", { class: "page" }, h("div", { class: "wrap" }, h("div", { class: "tools" }, h("h1", {}, mode === "path" ? "Путь денег" : "Связи счёта"), modes), body));
  (mode === "account" ? accountView : pathView)(body, id);
  return page;
}
async function pathView(body, id) {
  const mine = drawing;
  let paths;
  try { paths = await api("paths"); } catch (error) { body.replaceChildren(h("p", {}, error.message)); return; }
  if (mine !== drawing) return;
  if (!paths.length && !id) { body.replaceChildren(h("p", {}, `В файле нет переводов от ${money(state.big_amount)}.`)); return; }
  if (id && !paths.some(p => p.id === id)) paths = [{ id, length: 0 }, ...paths];
  const chosen = id || paths[0].id;
  const select = picker("path", paths.filter(p => state.byId.has(p.id)).map(path => {
    const row = state.byId.get(path.id), moved = path.length !== 1;
    return { value: path.id, title: `${money(row.amount)}, ${row.sender_account} → ${row.receiver_account}`, risk: row.risk_score,
      note: inTable(row.timestamp) + (path.length > 1 ? `, путь из ${plural(path.length, "перевода", "переводов", "переводов")}` : ""),
      group: moved ? "Деньги пошли дальше" : "Остались у получателя или след потерялся" };
  }), chosen, value => go("graph", "path", value));
  const result = h("div", { class: "card detail" });
  body.replaceChildren(h("label", { class: "label", for: "path" }, "Крупный перевод"), select, h("div", { style: "margin-top:22px" }, result));
  fill(result, api("path", { tx: chosen }), data => [
    h("dl", { class: "answers", style: "margin:0" }, [["Отправили", data.sources.join(", ")], ["Прошли через", data.middle.join(", ") || "никого"], ["Получили в конце", data.receivers.map(r => `${r.account} (${money(r.amount)})`).join(", ")]]
      .map(([name, value]) => h("div", {}, h("dt", {}, name), h("dd", {}, value)))),
    moneyGraph(data, { onNode: openAccount }), legend(),
    h("p", { class: "mute small-text" }, (data.returned ? "Деньги прошли по кругу и вернулись к отправителю. " : "") + "Путь предполагаемый: переводы связаны по времени (до 36 часов) и сумме."),
    rowsTable(data.tx_ids)]);
}
function accountView(body, id) {
  const account = state.accountById.has(id) ? id : state.accounts[0].account, row = state.accountById.get(account);
  const select = picker("account", state.accounts.map(a => ({ value: a.account, title: a.account, risk: a.risk_score, note: a.reasons[0] })), account,
    value => go("graph", "account", value));
  const graph = h("div", { class: "card detail" }), table = h("div", { class: "card", style: "margin-top:26px" });
  const load = () => fill(graph, api("account", { account, steps: accountSteps }), data => {
    table.replaceChildren(h("h3", { style: "margin-bottom:8px" }, "Операции счёта"), rowsTable(data.tx_ids));
    return [moneyGraph(data, { focus: account, onNode: openAccount }), legend(),
      h("p", { class: "mute small-text" }, "Слева те, кто прислал деньги, справа те, кому счёт отправил." + (data.hidden ? ` Чтобы граф читался, скрыли менее рискованные счета: ${data.hidden}.` : ""))];
  });
  body.replaceChildren(h("div", { class: "pickers" }, h("div", {}, h("label", { class: "label", for: "account" }, "Счёт, сначала самые рискованные"), select),
    segmented("Насколько далеко смотреть", [[1, "Соседи"], [2, "И их соседи"]], accountSteps, value => { accountSteps = value; load(); })),
  h("div", { class: "with-side", style: "margin-top:22px" }, h("div", {}, graph, table), h("aside", { class: "card side" }, h("h3", {}, `Счёт ${account}`), scoreView(row.risk_score), reasonsView(row.reasons),
    h("div", { class: "stack" }, markButton(account), reportButton(() => ({ account }))))));
  load();
}

/* Проверка */
function checkPage() {
  const result = h("div", {}), start = h("button", { type: "button", class: "btn", onclick: async () => {
    start.disabled = true; start.textContent = "Ищу схемы в 20 файлах…";
    try { state.check = await api("check"); show(); } catch (error) { say(error.message, "bad"); start.disabled = false; start.textContent = "Запустить проверку"; }
  } }, "Запустить проверку");
  function show() {
    const data = state.check, percent = value => `${Math.round(value * 100)}%`;
    result.replaceChildren(h("div", { class: "scoreboard" }, h("div", { class: "card stack" },
      [[percent(data.recall), "подброшенных операций нашли"], [percent(data.precision), "отмеченных действительно подозрительные"], [number(data.false), `ложных тревог из ${number(data.flagged)} отмеченных`]]
        .map(([value, text]) => h("div", { class: "stat" }, h("b", {}, value), h("span", { class: "mute" }, text)))),
    h("div", { class: "card" }, h("h3", { style: "margin-bottom:10px" }, "Сколько схем каждого вида нашли"), data.schemes.map(s => h("div", { class: "bar" }, h("span", {}, s.kind),
      h("div", { class: "progress" }, h("i", { style: `width:${s.found / s.planted * 100}%` })), h("span", {}, `${s.found} из ${s.planted}`))))),
    h("p", { class: "mute small-text", style: "margin-top:22px;max-width:52em" }, "Схема найдена, если высокий риск получила хотя бы половина её операций. Данные придумали мы сами, поэтому это не точность на реальных переводах и не оценка жюри."));
  }
  if (state.check) show(); else result.append(start);
  return h("section", { class: "page" }, h("div", { class: "wrap" }, h("div", {}, h("h1", {}, "Проверяем сами себя"),
    h("p", { class: "lead" }, "Программа придумывает 20 файлов, прячет в них схемы и смотрит, сколько найдёт. Часть схем нарочно труднее, чем ожидают правила.")), result));
}
const simple = (title, text) => h("section", { class: "page" }, h("div", { class: "wrap" }, h("h1", {}, title), h("p", { class: "lead" }, text)));

/* Переходы и файл */
const PAGES = { home: homePage, cases: casesPage, risks: risksPage, graph: graphPage, check: checkPage };
function show() {
  if (!state) return;
  let parts;
  try { parts = location.hash.slice(1).split("/").map(decodeURIComponent); } catch (error) { parts = ["home"]; }
  if (parts[0] === "main") return;
  const name = Object.hasOwn(PAGES, parts[0]) ? parts[0] : "home";
  drawing += 1;
  const page = PAGES[name](...parts.slice(1).filter(Boolean));
  main.replaceChildren(page);
  scrollTo(0, 0);
  page.dispatchEvent(new Event("shown"));
  document.querySelectorAll(".tabs a").forEach(link => {
    if (link.hash === "#" + name) link.setAttribute("aria-current", "page"); else link.removeAttribute("aria-current");
  });
}
function open(data, name) {
  const check = state && state.check;
  state = { ...data, check };
  state.byId = new Map(data.transactions.map(t => [t.transaction_id, t]));
  state.accountById = new Map(data.accounts.map(a => [a.account, a]));
  state.oneYear = data.transactions[0].timestamp.slice(0, 4) === data.transactions[data.transactions.length - 1].timestamp.slice(0, 4);
  query = { ...query, text: "", picked: null, shown: PAGE_SIZE, levels: ["высокий", "средний"] };
  recall();
  document.getElementById("filename").textContent = name ? `Открыт файл ${name}` : "Открыты демо-данные кейса, все они вымышленные";
  messages.replaceChildren();
  data.warnings.forEach(text => say(text));
}
const chooseFile = () => document.getElementById("file").click();
async function upload(file) {
  if (!file) return;
  document.querySelectorAll("[data-upload]").forEach(b => { b.disabled = true; b.textContent = "Проверяю…"; });
  try {
    const data = await (await ask("/api/file", { method: "POST", body: file })).json();
    open(data, file.name);
    say(`Файл ${file.name} загружен: ${plural(data.transactions.length, "операция", "операции", "операций")}, ${plural(data.cases.length, "дело", "дела", "дел")}.`, "good");
    if (location.hash === "#home" || !location.hash) show(); else go("home");
  } catch (error) { messages.replaceChildren(); say(`Файл не загружен. ${error.message}`, "bad"); scrollTo(0, 0); }
  document.querySelectorAll("[data-upload]").forEach(b => { b.disabled = false; b.textContent = "Загрузить CSV"; });
}

document.querySelectorAll("[data-upload]").forEach(b => b.addEventListener("click", chooseFile));
document.getElementById("file").addEventListener("change", event => { upload(event.target.files[0]); event.target.value = ""; });
document.getElementById("theme").addEventListener("click", () => {
  const theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = theme;
  try { localStorage.setItem("trace-theme", theme); } catch (error) { /* запоминать негде */ }
});
const drop = document.getElementById("drop");
addEventListener("dragover", event => { event.preventDefault(); if (event.dataTransfer.types.includes("Files")) drop.hidden = false; });
addEventListener("dragleave", event => { if (!event.relatedTarget) drop.hidden = true; });
addEventListener("drop", event => { event.preventDefault(); drop.hidden = true; upload(event.dataTransfer.files[0]); });
addEventListener("hashchange", show);
addEventListener("pointerdown", event => document.querySelectorAll(".picker").forEach(box => box.closeIfOutside(event.target)));
fetch("/api/file").then(answer => (answer.ok ? answer.json() : Promise.reject())).then(data => { open(data); show(); })
  .catch(() => { main.replaceChildren(simple("Данные не открылись", "Перезапустите программу командой python app.py и обновите страницу.")); });
