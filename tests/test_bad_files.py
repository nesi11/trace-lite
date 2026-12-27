"""Пробуем сломать загрузку: плохой файл даёт понятное сообщение, хороший читается верно."""
from pathlib import Path

import pandas as pd
import pytest

from trace_lite.loader import REQUIRED, DataError, load_csv

ROOT = Path(__file__).parent.parent
DEMO = (ROOT / "data/transactions.csv").read_text(encoding="utf-8")
HEADER = ",".join(REQUIRED)
GOOD = "T1,2026-01-01 10:00:00,A,B,100,web,Актобе,5"


def file(*rows):
    return "\n".join([HEADER, *rows]).encode()


@pytest.mark.parametrize("content, message", [
    (b"", "пустой"),
    (HEADER.encode(), "ни одной корректной"),
    (b"PK\x03\x04 xlsx", "Excel"),
    (b"\x89PNG\x00\x01\x02" * 50, "не текстовый"),
    ("Привет, это не таблица".encode(), "не таблица с транзакциями"),
    ((HEADER + ",amount\n" + GOOD + ",7").encode(), "дважды"),
    (file(GOOD, GOOD.replace("T1,", 'T2,"')), "кавычка"),
    (file(GOOD.replace(" 10:00:00", "")), "нет времени"),
    (file(GOOD.replace("2026-01-01", "01/02/2026")), "непонятная дата"),
    (file(GOOD.replace("T1", "Я" * 101)), "длиннее"),
])
def test_clear_message(content, message):
    with pytest.raises(DataError, match=message):
        load_csv(content)


@pytest.mark.parametrize("content", [
    DEMO.replace(",", ";").encode(), DEMO.replace(",", "\t").encode(), DEMO.encode("cp1251"),
    DEMO.encode("utf-16"), b"\xef\xbb\xbf" + DEMO.replace("\n", "\r\n").encode(),
])
def test_same_data_in_other_formats(content):
    expected, _ = load_csv(DEMO.encode())
    actual, warnings = load_csv(content)
    pd.testing.assert_frame_equal(actual, expected)
    assert not warnings


def test_russian_date_is_not_american():
    """11.01.2026 - это 11 января, а не 1 ноября."""
    data, _ = load_csv(file(GOOD.replace("2026-01-01", "11.01.2026")))
    assert data["timestamp"][0] == pd.Timestamp("2026-01-11 10:00:00")


@pytest.mark.parametrize("text, amount", [
    ("1 000", 1000), ("1\u00a0000 ₸", 1000), ('"1000,50"', 1000.5), ('"12,000.50"', 12000.5)])
def test_amount_formats(text, amount):
    assert load_csv(file(GOOD.replace(",100,", f",{text},")))[0]["amount"][0] == amount


@pytest.mark.parametrize("text", ["-5", "0", "inf", "nan", "1e300", "сто", '"1,000"', ""])
def test_wrong_amount_is_skipped_with_warning(text):
    data, warnings = load_csv(file(GOOD, GOOD.replace("T1", "T2").replace(",100,", f",{text},")))
    assert len(data) == 1 and "сумма: 1" in warnings[0]


def test_extra_fields_skip_only_that_row():
    data, warnings = load_csv(file(GOOD, GOOD.replace("T1", "T2") + ",1,2", GOOD.replace("T1", "T3")))
    assert list(data["transaction_id"]) == ["T1", "T3"] and "лишние поля" in warnings[0]
