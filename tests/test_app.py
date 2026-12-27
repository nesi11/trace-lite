"""Проверяем ответы сервера без браузера."""
from pathlib import Path

import pytest

from app import app
from trace_lite.graph import MAX_NODES, build_graph, layout_account, layout_flow, neighborhood
from trace_lite.loader import REQUIRED, load_csv
from trace_lite.scoring import analyze

ROOT = Path(__file__).parent.parent
ONE = ",".join(REQUIRED) + "\nT1,2026-01-01 10:00:00,A,B,100,web,Актобе,"


@pytest.fixture(scope="module")
def client():
    return app.test_client()


@pytest.fixture(scope="module")
def demo(client):
    return client.get("/api/file").json


def test_page_and_its_files_open(client):
    html = client.get("/").text
    for name in ("style.css", "fonts.css", "theme.js", "graph.js", "app.js", "icon.svg", "owl.svg"):
        assert client.get("/" + name).status_code == 200
        assert name in html or name == "owl.svg"
    assert client.get("/app.py").status_code == 404


def test_scores_on_page_match_results_csv(client, demo):
    saved = (ROOT / "results.csv").read_text(encoding="utf-8")
    assert client.get("/api/results.csv").text == saved
    on_page = {t["transaction_id"]: t["risk_score"] for t in demo["transactions"]}
    lines = [line.split(",") for line in saved.splitlines()[1:]]
    assert {tx: int(score) for tx, score in lines} == on_page and len(lines) == 1000


def test_every_case_has_graph_and_report(client, demo):
    assert len(demo["cases"]) == 25
    for case in demo["cases"]:
        graph = client.get("/api/case", query_string={"key": case["key"]}).json
        assert len(graph["steps"]) == len(case["tx_ids"])
        assert {n["id"] for n in graph["nodes"]} >= {s["to"] for s in graph["steps"]}
    pdf = client.post("/api/report", json={"case": case["key"], "status": "Закрыто", "note": "Проверил"})
    assert pdf.data.startswith(b"%PDF")
    assert client.post("/api/report", json={"account": "ACC0109"}).data.startswith(b"%PDF")


def test_money_path(client):
    paths = client.get("/api/paths").json
    path = client.get("/api/path", query_string={"tx": "T000803"}).json
    assert paths[0]["length"] > 1
    assert path["sources"] == ["ACC0217"] and [r["account"] for r in path["receivers"]] == ["ACC0137"]


def test_account_neighbors(client):
    near = client.get("/api/account?account=ACC0109").json
    far = client.get("/api/account?account=ACC0109&steps=2").json
    assert len(near["nodes"]) < len(far["nodes"]) <= MAX_NODES and far["hidden"] > 0


@pytest.mark.parametrize("url", ["/api/account?account=нет", "/api/path?tx=нет", "/api/case?key=нет"])
def test_unknown_item_gives_message(client, url):
    answer = client.get(url)
    assert answer.status_code == 404 and "нет" in answer.json["error"]


def test_upload_new_file(client, demo):
    new = client.post("/api/file", data=ONE.encode()).json
    assert new["file"] != demo["file"] and new["transactions"][0]["sender_account_age_days"] is None
    assert "Возраст" in new["warnings"][0]
    assert client.get("/api/paths", query_string={"file": new["file"]}).json == []


def test_broken_file_shows_message_not_crash(client):
    answer = client.post("/api/file", data=b"a,b\n1,2")
    assert answer.status_code == 400 and "не таблица с транзакциями" in answer.json["error"]


def test_forgotten_file_asks_to_upload_again(client):
    answer = client.get("/api/file?file=abc")
    assert answer.status_code == 410 and "ещё раз" in answer.json["error"]


def test_foreign_code_is_blocked(client):
    assert "default-src 'self'" in client.get("/").headers["Content-Security-Policy"]
    for name in ("app.js", "graph.js"):  # имена счетов вставляем только как текст
        assert "innerHTML" not in (ROOT / "web" / name).read_text(encoding="utf-8")


def test_every_graph_has_place_for_every_account():
    analysis = analyze(load_csv((ROOT / "data/transactions.csv").read_bytes())[0])
    tx, graph = analysis.transactions, build_graph(analysis.transactions)
    scores = dict(zip(analysis.accounts["account"], analysis.accounts["risk_score"]))
    for account in scores:
        for steps in (1, 2):
            small, _ = neighborhood(graph, account, steps, scores)
            places = layout_account(small, account)
            assert set(places) == set(small) and len(set(places.values())) == len(small)
    for scheme in analysis.schemes:
        flow = build_graph(tx[tx["transaction_id"].isin(scheme.tx_ids)])
        places = layout_flow(flow)
        assert set(places) == set(flow) and len(set(places.values())) == len(flow)
