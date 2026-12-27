from pathlib import Path

import pytest

from trace_lite.cases import build_cases
from trace_lite.graph import build_graph, layout_account, layout_flow, money_steps
from trace_lite.loader import load_csv
from trace_lite.quality import SCHEMES, check, make_world
from trace_lite.report import make_report
from trace_lite.scoring import analyze

ROOT = Path(__file__).parent.parent


@pytest.fixture(scope="module")
def analysis():
    return analyze(load_csv((ROOT / "data/transactions.csv").read_bytes())[0])


def test_every_high_risk_operation_is_in_exactly_one_case(analysis):
    tx = analysis.transactions
    inside = [i for case in build_cases(analysis) for i in case.tx_ids]
    assert len(inside) == len(set(inside))
    assert set(tx.loc[tx["risk_score"] >= 70, "transaction_id"]) == set(inside)


def test_steps_follow_time_and_match_arrows(analysis):
    tx = analysis.transactions
    for scheme in analysis.schemes:
        rows = tx[tx["transaction_id"].isin(scheme.tx_ids)]
        steps, graph = money_steps(rows), build_graph(rows)
        assert len(steps) == len(rows)
        assert {(step["from"], step["to"]) for step in steps} == set(graph.edges)


def test_report_for_every_case(analysis):
    tx = analysis.transactions
    levels = dict(zip(analysis.accounts["account"], analysis.accounts["risk_level"]))
    for case in build_cases(analysis):
        rows = tx[tx["transaction_id"].isin(case.tx_ids)]
        graph = build_graph(rows)
        pdf = make_report(case.kind, case.risk, "высокий", [case.story], rows, graph,
                          layout_flow(graph), levels, "Проверяется", "Заметка")
        assert pdf.startswith(b"%PDF")


def test_report_for_busy_account(analysis):
    tx = analysis.transactions
    rows = tx[tx["receiver_account"] == "ACC0109"]
    graph = build_graph(rows)
    levels = dict(zip(analysis.accounts["account"], analysis.accounts["risk_level"]))
    assert make_report("Счёт", 0, "низкий", ["Нет"], rows, graph, layout_account(graph, "ACC0109"), levels)


def test_quality_is_repeatable_and_honest():
    assert make_world(3).equals(make_world(3))
    totals, table = check(worlds=2)
    assert totals["hits"] + totals["false"] == totals["flagged"]
    assert list(table["Схема"]) == list(SCHEMES) and (table["Подбросили"] == 4).all()
