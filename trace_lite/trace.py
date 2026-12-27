"""Путь денег: от крупного перевода назад к источнику и вперёд к конечному получателю."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import timedelta

import pandas as pd

WINDOW = timedelta(hours=36)  # дольше деньги на счёте обычно уже не связать с этим переводом
MIN_PART = 0.20               # часть меньше 20% суммы считаем обычной тратой
MAX_SHARE = 1.05              # дальше не может уйти заметно больше, чем пришло


@dataclass
class Path:
    tx_ids: list[str]
    sources: list[str]              # откуда пришли деньги
    middle: list[str]               # через кого прошли
    receivers: dict[str, float]     # кто получил в конце и сколько
    returned: bool                  # деньги вернулись к источнику


class Tracer:
    def __init__(self, df: pd.DataFrame):
        self.rows = {row.transaction_id: row for row in df.itertuples(index=False)}
        self.sent, self.received = defaultdict(list), defaultdict(list)
        for row in self.rows.values():
            self.sent[row.sender_account].append(row)
            self.received[row.receiver_account].append(row)

    def _next(self, row):
        """Куда получатель отправил эти деньги. Одну сумму могли разделить на части."""
        found, total = [], 0
        for move in self.sent[row.receiver_account]:
            if (timedelta(0) < move.timestamp - row.timestamp <= WINDOW
                    and move.amount >= MIN_PART * row.amount
                    and total + move.amount <= MAX_SHARE * row.amount):
                found.append(move)
                total += move.amount
        return found

    def _previous(self, row):
        """Откуда у отправителя эти деньги: один крупный приход или много мелких."""
        earlier = [move for move in self.received[row.sender_account]
                   if timedelta(0) < row.timestamp - move.timestamp <= WINDOW]
        large = [move for move in earlier if row in self._next(move)]
        if large:
            return large
        total = sum(move.amount for move in earlier)
        many = len({move.sender_account for move in earlier}) >= 2
        return earlier if many and 0.7 <= row.amount / total <= MAX_SHARE else []

    def _walk(self, start, step):
        found, queue = {}, list(start)
        while queue:
            row = queue.pop()
            if row.transaction_id not in found:
                found[row.transaction_id] = row
                queue.extend(step(row))
        return found

    def trace(self, tx_id: str) -> Path:
        back = self._walk([self.rows[tx_id]], self._previous)
        moves = sorted(self._walk(back.values(), self._next).values(), key=lambda r: r.timestamp)
        senders = list(dict.fromkeys(r.sender_account for r in moves))

        # Конечный перевод - тот, после которого деньги дальше не пошли
        known = {r.transaction_id for r in moves}
        passed_on = {r.transaction_id for r in moves
                     if any(n.transaction_id in known for n in self._next(r))}
        received = {r.receiver_account for r in moves}
        first = moves[0].sender_account
        finals = defaultdict(float)
        for row in moves:
            forwarded = row.transaction_id in passed_on or any(
                later.sender_account == row.receiver_account and later.timestamp > row.timestamp
                for later in moves)
            if not forwarded:
                finals[row.receiver_account] += row.amount
        returned = first in finals
        sources = [a for a in senders if a not in received or (returned and a == first)]
        middle = [a for a in senders if a not in sources and a not in finals]
        return Path([r.transaction_id for r in moves], sources, middle, dict(finals), returned)
