"""Отчёт для аналитика в PDF: оценка, причины, картинка графа и таблица операций."""
import io
from pathlib import Path

import matplotlib
import networkx as nx
import pandas as pd
from fpdf import FPDF
from fpdf.fonts import FontFace
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from .graph import COLORS, INK
from .rules import money

FONTS = Path(matplotlib.get_data_path()) / "fonts" / "ttf"  # DejaVu Sans знает кириллицу и знак тенге
MAX_ROWS = 60


def graph_picture(graph: nx.DiGraph, places: dict, levels: dict) -> io.BytesIO:
    figure = Figure(figsize=(9, 4.2), dpi=160)
    FigureCanvasAgg(figure)
    axes = figure.add_axes((0, 0, 1, 1))
    axes.axis("off")
    points = {node: (x, -y) for node, (x, y) in places.items()}
    risky = [bool(graph.edges[edge]["risk"] >= 70) for edge in graph.edges]
    nx.draw_networkx_edges(graph, points, ax=axes, node_size=1700, arrowsize=13,
                           edge_color=[COLORS["высокий"] if r else "#a9b8d0" for r in risky],
                           width=[1.8 if r else 0.8 for r in risky])
    for node, (x, y) in points.items():
        axes.text(x, y, node, ha="center", va="center", fontsize=8, color="white",
                  bbox={"boxstyle": "round,pad=0.45", "facecolor": COLORS[levels[node]], "edgecolor": "none"})
    if len(graph.edges) <= 12:
        nx.draw_networkx_edge_labels(
            graph, points, ax=axes, font_size=7, font_color=INK, rotate=False,
            edge_labels={(a, b): money(data["total"]) for a, b, data in graph.edges(data=True)})
    axes.margins(0.12)
    picture = io.BytesIO()
    figure.savefig(picture, format="png")
    picture.seek(0)
    return picture


def make_report(title: str, score: int, level: str, lines: list[str], rows: pd.DataFrame,
                graph: nx.DiGraph, places: dict, levels: dict, status: str = "", note: str = "") -> bytes:
    pdf = FPDF()
    pdf.add_font("Sans", "", FONTS / "DejaVuSans.ttf")
    pdf.add_font("Sans", "B", FONTS / "DejaVuSans-Bold.ttf")
    pdf.set_auto_page_break(True, margin=15)
    pdf.add_page()

    def write(text, size=10, bold=False, color=INK, gap=2):
        pdf.set_font("Sans", "B" if bold else "", size)
        pdf.set_text_color(color)
        pdf.multi_cell(0, size * 0.55, text, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(gap)

    write("TRACE Lite, отчёт для аналитика", 9, color="#596780")
    write(title, 16, bold=True)
    write(f"Риск {score} из 100, {level}", 13, bold=True, color=COLORS[level])
    for line in lines:
        write(line)
    if status:
        write(f"Статус: {status}", bold=True)
    if note:
        write(f"Заметка аналитика: {note}")
    pdf.image(graph_picture(graph, places, levels), w=pdf.epw)
    pdf.ln(3)

    write("Операции по порядку времени", 11, bold=True)
    pdf.set_font("Sans", "", 7.5)
    pdf.set_text_color(INK)
    with pdf.table(col_widths=(16, 26, 19, 19, 22, 10, 60), line_height=4.5, padding=1,
                   text_align=("LEFT", "LEFT", "LEFT", "LEFT", "RIGHT", "RIGHT", "LEFT"),
                   headings_style=FontFace(emphasis="BOLD", fill_color="#eff6ff")) as table:
        table.row(["Операция", "Время", "От кого", "Кому", "Сумма", "Риск", "Главная причина"])
        for row in rows.head(MAX_ROWS).itertuples():
            table.row([row.transaction_id, f"{row.timestamp:%d.%m.%Y %H:%M}", row.sender_account,
                       row.receiver_account, money(row.amount), str(row.risk_score), row.reasons[0]])
    pdf.ln(3)
    if len(rows) > MAX_ROWS:
        write(f"Показаны первые {MAX_ROWS} операций из {len(rows)}.", 9)
    write("Риск-скор показывает, что проверить первым. Он не доказывает мошенничество и не может быть "
          "основанием обвинить человека или заморозить деньги. Решение принимает человек.", 9, color="#596780")
    return bytes(pdf.output())
