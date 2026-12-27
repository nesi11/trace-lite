"""Проверки на маленьких придуманных таблицах, а не на файле организаторов."""
import pandas as pd
import pytest

from trace.loader import COLUMNS, FileError, load_csv
from trace.scoring import results_table, score_all


def table(rows):
    """rows: (время, от кого, кому, сумма, канал, город, возраст)"""
    lines = [",".join(COLUMNS)]
    for i, (time, sender, receiver, amount, *rest) in enumerate(rows):
        channel, city, age = (rest + ["mobile", "Актобе", 900][len(rest):])
        lines.append(f"X{i},2026-05-{time},{sender},{receiver},{amount},{channel},{city},{age}")
    return load_csv("\n".join(lines).encode()).data


def scores(rows):
    operations, accounts = score_all(table(rows))
    return (operations.set_index("transaction_id").risk_score,
            accounts.set_index("account").risk_score, operations.set_index("transaction_id").reasons)


HEADER = ",".join(COLUMNS)
GOOD = "T1,2026-05-01 10:00:00,A,B,100,card,Актобе,50"


@pytest.mark.parametrize("raw", [
    b"", b"  \n", b"a,b\n1,2", HEADER.encode(), b"PK\x03\x04\x00\x00",
    f"{HEADER}\n{GOOD}\n1,2,3,4,5,6,7,8,9,10".encode(),
    f"{HEADER}\nT1,вчера,A,B,много,card,Актобе,5".encode(),
])
def test_bad_file_gives_clear_error(raw):
    with pytest.raises(FileError):
        load_csv(raw)


def test_bad_rows_are_skipped_and_reported():
    raw = f"{HEADER}\n{GOOD}\n{GOOD}\nT2,2026-05-01,A,B,-5,card,Актобе,5\nT3,нет,A,B,5,card,Актобе,5"
    loaded = load_csv(raw.encode())
    assert len(loaded.data) == 1 and len(loaded.warnings) == 3


def test_excel_style_file():
    raw = f"{HEADER}\n{GOOD}".replace(",", ";").encode("cp1251")
    assert load_csv(raw).data.city[0] == "Актобе"


def test_dates_with_dots():
    raw = f"{HEADER}\n{GOOD}".replace("2026-05-01 10:00:00", "02.05.2026 10:00")
    assert load_csv(raw.encode()).data.timestamp[0] == pd.Timestamp("2026-05-02 10:00")


def test_chain_of_intermediaries_is_high():
    ops, accounts, _ = scores([("01 10:00", "A", "B", 300000), ("01 10:20", "B", "C", 290000),
                               ("01 10:50", "C", "D", 280000)])
    assert (ops >= 70).all() and accounts["B"] >= 70 and accounts["C"] >= 70
    assert accounts["A"] < 70 and accounts["D"] < 70  # начало и конец цепочки проверяют после посредников


def test_slow_transfers_are_not_a_chain():
    ops, _, _ = scores([("01 10:00", "A", "B", 300000), ("03 10:20", "B", "C", 290000),
                        ("06 10:50", "C", "D", 280000)])
    assert (ops < 70).all()


def test_circle_is_high():
    ops, _, _ = scores([("01 10:00", "A", "B", 90000), ("01 15:00", "B", "C", 89000), ("02 10:00", "C", "A", 88000)])
    assert (ops >= 70).all()


def test_split_and_gather_is_high():
    ops, _, _ = scores([("01 10:00", "S", "A", 90000), ("01 10:05", "S", "B", 80000),
                        ("01 12:00", "A", "T", 88000), ("01 12:05", "B", "T", 78000)])
    assert (ops >= 70).all()


def test_salary_is_not_high():
    ops, accounts, _ = scores([(f"05 10:{i:02}", "FIRM", f"P{i}", 200000 + i * 7000) for i in range(16)])
    assert (ops < 40).all() and accounts["FIRM"] < 40


def test_gift_collection_is_not_high_but_collector_is():
    gifts = [(f"05 {8 + i}:00", f"P{i}", "Z", 9000) for i in range(10)]
    ops, _, _ = scores(gifts)
    assert (ops < 40).all()
    ops, accounts, _ = scores(gifts + [("05 20:00", "Z", "Q", 88000)])
    assert (ops >= 70).all() and accounts["Z"] >= 70 and accounts["P1"] < 40


def test_city_channel_and_age_alone_are_never_high():
    ops, _, _ = scores([("01 10:00", "A", "B", 5000, "card", "Актобе", 2), ("01 10:10", "A", "C", 5000, "card", "Астана", 2)])
    assert (ops < 70).all()


def test_every_operation_and_account_has_one_to_three_reasons():
    operations, accounts = score_all(load_csv(open("data/transactions.csv", "rb").read()).data)
    for frame in (operations, accounts):
        assert frame.risk_score.between(0, 100).all()
        assert frame.reasons.map(len).between(1, 3).all()


def test_results_file_matches_the_app():
    operations, _ = score_all(load_csv(open("data/transactions.csv", "rb").read()).data)
    saved = pd.read_csv("results.csv")
    assert list(saved.columns) == ["transaction_id", "risk_score"] and len(saved) == 1000
    pd.testing.assert_frame_equal(saved, results_table(operations))


def test_graph_shows_neighbours_and_scheme():
    from trace.graph import build_graph, draw, list_schemes, neighbours
    data = table([("01 10:00", "A", "B", 300000), ("01 10:20", "B", "C", 290000), ("01 10:50", "C", "D", 280000),
                  ("09 10:50", "A", "E", 1000)])
    graph = build_graph(*score_all(data))
    assert set(neighbours(graph, "A", 1, False)[0]) == {"A", "B", "E"}
    assert set(neighbours(graph, "A", 2, False)[0]) == {"A", "B", "C", "E"}
    assert "E" not in neighbours(graph, "A", 2, True)[0]
    schemes = list_schemes(data)
    assert [s.kind for s in schemes] == ["Цепочка посредников"]
    assert draw(graph).layout.annotations


def test_new_fictional_data():
    """Схемы из make_demo.py находятся, а зарплата, покупки и сборы не тревожат."""
    from make_demo import make
    demo = make(seed=1)
    raw = demo.drop(columns=["case", "suspicious"]).to_csv(index=False).encode()
    ops = score_all(load_csv(raw).data)[0].set_index("transaction_id").risk_score
    high = demo["transaction_id"].map(ops) >= 70
    assert high[demo["suspicious"]].mean() >= 0.9
    assert high[~demo["suspicious"]].sum() <= 2


def test_big_purchase_in_busy_shop_is_not_high():
    rows = [(f"05 {8 + i // 4}:{i % 4 * 15:02}", f"P{i}", "SHOP", 4000) for i in range(20)]
    rows += [(f"0{i} 12:00", "BUYER", "FRIEND", 5000) for i in range(1, 5)] + [("05 15:00", "BUYER", "SHOP", 900000)]
    ops, _, _ = scores(rows)
    assert (ops < 70).all()
