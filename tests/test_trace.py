from pathlib import Path

import pytest

from trace_lite.loader import load_csv
from trace_lite.trace import Tracer

DATA = Path(__file__).parent.parent / "data/transactions.csv"


@pytest.fixture(scope="module")
def tracer():
    return Tracer(load_csv(DATA.read_bytes())[0])


@pytest.mark.parametrize("tx_id", ["T000433", "T000437", "T000438"])
def test_chain_from_any_step(tracer, tx_id):
    path = tracer.trace(tx_id)
    assert path.tx_ids == ["T000433", "T000435", "T000437", "T000438"]
    assert path.sources == ["ACC0214"] and list(path.receivers) == ["ACC0060"]
    assert path.middle == ["ACC0127", "ACC0108", "ACC0216"]


@pytest.mark.parametrize("tx_id", ["T000803", "T000805", "T000810"])
def test_split_parts_meet_at_one_receiver(tracer, tx_id):
    path = tracer.trace(tx_id)
    assert path.sources == ["ACC0217"]
    assert path.receivers == {"ACC0137": 300700 + 260000 + 286200}


def test_ring_returns_to_sender(tracer):
    path = tracer.trace("T000758")
    assert path.returned and list(path.receivers) == ["ACC0188"]


def test_many_senders(tracer):
    path = tracer.trace("T000319")
    assert len(path.sources) == 11 and path.middle == ["ACC0126"]
    assert list(path.receivers) == ["ACC0105"]


def test_purchase_stops_at_shop(tracer):
    assert tracer.trace("T000277").tx_ids == ["T000277"]
