"""Шаг 3. Складываем баллы правил в оценку от 0 до 100 и собираем причины."""
import pandas as pd

from .rules import RULE_NAMES, run_rules

HIGH, MEDIUM = 70, 40
NO_REASON = "Необычных признаков не найдено"


def level(score: int) -> str:
    return "высокий" if score >= HIGH else "средний" if score >= MEDIUM else "низкий"


def _combine(items: list[tuple]) -> tuple[int, list[str], list[str]]:
    """items: (правило, баллы, причина). Каждое правило считаем один раз."""
    best: dict[str, tuple] = {}
    for rule, points, reason in items:
        if points > 0 and (rule not in best or points > best[rule][0]):
            best[rule] = (points, reason)
    ranked = sorted(best.items(), key=lambda item: -item[1][0])
    score = min(100, sum(points for points, _ in best.values()))
    return score, [reason for _, (_, reason) in ranked[:3]] or [NO_REASON], [RULE_NAMES[r] for r, _ in ranked]


def score_all(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Возвращает две таблицы: операции и счета, обе отсортированы по риску."""
    by_operation: dict[str, list] = {}
    by_account: dict[str, list] = {}
    rows = {row.transaction_id: row for row in df.itertuples()}
    for s in run_rules(df):
        row = rows[s.transaction_id]
        by_operation.setdefault(s.transaction_id, []).append((s.rule, s.points, s.reason))
        by_account.setdefault(row.sender_account, []).append((s.rule, s.sender_points, s.sender_reason or s.reason))
        by_account.setdefault(row.receiver_account, []).append((s.rule, s.receiver_points, s.receiver_reason or s.reason))

    def table(keys, source):
        records = []
        for key in keys:
            score, reasons, rules = _combine(source.get(key, []))
            records.append((key, score, level(score), reasons, rules))
        return records

    fields = ["risk_score", "level", "reasons", "rules"]
    operations = df.merge(
        pd.DataFrame(table(df["transaction_id"], by_operation), columns=["transaction_id", *fields]),
        on="transaction_id",
    ).sort_values(["risk_score", "amount"], ascending=False, ignore_index=True)

    names = sorted(set(df["sender_account"]) | set(df["receiver_account"]))
    accounts = pd.DataFrame(table(names, by_account), columns=["account", *fields])
    accounts["sent"] = accounts["account"].map(df.groupby("sender_account")["amount"].sum()).fillna(0)
    accounts["received"] = accounts["account"].map(df.groupby("receiver_account")["amount"].sum()).fillna(0)
    accounts = accounts.sort_values(["risk_score", "received"], ascending=False, ignore_index=True)
    return operations, accounts


def results_table(operations: pd.DataFrame) -> pd.DataFrame:
    """Две колонки для results.csv. Приложение и скрипт берут их отсюда."""
    return operations[["transaction_id", "risk_score"]].sort_values("transaction_id", ignore_index=True)
