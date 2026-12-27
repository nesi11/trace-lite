"""Дела: операции одной схемы собираем вместе, чтобы аналитик разбирал их как одну историю."""
from dataclasses import dataclass

import pandas as pd

from .rules import duration, money, plural
from .scoring import Analysis

STATUSES = ["Новое", "В работе", "Закрыто"]


@dataclass
class Case:
    key: str
    kind: str
    risk: int
    amount: float
    accounts: list[str]
    tx_ids: list[str]
    start: pd.Timestamp
    end: pd.Timestamp
    story: str
    scheme_index: int | None  # номер схемы на графе, у одиночной операции его нет


def _story(kind: str, rows: pd.DataFrame, accounts: list[str]) -> tuple[str, float]:
    """Что произошло, одним-двумя предложениями, и главная сумма дела."""
    first, last = rows.iloc[0], rows.iloc[-1]
    spent, total = duration(first.timestamp, last.timestamp), rows["amount"].sum()
    count = plural(len(rows), "перевод", "перевода", "переводов")
    if kind == "Цепочка посредников":
        middle = plural(len(rows) - 1, "счёт", "счёта", "счетов")
        return (f"{first.sender_account} отправил {money(first.amount)}. Деньги прошли через {middle} "
                f"и за {spent} дошли до {last.receiver_account}: {money(last.amount)}."), first.amount
    if kind == "Кольцо":
        return (f"{first.sender_account} отправил {money(first.amount)}, и за {spent} к нему вернулось "
                f"{money(last.amount)}. По пути деньги прошли через "
                f"{plural(len(rows) - 1, 'счёт', 'счёта', 'счетов')}."), first.amount
    if kind == "Разделили и собрали":
        collected = rows.loc[rows["receiver_account"] == accounts[-1], "amount"].sum()
        return (f"{first.sender_account} отправил {money(first.amount)}. Сумму разделили на части, и за {spent} "
                f"{money(collected)} снова собрались на {accounts[-1]}."), first.amount
    if kind == "Сбор и вывод":
        people = rows["sender_account"].nunique() - 1
        return (f"{plural(people, 'человек прислал', 'человека прислали', 'человек прислали')} деньги на "
                f"{last.sender_account}. Потом {money(last.amount)} ушли одним переводом "
                f"на {last.receiver_account}."), last.amount
    if kind == "Ночная серия":
        return (f"{first.sender_account} ночью за {spent} сделал {count} разным людям, "
                f"всего {money(total)}. Возможно, счётом управляет кто-то другой."), total
    return (f"{first.sender_account} сделал {count} на {first.receiver_account} за {spent}, всего {money(total)}. "
            "Каждая сумма чуть ниже круглого порога."), total


def build_cases(analysis: Analysis) -> list[Case]:
    """Одна схема - одно дело. Высокий риск вне схем становится отдельным делом."""
    by_id = analysis.transactions.set_index("transaction_id", drop=False)
    cases, used = [], set()
    for index, scheme in enumerate(analysis.schemes):
        rows = by_id.loc[scheme.tx_ids].sort_values("timestamp", kind="stable")
        story, amount = _story(scheme.kind, rows, scheme.accounts)
        used.update(scheme.tx_ids)
        cases.append(Case(
            f"{scheme.kind}-{rows.index[0]}", scheme.kind, int(rows["risk_score"].max()), amount,
            list(dict.fromkeys(scheme.accounts)), list(rows.index),
            rows["timestamp"].min(), rows["timestamp"].max(), story, index))
    for row in by_id[(by_id["risk_score"] >= 70) & ~by_id.index.isin(used)].itertuples(index=False):
        cases.append(Case(
            f"Операция-{row.transaction_id}", "Одна операция", row.risk_score, row.amount,
            [row.sender_account, row.receiver_account], [row.transaction_id], row.timestamp, row.timestamp,
            f"{row.sender_account} отправил {money(row.amount)} на {row.receiver_account}. {row.reasons[0]}.", None))
    return sorted(cases, key=lambda c: (-c.risk, -c.amount))
