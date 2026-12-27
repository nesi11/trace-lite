"""Правила риска. Каждое правило возвращает сигналы: баллы и причину простыми словами.

Сильный сигнал (strong) - найдена целая схема или сочетание признаков, он сам даёт 70+.
Слабые сигналы по отдельности встречаются и у честных людей, поэтому без сильного
сигнала оценка не поднимается выше WEAK_LIMIT (см. scoring.py).
"""
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import timedelta
from math import asin, cos, radians, sin, sqrt

import pandas as pd

# Пороги собраны здесь, чтобы их было легко менять и объяснять
BIG_AMOUNT = 100_000          # крупная сумма, тенге
SCHEME_MIN_AMOUNT = 50_000    # меньшие суммы в цепочках и кольцах не ищем
TRANSIT_MIN_AMOUNT = 20_000
TRANSIT_WINDOW = timedelta(minutes=60)
TRANSIT_SHARE = (0.80, 1.00)  # какая часть полученного ушла дальше
# Три перевода подряд случайно совпадают редко, поэтому в цепочке условия мягче, чем для одного транзита
CHAIN_WINDOW = timedelta(hours=3)
CHAIN_SHARE = (0.70, 1.00)
RING_WINDOW = timedelta(hours=72)
RING_MAX_LENGTH = 6
SPLIT_WINDOW = timedelta(hours=3)          # за столько сумму раздали, и за столько же каждую часть переслали
SPLIT_PART_SHARE = (0.75, 1.00)
FAN_IN_SENDERS = 5
GATHERING_SENDERS = 8
MIN_HISTORY = 2               # столько других операций нужно, чтобы знать обычную сумму
FAN_IN_WINDOW = timedelta(hours=36)
SERIES_LIMIT_SHARE = 0.95     # серия сумм от 95% порога, одиночная сумма от 98%
ROUND_LIMITS = (50_000, 100_000, 200_000, 500_000, 1_000_000)
NIGHT_END_HOUR = 6
YOUNG_ACCOUNT_DAYS = 30
UNUSUAL_RATIO = 10            # во сколько раз сумма больше обычной, чтобы считать её необычной
SHOP_SENDERS = 10             # столько разных плательщиков обычно у магазина
MAX_SPEED_KMH = 900           # быстрее пассажирского самолёта
CITIES = {                    # широта, долгота
    "Актобе": (50.28, 57.17), "Астана": (51.17, 71.43), "Алматы": (43.24, 76.89),
    "Караганда": (49.80, 73.10), "Атырау": (47.11, 51.92), "Шымкент": (42.32, 69.59),
    "Уральск": (51.23, 51.37),
}


@dataclass(frozen=True)
class Signal:
    rule: str
    points: int
    text: str
    strong: bool = False


@dataclass
class Scheme:
    """Найденная схема: её показываем в списке и на графе."""
    kind: str
    tx_ids: list[str]
    accounts: list[str]


@dataclass
class Findings:
    transactions: dict = field(default_factory=lambda: defaultdict(list))
    accounts: dict = field(default_factory=lambda: defaultdict(list))
    schemes: list = field(default_factory=list)


def money(value: float) -> str:
    return f"{value:,.0f}".replace(",", "\u00a0") + "\u00a0₸"  # неразрывный пробел


def duration(start, end) -> str:
    total = round((end - start).total_seconds() / 60)
    if total < 1:
        return "один момент"
    if total < 120:
        return f"{total} мин"
    if total < 48 * 60:
        return f"{total / 60:.0f} ч"
    return f"{total / 1440:.0f} дн."


def plural(number: int, one: str, few: str, many: str) -> str:
    """1 раз, 2 раза, 5 раз"""
    if number % 10 == 1 and number % 100 != 11:
        word = one
    elif number % 10 in (2, 3, 4) and number % 100 not in (12, 13, 14):
        word = few
    else:
        word = many
    return f"{number} {word}"


def times(ratio: float) -> str:
    return plural(round(ratio), "раз", "раза", "раз")


def minutes(delta) -> int:
    return max(1, round(delta.total_seconds() / 60))


def distance_km(first: str, second: str) -> float:
    lat1, lon1, lat2, lon2 = map(radians, (*CITIES[first], *CITIES[second]))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371 * asin(sqrt(h))


class Context:
    """Общие заготовки, чтобы правила не считали одно и то же."""

    def __init__(self, df: pd.DataFrame):
        self.rows = list(df.itertuples(index=False))
        self.sent, self.received = defaultdict(list), defaultdict(list)
        for row in self.rows:
            self.sent[row.sender_account].append(row)
            self.received[row.receiver_account].append(row)
        self.shops = {
            account for account, rows in self.received.items()
            if len({row.sender_account for row in rows}) >= SHOP_SENDERS
        }
        self.ratio = {}  # во сколько раз сумма больше обычной (медианы остальных операций)
        self.very_big = max(BIG_AMOUNT, df["amount"].quantile(0.98))
        for rows in self.sent.values():
            for row in rows:
                others = [r.amount for r in rows if r is not row]
                if len(others) >= MIN_HISTORY:
                    self.ratio[row.transaction_id] = row.amount / pd.Series(others).median()

    def sent_after(self, account, moment, window):
        return [r for r in self.sent[account] if moment < r.timestamp <= moment + window]


# ---------- Схемы из нескольких операций ----------

def find_transit(ctx: Context, out: Findings):
    """Один транзит: деньги пришли и почти полностью ушли дальше в течение часа."""
    in_chains = {i for scheme in out.schemes if scheme.kind == "Цепочка посредников" for i in scheme.tx_ids}
    for row, onward in _onward(ctx, TRANSIT_WINDOW, TRANSIT_SHARE).values():
        if row.transaction_id in in_chains:  # звенья цепочки уже получили баллы за то же самое
            continue
        signal = Signal("transit", 30, "Деньги пришли и почти полностью ушли дальше в течение часа")
        out.transactions[row.transaction_id].append(signal)
        out.transactions[onward.transaction_id].append(signal)
        out.accounts[onward.sender_account].append(
            Signal("transit", 30, _passed_on(row, onward)))


def _onward(ctx: Context, window, share) -> dict:
    """Для каждого перевода: куда получатель отправил эти деньги дальше."""
    found = {}
    for row in ctx.rows:
        if row.amount < TRANSIT_MIN_AMOUNT:
            continue
        low, high = (part * row.amount for part in share)
        for candidate in ctx.sent_after(row.receiver_account, row.timestamp, window):
            if low <= candidate.amount <= high and candidate.receiver_account != row.sender_account:
                found[row.transaction_id] = (row, candidate)
                break
    return found


def _passed_on(row, onward) -> str:
    return (f"Получил {money(row.amount)} и через {minutes(onward.timestamp - row.timestamp)}"
            f" мин отправил дальше {onward.amount / row.amount:.0%}")


def find_chains(ctx: Context, out: Findings):
    """Цепочка посредников: от трёх переводов, деньги каждый раз быстро уходят дальше."""
    onward = _onward(ctx, CHAIN_WINDOW, CHAIN_SHARE)
    has_previous = {candidate.transaction_id for _, candidate in onward.values()}
    in_rings = {i for scheme in out.schemes if scheme.kind == "Кольцо" for i in scheme.tx_ids}
    for first in ctx.rows:
        if (first.transaction_id in has_previous or first.transaction_id not in onward
                or first.amount < SCHEME_MIN_AMOUNT):
            continue
        chain = [first]
        while chain[-1].transaction_id in onward:
            chain.append(onward[chain[-1].transaction_id][1])
        # кольцо - тоже цепочка, но его уже нашло своё правило
        if len(chain) < 3 or in_rings.intersection(row.transaction_id for row in chain):
            continue
        for step, row in enumerate(chain, 1):
            out.transactions[row.transaction_id].append(Signal(
                "chain", 80, f"Звено {step} из {len(chain)} в цепочке посредников: "
                "деньги быстро передаются со счёта на счёт", True))
        for previous, row in zip(chain, chain[1:]):
            out.accounts[row.sender_account].append(
                Signal("transit", 80, _passed_on(previous, row), True))
        out.accounts[first.sender_account].append(Signal(
            "chain_start", 50, "С этого счёта началась цепочка: владелец может быть пострадавшим"))
        out.accounts[chain[-1].receiver_account].append(Signal(
            "chain_end", 75, "Последний получатель в цепочке посредников", True))
        out.schemes.append(Scheme(
            "Цепочка посредников", [r.transaction_id for r in chain],
            [first.sender_account] + [r.receiver_account for r in chain]))


def find_rings(ctx: Context, out: Findings):
    """Свой признак: деньги прошли по кругу и вернулись к отправителю."""
    used = set()

    def walk(path):
        start, last = path[0], path[-1]
        for row in ctx.sent_after(last.receiver_account, last.timestamp, RING_WINDOW):
            if (row.timestamp - start.timestamp > RING_WINDOW or row.transaction_id in used
                    or not 0.85 <= row.amount / last.amount <= 1.05):
                continue
            if row.receiver_account == start.sender_account:
                if len(path) >= 2:
                    return path + [row]
            elif len(path) + 1 < RING_MAX_LENGTH and row.receiver_account not in {
                    r.sender_account for r in path}:
                ring = walk(path + [row])
                if ring:
                    return ring
        return None

    for first in ctx.rows:
        if first.amount < SCHEME_MIN_AMOUNT or first.transaction_id in used:
            continue
        ring = walk([first])
        if not ring:
            continue
        accounts = [row.sender_account for row in ring]
        text = (f"Деньги прошли по кругу через {plural(len(accounts), 'счёт', 'счёта', 'счетов')} и вернулись к началу: "
                + " → ".join(accounts + accounts[:1]))
        for row in ring:
            used.add(row.transaction_id)
            out.transactions[row.transaction_id].append(Signal("ring", 80, text, True))
            out.accounts[row.sender_account].append(Signal("ring", 80, text, True))
        out.schemes.append(Scheme("Кольцо", [r.transaction_id for r in ring], accounts + accounts[:1]))


def find_split_and_collect(ctx: Context, out: Findings):
    """Свой признак: сумму разделили на части, а потом собрали на одном счёте."""
    for source in ctx.rows:
        if source.amount < BIG_AMOUNT:
            continue
        hub = source.receiver_account
        parts = ctx.sent_after(hub, source.timestamp, SPLIT_WINDOW)
        if not 0.7 <= sum(p.amount for p in parts) / source.amount <= 1.05:
            continue
        collectors = defaultdict(list)
        for part in parts:
            for row in ctx.sent_after(part.receiver_account, part.timestamp, SPLIT_WINDOW):
                if SPLIT_PART_SHARE[0] <= row.amount / part.amount <= SPLIT_PART_SHARE[1]:
                    collectors[row.receiver_account].append((part, row))
                    break
        for collector, pairs in collectors.items():
            middle = [part.receiver_account for part, _ in pairs]
            if len(set(middle)) < 2 or collector == hub:
                continue
            text = (f"{money(source.amount)} разделили на {plural(len(pairs), 'часть', 'части', 'частей')} через {hub} "
                    f"и снова собрали на {collector}")
            rows = [source] + [p for p, _ in pairs] + [r for _, r in pairs]
            for row in rows:
                out.transactions[row.transaction_id].append(Signal("split", 80, text, True))
            for account in [hub, *middle, collector]:
                out.accounts[account].append(Signal("split", 80, text, True))
            out.accounts[source.sender_account].append(Signal(
                "chain_start", 50, "Отсюда пришли деньги, которые потом разделили: "
                "владелец может быть пострадавшим"))
            out.schemes.append(Scheme("Разделили и собрали", [r.transaction_id for r in rows],
                                      [source.sender_account, hub, *middle, collector]))


def find_fan_in(ctx: Context, out: Findings):
    """Много людей прислали деньги на один счёт. Опаснее, если их сразу вывели."""
    for account, incoming in ctx.received.items():
        if account in ctx.shops and not ctx.sent[account]:
            continue
        for withdrawal in ctx.sent[account]:
            window = [r for r in incoming
                      if timedelta(0) < withdrawal.timestamp - r.timestamp <= FAN_IN_WINDOW]
            senders = {r.sender_account for r in window}
            total = sum(r.amount for r in window)
            if (len(senders) < FAN_IN_SENDERS or withdrawal.amount < BIG_AMOUNT
                    or not 0.7 <= withdrawal.amount / total <= 1.05):
                continue
            text = (f"{plural(len(senders), 'отправитель прислал', 'отправителя прислали', 'отправителей прислали')} "
                    f"{money(total)} на {account}, "
                    f"потом {withdrawal.amount / total:.0%} вывели одним переводом")
            rows = window + [withdrawal]
            for row in rows:
                out.transactions[row.transaction_id].append(Signal("fan_in", 75, text, True))
            out.accounts[account].append(Signal("fan_in", 80, text, True))
            out.accounts[withdrawal.receiver_account].append(Signal(
                "fan_in_end", 50, f"Получил деньги, собранные на {account} от многих людей"))
            out.schemes.append(Scheme("Сбор и вывод", [r.transaction_id for r in rows],
                                      [*sorted(senders), account, withdrawal.receiver_account]))
            break
        else:
            find_gathering(account, incoming, out)


def find_gathering(account, incoming, out: Findings):
    """Много входящих за сутки, но деньги не вывели: слабый признак, возможна складчина."""
    for first in incoming:
        day = [r for r in incoming if timedelta(0) <= r.timestamp - first.timestamp <= timedelta(hours=24)]
        people = len({r.sender_account for r in day})
        if people >= GATHERING_SENDERS:
            text = (f"За сутки {plural(people, 'человек', 'человека', 'человек')} перевели деньги на "
                    f"{account}. Деньги не вывели: возможно, общий сбор")
            for row in day:
                out.transactions[row.transaction_id].append(Signal("gathering", 25, text))
            out.accounts[account].append(Signal("gathering", 40, text))
            return


def find_series(ctx: Context, out: Findings):
    """Серия переводов разным людям: ночью - сильный признак, днём похоже на зарплату."""
    for account, rows in ctx.sent.items():
        night = [r for r in rows if r.timestamp.hour < NIGHT_END_HOUR]
        day = [r for r in rows if r.timestamp.hour >= NIGHT_END_HOUR]
        for group, window, minimum, is_night in (
            (night, timedelta(minutes=30), 4, True), (day, timedelta(minutes=60), 6, False),
        ):
            series = {}
            for first in group:
                near = [r for r in group if timedelta(0) <= r.timestamp - first.timestamp <= window]
                if len({r.receiver_account for r in near}) >= minimum:
                    series.update({r.transaction_id: r for r in near})
            if not series:
                continue
            if is_night:
                signal = Signal("night_series", 75, f"Серия из {plural(len(series), 'перевода', 'переводов', 'переводов')} разным "
                                f"получателям ночью, с {min(r.timestamp for r in series.values()):%H:%M}", True)
                out.schemes.append(Scheme("Ночная серия", list(series), [account] + [
                    r.receiver_account for r in series.values()]))
            else:
                signal = Signal("day_series", 25, f"Серия из {plural(len(series), 'перевода', 'переводов', 'переводов')} за короткое время. "
                                "Может быть выплатой зарплаты, проверьте назначение")
            for tx_id in series:
                out.transactions[tx_id].append(signal)
            out.accounts[account].append(signal)


def find_below_limit(ctx: Context, out: Findings):
    """Несколько сумм чуть ниже круглого порога одному получателю за сутки."""
    pairs = defaultdict(list)
    for row in ctx.rows:
        limit = next((x for x in ROUND_LIMITS if SERIES_LIMIT_SHARE * x <= row.amount < x), None)
        if limit:
            pairs[row.sender_account, row.receiver_account, limit].append(row)
    for (sender, receiver, limit), rows in pairs.items():
        series = {}
        for first in rows:
            near = [r for r in rows if timedelta(0) <= r.timestamp - first.timestamp <= timedelta(hours=24)]
            if len(near) >= 3:
                series.update({r.transaction_id: r for r in near})
        count = plural(len(series), "перевод", "перевода", "переводов")
        strong = Signal("below_limit", 75, f"Похоже на дробление: {count} чуть ниже {money(limit)} "
                        "одному получателю за сутки", True)
        weak = Signal("below_limit", 10, f"Сумма чуть ниже круглого порога {money(limit)}")
        for row in rows:
            if row.transaction_id in series:
                out.transactions[row.transaction_id].append(strong)
            elif row.amount >= 0.98 * limit:
                out.transactions[row.transaction_id].append(weak)
        if series:
            total = sum(r.amount for r in series.values())
            out.accounts[sender].append(strong)
            out.accounts[receiver].append(Signal(
                "below_limit_end", 50, f"Получил {money(total)} частями чуть ниже {money(limit)}"))
            out.schemes.append(Scheme("Дробление", list(series), [sender, receiver]))


# ---------- Признаки одной операции ----------

def find_impossible_travel(ctx: Context, out: Findings):
    """Свой признак: карта использована в двух городах быстрее, чем можно долететь.

    Город сам по себе высокий риск не даёт: нужна ещё сумма выше обычной.
    """
    for account, rows in ctx.sent.items():
        cards = [r for r in rows if r.channel in ("card", "atm") and r.city in CITIES]
        for previous, row in zip(cards, cards[1:]):
            km = distance_km(previous.city, row.city)
            hours = max((row.timestamp - previous.timestamp).total_seconds() / 3600, 1 / 60)
            if km < 100 or km / hours < MAX_SPEED_KMH:
                continue
            ratio = ctx.ratio.get(row.transaction_id, 0)
            text = (f"Карта: {previous.city}, а через {minutes(row.timestamp - previous.timestamp)} мин "
                    f"уже {row.city} ({km:.0f} км), доехать невозможно")
            growth = row.amount / previous.amount
            strong = ratio >= 2 or growth >= 2
            if ratio >= 2:
                text += f"; сумма в {ratio:.1f} раза выше обычной"
            elif strong:
                text += f"; сумма в {growth:.1f} раза больше прошлой оплаты"
            signal = Signal("travel", 75 if strong else 40, text, strong)
            out.transactions[row.transaction_id].append(signal)
            out.accounts[account].append(signal)


def find_single_signs(ctx: Context, out: Findings):
    """Необычная сумма, новый получатель, ночь, новый счёт."""
    known = set()
    for row in ctx.rows:
        signals = []
        pair = (row.sender_account, row.receiver_account)
        is_new = pair not in known
        known.add(pair)
        ratio = ctx.ratio.get(row.transaction_id, 0)
        is_shop = row.receiver_account in ctx.shops

        if ratio >= 5 and row.amount >= SCHEME_MIN_AMOUNT:
            text = f"Сумма в {times(ratio)} выше обычной для счёта"
            enough_history = len(ctx.sent[row.sender_account]) >= 4
            if ratio >= UNUSUAL_RATIO and row.amount >= BIG_AMOUNT and is_new and not is_shop and enough_history:
                signals.append(Signal("amount", 70, text + ", получатель новый", True))
            else:
                if is_shop:
                    text += ". Получатель похож на магазин: возможна крупная покупка"
                signals.append(Signal("amount", 50 if ratio >= UNUSUAL_RATIO else 30, text))
                if is_new:
                    signals.append(Signal("new_receiver", 5, "Новый получатель"))
        elif row.transaction_id not in ctx.ratio and row.amount >= ctx.very_big:
            signals.append(Signal("amount", 40, "Одна из самых крупных сумм в файле, "
                                  "а истории счёта мало для сравнения"))
        if row.timestamp.hour < NIGHT_END_HOUR:
            signals.append(Signal("night", 10, f"Перевод в {row.timestamp:%H:%M} ночи"))
        if row.sender_account_age_days < YOUNG_ACCOUNT_DAYS and row.amount >= BIG_AMOUNT:
            signals.append(Signal("young", 20, f"Счёту всего {row.sender_account_age_days:.0f} дн., "
                                  "а сумма крупная"))
        out.transactions[row.transaction_id].extend(signals)
        out.accounts[row.sender_account].extend(signals)


ALL_RULES = [
    find_rings, find_chains, find_transit, find_split_and_collect, find_fan_in, find_series,
    find_below_limit, find_impossible_travel, find_single_signs,
]


def run_rules(df: pd.DataFrame) -> Findings:
    ctx, findings = Context(df), Findings()
    for rule in ALL_RULES:
        rule(ctx, findings)
    return findings
