"""Граф связей: счета - узлы, переводы - стрелки."""
from collections import defaultdict
from math import cos, pi, sin

import networkx as nx
import pandas as pd

from .rules import duration, money

INK = "#111a31"
COLORS = {"высокий": "#d32f4b", "средний": "#b05c00", "низкий": "#5b6d8c"}
PER_COLUMN = 12
MAX_NODES = 40  # больше человек на экране не разберёт


def build_graph(transactions: pd.DataFrame) -> nx.DiGraph:
    """Все переводы A -> B собираем в одну стрелку с общей суммой."""
    graph = nx.DiGraph()
    grouped = transactions.groupby(["sender_account", "receiver_account"])
    for (sender, receiver), rows in grouped:
        graph.add_edge(sender, receiver, total=rows["amount"].sum(), count=len(rows),
                       risk=int(rows["risk_score"].max()), first=rows["timestamp"].min())
    return graph


def neighborhood(graph: nx.DiGraph, account: str, steps: int, scores: dict) -> tuple[nx.DiGraph, int]:
    """Счёт и соседи на 1-2 шага. Если их слишком много, оставляем самых рискованных.

    Возвращает подграф и число скрытых счетов.
    """
    distance = nx.single_source_shortest_path_length(graph.to_undirected(as_view=True), account, steps)

    def importance(node):
        links = [graph.edges[e]["risk"] for e in ((node, account), (account, node)) if graph.has_edge(*e)]
        return distance[node], -max(links, default=0), -scores.get(node, 0), node

    chosen = {account}
    for node in sorted(distance, key=importance):
        # второй шаг показываем, только если связующий счёт уже на графе
        linked = any(n in chosen for n in nx.all_neighbors(graph, node))
        if len(chosen) < MAX_NODES and linked:
            chosen.add(node)
    return graph.subgraph(chosen).copy(), len(distance) - len(chosen)


def layout_flow(graph: nx.DiGraph) -> dict:
    """Схема или путь: деньги идут слева направо, кольцо рисуем по кругу."""
    if not nx.is_directed_acyclic_graph(graph):
        cycle = [edge[0] for edge in nx.find_cycle(graph)]
        rest = [node for node in graph if node not in cycle]
        return _circle(cycle + rest, 40 + 38 * len(graph))

    column = {}
    for node in nx.topological_sort(graph):
        column[node] = max((column[p] + 1 for p in graph.predecessors(node)), default=0)
    groups = defaultdict(list)
    for node, number in column.items():
        groups[number].append(node)
    is_line = all(len(nodes) == 1 for nodes in groups.values())
    # чем больше счетов в столбце, тем шире шаг, иначе суммы на стрелках сливаются
    gap = 200 if is_line else max(260, 38 * max(map(len, groups.values())))
    places = {}
    for number, nodes in groups.items():
        for row, node in enumerate(nodes):
            # длинную цепочку ставим зигзагом, чтобы подписи не налезали друг на друга
            y = (number % 2) * 110 if is_line else (row - (len(nodes) - 1) / 2) * 85
            places[node] = (number * gap, y)
    return places


def layout_account(graph: nx.DiGraph, focus: str) -> dict:
    """Соседи счёта: слева те, кто прислал деньги, справа те, кому он отправил. Второй шаг ещё дальше от центра."""
    distance = nx.single_source_shortest_path_length(graph.to_undirected(as_view=True), focus)
    side = {}
    for node in sorted(distance, key=lambda n: (distance[n], n)):
        if distance[node] == 1:
            side[node] = -1 if graph.has_edge(node, focus) else 1
        elif distance[node] > 1:  # на той же стороне, что и связующий счёт
            side[node] = next(side[n] for n in nx.all_neighbors(graph, node) if distance[n] == distance[node] - 1)
    places = {focus: (0, 0)}
    for direction in (-1, 1):
        x = 0
        for step in range(1, max(distance.values(), default=0) + 1):
            nodes = sorted(n for n in side if side[n] == direction and distance[n] == step)
            columns = -(-len(nodes) // PER_COLUMN)
            for index, node in enumerate(nodes):
                in_column = len(range(index % columns, len(nodes), columns))
                y = (index // columns - (in_column - 1) / 2) * 66
                places[node] = (direction * (x + 260 + 150 * (index % columns)), y)
            x += 260 + 150 * max(columns - 1, 0)
    return places


def _circle(nodes: list, radius: float) -> dict:
    step = 2 * pi / len(nodes)
    return {node: (radius * cos(i * step - pi / 2) * 1.7, radius * sin(i * step - pi / 2))
            for i, node in enumerate(nodes)}


def money_steps(rows: pd.DataFrame) -> list[dict]:
    """Переводы по порядку времени для кнопки «Показать по шагам»."""
    steps, previous = [], None
    for row in rows.sort_values("timestamp", kind="stable").itertuples():
        passed = ""
        if previous is not None:
            passed = "сразу" if row.timestamp == previous else f"через {duration(previous, row.timestamp)}"
        steps.append({"from": row.sender_account, "to": row.receiver_account, "amount": money(row.amount),
                      "time": f"{row.timestamp:%d.%m, %H:%M}", "passed": passed})
        previous = row.timestamp
    return steps


def describe(graph: nx.DiGraph, places: dict, accounts: pd.DataFrame) -> dict:
    """Граф в простом виде, который рисует страница."""
    info = accounts.set_index("account")
    nodes = [{"id": node, "x": places[node][0], "y": places[node][1], "risk": int(info.at[node, "risk_score"]),
              "level": info.at[node, "risk_level"]} for node in graph.nodes]
    edges = [{"from": sender, "to": receiver, "count": edge["count"], "risk": edge["risk"],
              "amount": money(edge["total"]), "time": f"{edge['first']:%H:%M}"}
             for sender, receiver, edge in graph.edges(data=True)]
    return {"nodes": nodes, "edges": edges}
