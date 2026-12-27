"""TRACE Lite. Запуск: streamlit run app.py"""
from pathlib import Path

import pandas as pd
import streamlit as st

from trace.graph import build_graph, draw, list_schemes, neighbours
from trace.loader import FileError, load_csv, summary
from trace.rules import money
from trace.scoring import HIGH, results_table, score_all

DEMO = Path(__file__).parent / "data" / "transactions.csv"
COLORS = {"высокий": "#fde2df", "средний": "#fff0cc", "низкий": ""}
MARKS = {"высокий": "🔴", "средний": "🟠", "низкий": "🟢"}

st.set_page_config(page_title="TRACE Lite", page_icon="🔎", layout="wide")


@st.cache_data(show_spinner="Проверяем файл и считаем риск…")
def analyse(raw: bytes):
    loaded = load_csv(raw)
    operations, accounts = score_all(loaded.data)
    return loaded.data, loaded.warnings, operations, accounts, build_graph(operations, accounts), list_schemes(loaded.data)


def open_graph(account: str):
    """Кнопка «Показать связи»: открывает раздел «Граф» на нужном счёте."""
    st.session_state.page = "Граф"
    st.session_state.graph_mode = "Вокруг счёта"
    st.session_state.graph_account = account


def show_table(frame: pd.DataFrame, key: str):
    """Таблица рисков. Возвращает выбранную строку."""
    colored = frame.style.apply(lambda row: [f"background-color: {COLORS[row['Уровень']]}; color: #1f2328"
                                             if COLORS[row["Уровень"]] else ""] * len(row), axis=1)
    event = st.dataframe(colored, hide_index=True, width="stretch", height=430, key=key,
                         on_select="rerun", selection_mode="single-row",
                         column_config={"Сумма, ₸": st.column_config.NumberColumn(format="localized"),
                                        "Получено, ₸": st.column_config.NumberColumn(format="localized"),
                                        "Отправлено, ₸": st.column_config.NumberColumn(format="localized")})
    rows = event.selection.rows
    return rows[0] if rows and rows[0] < len(frame) else 0


def card(name: str, row, details: str, linked: list[str]):
    """Карточка с причинами. Решение принимает аналитик."""
    marked = st.session_state.setdefault("marked", set())
    with st.container(border=True):
        st.subheader(f"{MARKS[row.level]} {name}: {row.risk_score} из 100, риск {row.level}")
        st.caption(details)
        for reason in row.reasons:
            st.markdown(f"- {reason}")
        on = name in marked
        buttons = st.columns(len(linked) + 1)
        for column, account in zip(buttons[1:], linked):
            column.button(f"Показать связи {account}", key=f"graph_{name}_{account}",
                          on_click=open_graph, args=(account,), width="stretch")
        if buttons[0].button("Снять отметку" if on else "Отметить для проверки", key=f"mark_{name}", width="stretch"):
            marked.symmetric_difference_update({name})
            st.rerun()
        if on:
            st.success("Отмечено для проверки")


st.title("TRACE Lite")
st.caption("Подсказывает аналитику, какие операции проверить первыми. Оценка риска не доказывает вину: решение принимает человек.")

uploaded = st.file_uploader("CSV с операциями", type="csv", help="Без файла показаны вымышленные данные организаторов")
raw = uploaded.getvalue() if uploaded else DEMO.read_bytes()
if not uploaded:
    st.info("Сейчас открыт демо-файл с вымышленными операциями. Загрузите свой CSV, чтобы заменить его.")

try:
    data, warnings, operations, accounts, graph, schemes = analyse(raw)
except FileError as error:
    st.error(f"Файл не подошёл. {error}")
    st.stop()

for text in warnings:
    st.warning(text)

st.session_state.setdefault("page", "Данные")
page = st.segmented_control("Раздел", ["Данные", "Риски", "Граф"], key="page", required=True, label_visibility="collapsed")

if page == "Данные":
    totals = summary(data)
    a, b, c = st.columns(3)
    a.metric("Операций", f"{totals['operations']:,}".replace(",", " "))
    b.metric("Счетов", totals["accounts"])
    c.metric("Общая сумма", money(totals["total"]))
    st.dataframe(data.rename(columns={
        "transaction_id": "Операция", "timestamp": "Дата и время", "sender_account": "Отправитель",
        "receiver_account": "Получатель", "amount": "Сумма, ₸", "channel": "Канал", "city": "Город",
        "sender_account_age_days": "Возраст счёта, дней"}), hide_index=True, width="stretch", height=480)

elif page == "Риски":
    view = st.radio("Что смотрим", ["Операции", "Счета"], horizontal=True)
    levels = st.pills("Уровень риска", list(MARKS), selection_mode="multi", default=["высокий", "средний"],
                      format_func=lambda x: f"{MARKS[x]} {x}")
    source = operations if view == "Операции" else accounts
    shown = source[source["level"].isin(levels)].reset_index(drop=True)
    st.caption(f"Показано: {len(shown)} из {len(source)}. Высокий риск: {(source['risk_score'] >= HIGH).sum()}. "
               "Уровни: 0–39 низкий, 40–69 средний, 70–100 высокий. Нажмите на строку слева, чтобы увидеть причины.")
    if shown.empty:
        st.info("С таким фильтром ничего нет. Выберите другой уровень.")
    elif view == "Операции":
        index = show_table(pd.DataFrame({
            "Операция": shown["transaction_id"], "Риск": shown["risk_score"], "Уровень": shown["level"],
            "Главная причина": shown["reasons"].str[0], "Сумма, ₸": shown["amount"],
            "Отправитель": shown["sender_account"], "Получатель": shown["receiver_account"],
            "Дата и время": shown["timestamp"].dt.strftime("%d.%m.%Y %H:%M")}), "ops")
        row = shown.iloc[index]
        card(row.transaction_id, row, f"{row.sender_account} → {row.receiver_account}, {money(row.amount)}, "
                                      f"{row.timestamp:%d.%m.%Y %H:%M}, {row.city}, {row.channel}",
             [row.sender_account, row.receiver_account])
    else:
        index = show_table(pd.DataFrame({
            "Счёт": shown["account"], "Риск": shown["risk_score"], "Уровень": shown["level"],
            "Главная причина": shown["reasons"].str[0], "Получено, ₸": shown["received"],
            "Отправлено, ₸": shown["sent"]}), "accs")
        row = shown.iloc[index]
        card(row.account, row, f"Получено {money(row.received)}, отправлено {money(row.sent)}", [row.account])
    st.download_button("Скачать results.csv", results_table(operations).to_csv(index=False), "results.csv", "text/csv")

else:
    st.session_state.setdefault("graph_mode", "Найденные схемы")
    mode = st.radio("Что показать", ["Найденные схемы", "Вокруг счёта"], key="graph_mode", horizontal=True)
    names = accounts["account"].tolist()

    if mode == "Найденные схемы":
        if not schemes:
            st.info("Цепочек, кругов и разделений в этом файле не нашлось. Посмотрите связи отдельного счёта.")
        else:
            st.caption(f"Найдено схем: {len(schemes)}. Стрелка показывает, куда ушли деньги. Наведите на точку, чтобы увидеть причину.")
            scheme = st.selectbox("Схема", schemes, format_func=lambda item: item.title)
            rows = operations[operations["transaction_id"].isin(scheme.transaction_ids)].sort_values("timestamp")
            st.plotly_chart(draw(build_graph(rows, accounts), scheme.positions, labels=True), width="stretch", key="scheme_plot")
            st.dataframe(pd.DataFrame({
                "Операция": rows["transaction_id"], "Время": rows["timestamp"].dt.strftime("%d.%m.%Y %H:%M"),
                "Отправитель": rows["sender_account"], "Получатель": rows["receiver_account"],
                "Сумма, ₸": rows["amount"], "Риск": rows["risk_score"]}), hide_index=True, width="stretch",
                column_config={"Сумма, ₸": st.column_config.NumberColumn(format="localized")})
    else:
        if st.session_state.get("graph_account") not in names:
            st.session_state.graph_account = names[0]
        left, middle, right = st.columns([2, 1, 2], vertical_alignment="bottom")
        account = left.selectbox("Счёт (сначала самые рискованные)", names, key="graph_account")
        steps = middle.radio("Шагов от счёта", [1, 2], index=1, horizontal=True)
        only_risky = right.toggle("Только подозрительные переводы", value=True, help="Переводы с риском 40 и выше")
        part, hidden = neighbours(graph, account, steps, only_risky)
        if len(part) == 1:
            st.info("У этого счёта нет подозрительных переводов. Выключите фильтр, чтобы увидеть обычные.")
        else:
            st.plotly_chart(draw(part, center=account, labels=len(part) <= 6), width="stretch", key="account_plot")
            st.caption("Выбранный счёт крупнее и с толстой рамкой. Красные стрелки: переводы, которые стоит проверить."
                       + (f" Не поместилось счетов: {hidden}, показаны самые близкие и рискованные." if hidden else ""))
        row = accounts[accounts["account"] == account].iloc[0]
        card(account, row, f"Получено {money(row.received)}, отправлено {money(row.sent)}", [])
