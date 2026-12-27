"""Шаг 4. Граф: счета это точки, переводы это стрелки."""
from dataclasses import dataclass

import networkx as nx
import pandas as pd
import plotly.graph_objects as go

from .rules import CHAIN_MIN_TRANSFERS, find_chains, find_circles, find_splits, money, plural
from .scoring import MEDIUM

NODE_COLORS = {"высокий": "#d1495b", "средний": "#e8a33d", "низкий": "#8fa3ad"}
RISK_LINE, CALM_LINE = "#d1495b", "#b8c2c8"
MAX_NODES = 40


@dataclass(frozen=True)
class Scheme:
    title: str
    kind: str
    transaction_ids: tuple[str, ...]
    positions: dict[str, tuple[float, float]]  # где рисовать каждый счёт


def list_schemes(df: pd.DataFrame) -> list[Scheme]:
    """Все найденные цепочки, круги и разделения. Сначала самые крупные."""
    schemes = []
    for path in find_chains(df):
        if len(path) >= CHAIN_MIN_TRANSFERS:
            accounts = [path[0].sender_account] + [row.receiver_account for row in path]
            schemes.append((path[0].amount, "Цепочка посредников", path, f"{accounts[0]} → … → {accounts[-1]}",
                            {name: (float(i), 0.0) for i, name in enumerate(accounts)}))
    for path in find_circles(df):
        accounts = [row.sender_account for row in path]
        places = nx.circular_layout(accounts)
        schemes.append((path[0].amount, "Деньги по кругу", path, f"{accounts[0]} → … → {accounts[0]}",
                        {name: (float(x), float(y)) for name, (x, y) in places.items()}))
    for item in find_splits(df):
        places = {item["source"]: (1.0, 0.0), item["target"]: (3.0, 0.0)}
        middle = item["middle"]
        places |= {name: (2.0, float(i - (len(middle) - 1) / 2)) for i, name in enumerate(middle)}
        places |= {row.sender_account: (0.0, 0.0) for row in item["rows"] if row.sender_account not in places}
        schemes.append((item["rows"][0].amount, "Разделили и собрали", item["rows"],
                        f"{item['source']} → … → {item['target']}", places))
    schemes.sort(key=lambda s: -s[0])
    return [Scheme(f"{kind}: {route}, {money(amount)}", kind, tuple(r.transaction_id for r in rows), places)
            for amount, kind, rows, route, places in schemes]


def build_graph(operations: pd.DataFrame, accounts: pd.DataFrame) -> nx.DiGraph:
    """Несколько переводов между одной парой счетов складываем в одну стрелку."""
    graph = nx.DiGraph()
    info = accounts.set_index("account")
    for (sender, receiver), group in operations.groupby(["sender_account", "receiver_account"]):
        graph.add_edge(sender, receiver, amount=group["amount"].sum(), count=len(group),
                       risk=int(group["risk_score"].max()), first=group["timestamp"].min())
    for name in graph:
        row = info.loc[name]
        graph.nodes[name].update(risk=int(row["risk_score"]), level=row["level"], reason=row["reasons"][0])
    return graph


def neighbours(graph: nx.DiGraph, account: str, steps: int, only_risky: bool) -> tuple[nx.DiGraph, int]:
    """Счёт и его соседи на 1-2 шага. Второе число: сколько счетов не поместилось."""
    view = graph
    if only_risky:
        view = graph.edge_subgraph([(a, b) for a, b, e in graph.edges(data=True) if e["risk"] >= MEDIUM])
    if account not in view:
        return graph.subgraph([account]).copy(), 0
    distance = nx.single_source_shortest_path_length(view.to_undirected(as_view=True), account, cutoff=steps)
    # Если соседей слишком много, оставляем ближних и более рискованных.
    order = sorted(distance, key=lambda n: (distance[n], -graph.nodes[n]["risk"], n))
    kept = view.subgraph(order[:MAX_NODES]).copy()
    kept = kept.subgraph(nx.node_connected_component(kept.to_undirected(as_view=True), account)).copy()
    return kept, len(order) - len(kept)


def draw(graph: nx.DiGraph, positions: dict | None = None, center: str | None = None, labels: bool = False) -> go.Figure:
    """labels=True подписывает суммы на стрелках."""
    positions = positions or nx.spring_layout(graph.to_undirected(), seed=7, k=1.6 / max(1, len(graph)) ** 0.5, iterations=200)
    figure = go.Figure()
    middle_x, middle_y, hints = [], [], []
    for sender, receiver, edge in graph.edges(data=True):
        (x0, y0), (x1, y1) = positions[sender], positions[receiver]
        risky = edge["risk"] >= MEDIUM
        figure.add_annotation(x=x1, y=y1, ax=x0, ay=y0, xref="x", yref="y", axref="x", ayref="y", text="",
                              showarrow=True, arrowhead=2, arrowsize=1.1, standoff=17, startstandoff=15,
                              arrowwidth=2.4 if risky else 1.2, arrowcolor=RISK_LINE if risky else CALM_LINE)
        x, y = (x0 + x1) / 2, (y0 + y1) / 2
        middle_x.append(x), middle_y.append(y)
        hints.append(f"{sender} → {receiver}<br>{money(edge['amount'])}, "
                     f"{plural(edge['count'], 'перевод', 'перевода', 'переводов')}<br>"
                     f"Первый: {edge['first']:%d.%m.%Y %H:%M}<br>Риск: {edge['risk']} из 100")
        if labels:
            figure.add_annotation(x=x, y=y, text=f"{money(edge['amount'])}<br>{edge['first']:%d.%m %H:%M}",
                                  showarrow=False, yshift=24, font=dict(size=12, color="#38444d"),
                                  bgcolor="rgba(255,255,255,0.85)")
    figure.add_trace(go.Scatter(x=middle_x, y=middle_y, mode="markers", hovertext=hints, hoverinfo="text",
                                marker=dict(size=16, color="rgba(0,0,0,0)"), showlegend=False))
    for level, color in NODE_COLORS.items():
        names = [n for n in graph if graph.nodes[n]["level"] == level]
        figure.add_trace(go.Scatter(
            x=[positions[n][0] for n in names] or [None], y=[positions[n][1] for n in names] or [None],
            mode="markers+text", text=names, textposition="bottom center", customdata=names, name=f"{level} риск",
            hovertext=[f"{n}: {graph.nodes[n]['risk']} из 100<br>{graph.nodes[n]['reason']}" for n in names],
            hoverinfo="text", textfont=dict(size=12, color="#1f2328"),
            marker=dict(color=color, size=[36 if n == center else 26 for n in names] or [26],
                        line=dict(width=[4 if n == center else 1 for n in names] or [1], color="#1f2328"))))
    xs, ys = [p[0] for p in positions.values()], [p[1] for p in positions.values()]
    pad_x, pad_y = max(0.25, (max(xs) - min(xs)) * 0.1), max(0.5, (max(ys) - min(ys)) * 0.18)
    figure.update_layout(height=560, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white", paper_bgcolor="white",
                         legend=dict(orientation="h", y=1.06, itemclick=False, itemdoubleclick=False,
                                     font=dict(color="#1f2328")),
                         clickmode="event+select", dragmode="pan",
                         xaxis=dict(visible=False, range=[min(xs) - pad_x, max(xs) + pad_x]),
                         yaxis=dict(visible=False, range=[min(ys) - pad_y, max(ys) + pad_y]))
    return figure
