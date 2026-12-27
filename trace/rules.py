"""Шаг 2. Правила риска.

Каждое правило смотрит на таблицу и возвращает сигналы. Сигнал говорит:
какая операция, сколько баллов, почему, и сколько баллов получают оба счёта.
Баллы операции и счетов разные. Красными становятся счета, через которые схема
работает: посредники, участники круга, сборщики. Начало и конец цепочки и счета
с одной странной операцией получают средний риск: саму операцию видно в списке.
"""
from dataclasses import dataclass

import pandas as pd

# --- Настройки. Все пороги собраны здесь, чтобы их можно было объяснить и менять. ---
CHAIN_STEP_MIN = 60          # посредник пересылает деньги не позже чем через час
CHAIN_MIN_TRANSFERS = 3      # цепочка: минимум три перевода, то есть два посредника
KEEP_SHARE = 0.85            # дальше ушло не меньше 85% суммы (остальное похоже на комиссию)
SCHEME_MIN_AMOUNT = 50_000   # мелкие совпадения схемой не считаем
CIRCLE_HOURS = 72            # деньги вернулись за три дня
SPLIT_HOURS = 24             # разделили и собрали за сутки
COLLECT_SENDERS = 8          # столько разных людей прислали деньги на один счёт
COLLECT_HOURS = 48
ROUND_LIMITS = (50_000, 100_000, 200_000, 500_000, 1_000_000)
NEAR_LIMIT = 0.03            # не больше 3% ниже круглой суммы
SERIES_COUNT = 3             # три таких перевода за сутки уже серия
NIGHT_END_HOUR = 5           # ночь: с 00:00 до 04:59
BURST_RECEIVERS = 4          # четыре разных получателя за полчаса
BURST_MIN = 30
CARD_CITY_MIN = 60           # карта в двух городах меньше чем за час
UNUSUAL_TIMES = 8            # во столько раз больше обычной суммы счёта
VERY_UNUSUAL_TIMES = 15
UNUSUAL_MIN_AMOUNT = 100_000
POPULAR_SENDERS = 15         # получатель, которому платят многие, похож на магазин
YOUNG_DAYS = 30


@dataclass(frozen=True)
class Signal:
    transaction_id: str
    rule: str
    points: int
    reason: str
    sender_points: int = 0
    receiver_points: int = 0
    # Причины для счетов. Если пусто, берём причину операции.
    sender_reason: str = ""
    receiver_reason: str = ""


RULE_NAMES = {
    "chain": "Цепочка посредников",
    "transit": "Транзитный счёт",
    "circle": "Деньги вернулись по кругу (наш признак)",
    "split": "Разделили и собрали (наш признак)",
    "card_cities": "Карта в двух городах (наш признак)",
    "collector": "Счёт-сборщик",
    "fan_in": "Много отправителей",
    "near_limit": "Чуть ниже круглой суммы",
    "night_burst": "Ночная серия переводов",
    "burst": "Много переводов подряд",
    "night": "Ночная операция",
    "unusual": "Необычная сумма",
    "new_receiver": "Крупно и новому получателю",
    "young": "Молодой счёт",
}


def money(value: float) -> str:
    return f"{value:,.0f}".replace(",", " ") + " ₸"


def plural(number: int, one: str, few: str, many: str) -> str:
    """1 раз, 2 раза, 5 раз."""
    if number % 10 == 1 and number % 100 != 11:
        word = one
    elif number % 10 in (2, 3, 4) and number % 100 not in (12, 13, 14):
        word = few
    else:
        word = many
    return f"{number} {word}"


def _span(delta: pd.Timedelta) -> str:
    minutes = max(1, round(delta.total_seconds() / 60))
    return f"{minutes} мин" if minutes < 90 else f"{minutes / 60:.0f} ч"


def _outgoing(df: pd.DataFrame) -> dict[str, list]:
    result: dict[str, list] = {}
    for row in df.itertuples():
        result.setdefault(row.sender_account, []).append(row)
    return result


def _continues(first, second, max_gap: pd.Timedelta) -> bool:
    """Вторая операция похожа на пересылку тех же денег."""
    return (
        first.timestamp < second.timestamp <= first.timestamp + max_gap
        and KEEP_SHARE * first.amount <= second.amount <= first.amount
    )


def find_chains(df: pd.DataFrame) -> list[list]:
    """Самые длинные цепочки A -> B -> C, где деньги почти сразу уходят дальше."""
    out = _outgoing(df)
    gap = pd.Timedelta(minutes=CHAIN_STEP_MIN)
    found = []

    def walk(path):
        seen = {path[0].sender_account} | {row.receiver_account for row in path}
        steps = [
            row for row in out.get(path[-1].receiver_account, [])
            if row.receiver_account not in seen and _continues(path[-1], row, gap)
        ]
        for row in steps:
            walk(path + [row])
        if not steps and len(path) >= 2:
            found.append(path)

    for row in df[df["amount"] >= SCHEME_MIN_AMOUNT].itertuples():
        walk([row])
    # Убираем хвосты: B -> C -> D уже входит в A -> B -> C -> D.
    found.sort(key=len, reverse=True)
    result, sets = [], []
    for path in found:
        ids = {row.transaction_id for row in path}
        if not any(ids <= other for other in sets):
            result.append(path)
            sets.append(ids)
    return result


def find_circles(df: pd.DataFrame) -> list[list]:
    """Деньги прошли минимум три счёта и вернулись к первому."""
    out = _outgoing(df)
    limit = pd.Timedelta(hours=CIRCLE_HOURS)
    found = []

    def walk(path):
        start = path[0]
        for row in out.get(path[-1].receiver_account, []):
            if row.timestamp > start.timestamp + limit or not _continues(path[-1], row, limit):
                continue
            if row.receiver_account == start.sender_account:
                if len(path) >= 2:
                    found.append(path + [row])
            elif len(path) < 5 and row.receiver_account not in {p.receiver_account for p in path}:
                walk(path + [row])

    for row in df[df["amount"] >= SCHEME_MIN_AMOUNT].itertuples():
        walk([row])
    return found


def find_splits(df: pd.DataFrame) -> list[dict]:
    """Один счёт раздал деньги нескольким, а они сошлись на одном получателе."""
    out = _outgoing(df)
    limit = pd.Timedelta(hours=SPLIT_HOURS)
    routes: dict[tuple, list] = {}
    for first in df[df["amount"] >= SCHEME_MIN_AMOUNT].itertuples():
        for second in out.get(first.receiver_account, []):
            if second.receiver_account != first.sender_account and _continues(first, second, limit):
                routes.setdefault((first.sender_account, second.receiver_account), []).append((first, second))
    found = []
    for (source, target), pairs in routes.items():
        start = pairs[0][0].timestamp
        pairs = [p for p in pairs if p[1].timestamp <= start + limit]
        if len({first.receiver_account for first, _ in pairs}) < 2:
            continue
        rows = {row.transaction_id: row for pair in pairs for row in pair}
        sent = sum(row.amount for row in rows.values() if row.sender_account == source)
        # Откуда пришли деньги, которые потом разделили.
        for row in df[df["receiver_account"] == source].itertuples():
            if start - limit <= row.timestamp < start and KEEP_SHARE * row.amount <= sent <= row.amount:
                rows[row.transaction_id] = row
        found.append({
            "source": source, "target": target,
            "middle": sorted({first.receiver_account for first, _ in pairs}),
            "rows": sorted(rows.values(), key=lambda row: row.timestamp),
        })
    return found


def rule_chain(df):
    signals = []
    for path in find_chains(df):
        accounts = [path[0].sender_account] + [row.receiver_account for row in path]
        route = " → ".join(accounts)
        if len(path) < CHAIN_MIN_TRANSFERS:
            for row in path:
                wait = _span(path[1].timestamp - path[0].timestamp)
                signals.append(Signal(
                    row.transaction_id, "transit", 30,
                    f"Деньги пришли на {accounts[1]} и почти полностью ушли дальше через {wait}",
                    sender_points=30 if row is path[1] else 0,
                    receiver_points=30 if row is path[0] else 0,
                ))
            continue
        total = _span(path[-1].timestamp - path[0].timestamp)
        for number, row in enumerate(path, 1):
            first, last = number == 1, number == len(path)
            middle = f"Счёт-посредник: деньги пришли и быстро ушли дальше, цепочка {route}"
            signals.append(Signal(
                row.transaction_id, "chain", 80,
                f"Перевод {number} из {len(path)} в цепочке посредников {route}, всего за {total}",
                sender_points=15 if first else 80,
                receiver_points=55 if last else 80,
                sender_reason=f"Отсюда началась цепочка {route}. Владелец может быть и пострадавшим" if first else middle,
                receiver_reason=f"Сюда пришли деньги в конце цепочки {route}" if last else middle,
            ))
    return signals


def rule_circle(df):
    signals = []
    for path in find_circles(df):
        accounts = [row.sender_account for row in path]
        route = " → ".join(accounts + accounts[:1])
        share = path[-1].amount / path[0].amount
        reason = f"Деньги прошли по кругу {route}: вернулось {share:.0%} суммы"
        signals += [Signal(row.transaction_id, "circle", 80, reason, 80, 80) for row in path]
    return signals


def rule_split(df):
    signals = []
    for scheme in find_splits(df):
        reason = (f"{scheme['source']} разделил деньги между счетами {', '.join(scheme['middle'])}, "
                  f"и они снова сошлись на {scheme['target']}")
        for row in scheme["rows"]:
            incoming = row.receiver_account == scheme["source"]
            signals.append(Signal(
                row.transaction_id, "split", 80, reason, 15 if incoming else 80, 80,
                sender_reason=f"Отсюда пришли деньги, которые затем разделили. {reason}" if incoming else "",
            ))
    return signals


def rule_collector(df):
    """Много отправителей на один счёт. Опасно, если собранное сразу ушло дальше."""
    signals = []
    window = pd.Timedelta(hours=COLLECT_HOURS)
    out = _outgoing(df)
    for account, group in df.groupby("receiver_account"):
        rows = list(group.itertuples())
        best = []
        for row in rows:
            part = [r for r in rows if row.timestamp <= r.timestamp <= row.timestamp + window]
            if len({r.sender_account for r in part}) > len({r.sender_account for r in best}):
                best = part
        people = len({r.sender_account for r in best})
        if people < COLLECT_SENDERS:
            continue
        collected = sum(r.amount for r in best)
        end = best[-1].timestamp
        sent = [r for r in out.get(account, [])
                if end < r.timestamp <= end + window and r.amount >= SCHEME_MIN_AMOUNT]
        gone = sum(r.amount for r in sent)
        if sent and gone >= KEEP_SHARE * collected and gone <= 1.1 * collected:
            text = f"На {account} прислали деньги {plural(people, 'отправитель', 'отправителя', 'отправителей')}, затем {gone / collected:.0%} ушло дальше"
            signals += [Signal(r.transaction_id, "collector", 70, text, 5, 85,
                               sender_reason=f"Отправил деньги на счёт-сборщик {account}") for r in best]
            signals += [Signal(r.transaction_id, "collector", 85, text, 85, 55,
                               receiver_reason=f"Получил деньги, собранные на {account}") for r in sent]
        elif group["sender_account"].nunique() < POPULAR_SENDERS:  # магазину и должны платить многие
            text = f"На {account} за двое суток прислали деньги {plural(people, 'отправитель', 'отправителя', 'отправителей')}, дальше они не ушли"
            signals += [Signal(r.transaction_id, "fan_in", 20, text, 0, 25) for r in best]
    return signals


def rule_near_limit(df):
    signals = []

    def limit_for(amount):
        return next((x for x in ROUND_LIMITS if x * (1 - NEAR_LIMIT) <= amount < x), None)

    near = df.assign(limit=df["amount"].map(limit_for)).dropna(subset=["limit"])
    day = pd.Timedelta(hours=24)
    for (sender, receiver, limit), group in near.groupby(["sender_account", "receiver_account", "limit"]):
        for row in group.itertuples():
            close = group[(group["timestamp"] - row.timestamp).abs() <= day]
            if len(close) >= SERIES_COUNT:
                text = f"{plural(len(close), 'перевод', 'перевода', 'переводов')} за сутки чуть ниже {money(limit)} одному получателю, всего {money(close['amount'].sum())}"
                signals.append(Signal(row.transaction_id, "near_limit", 75, text, 75, 50))
            else:
                signals.append(Signal(row.transaction_id, "near_limit", 10,
                                      f"Сумма {money(row.amount)} чуть ниже {money(limit)}", 10, 0))
    return signals


def rule_burst(df):
    """Много получателей подряд. Ночью это тревожно, днём похоже на зарплату."""
    signals = []
    window = pd.Timedelta(minutes=BURST_MIN)
    for sender, group in df.groupby("sender_account"):
        rows = list(group.itertuples())
        members, night_members = {}, {}
        for row in rows:
            part = [r for r in rows if row.timestamp <= r.timestamp <= row.timestamp + window]
            if len({r.receiver_account for r in part}) >= BURST_RECEIVERS:
                is_night = all(r.timestamp.hour < NIGHT_END_HOUR for r in part)
                target = night_members if is_night else members
                target.update({r.transaction_id: r for r in part})
        if night_members:
            first = min(night_members.values(), key=lambda r: r.timestamp)
            text = f"Ночью с {first.timestamp:%H:%M} {sender} подряд отправил {plural(len(night_members), 'перевод', 'перевода', 'переводов')} разным получателям"
            signals += [Signal(i, "night_burst", 75, text, 75, 10,
                               receiver_reason=f"Получил один из ночных переводов подряд от {sender}") for i in night_members]
        day = [i for i in members if i not in night_members]
        if day:
            text = f"{plural(len(day), 'перевод', 'перевода', 'переводов')} разным людям подряд днём. Похоже на зарплату, но можно уточнить"
            signals += [Signal(i, "burst", 25, text, 25, 0) for i in day]
        for row in rows:
            if row.timestamp.hour < NIGHT_END_HOUR and row.transaction_id not in night_members:
                signals.append(Signal(row.transaction_id, "night", 10, f"Операция ночью, в {row.timestamp:%H:%M}", 5, 0))
    return signals


def rule_card_cities(df):
    """Одной картой нельзя платить в двух городах почти одновременно.

    Обычно почти все операции счёта идут из одного города, поэтому такая пара заметна.
    Сам город баллов не даёт. Одна невозможная поездка даёт только 45 баллов,
    а выше 70 операция поднимается, если ещё и сумма резко выросла.
    """
    signals = []
    cards = df[(df["channel"] == "card") & (df["city"] != "не указано")]
    for _, group in cards.groupby("sender_account"):
        rows = list(group.itertuples())
        for first, second in zip(rows, rows[1:]):
            wait = second.timestamp - first.timestamp
            if first.city == second.city or wait > pd.Timedelta(minutes=CARD_CITY_MIN):
                continue
            text = f"Картой платили в двух городах, {first.city} и {second.city}, с разницей {_span(wait)}"
            signals.append(Signal(first.transaction_id, "card_cities", 35, text))
            grew = second.amount >= 2 * first.amount
            if grew:
                text += f", и вторая сумма больше в {second.amount / first.amount:.1f} раза"
            signals.append(Signal(second.transaction_id, "card_cities", 75 if grew else 45, text, 45, 0))
    return signals


def rule_unusual(df):
    """Сумма намного больше обычной для этого счёта."""
    signals = []
    typical = df["amount"].median()
    popularity = df.groupby("receiver_account")["sender_account"].nunique()
    for _, group in df.groupby("sender_account"):
        if len(group) < 3:
            # Истории мало, поэтому сравниваем со всем файлом и даём только средний риск.
            for row in group[group["amount"] >= VERY_UNUSUAL_TIMES * typical].itertuples():
                if row.amount >= UNUSUAL_MIN_AMOUNT:
                    text = (f"Сумма {money(row.amount)} намного больше обычной для файла ({money(typical)}), "
                            "а истории у счёта почти нет")
                    signals.append(Signal(row.transaction_id, "unusual", 40, text, 40, 10))
            continue
        for row in group[group["amount"] >= UNUSUAL_MIN_AMOUNT].itertuples():
            others = group[group["transaction_id"] != row.transaction_id]
            times = row.amount / others["amount"].median()
            if times < UNUSUAL_TIMES:
                continue
            points = 50 if times >= VERY_UNUSUAL_TIMES else 40
            text = f"Сумма {money(row.amount)} в {plural(round(times), 'раз', 'раза', 'раз')} больше обычной для этого счёта"
            signals.append(Signal(row.transaction_id, "unusual", points, text, points - 15, 10))
            known = (others[others["timestamp"] < row.timestamp]["receiver_account"] == row.receiver_account).any()
            if not known and popularity[row.receiver_account] < POPULAR_SENDERS:
                signals.append(Signal(row.transaction_id, "new_receiver", 20,
                                      f"Раньше этот счёт не переводил деньги на {row.receiver_account}", 10, 0))
    return signals


ALL_RULES = [rule_chain, rule_circle, rule_split, rule_collector,
             rule_near_limit, rule_burst, rule_card_cities, rule_unusual]


def run_rules(df: pd.DataFrame) -> list[Signal]:
    signals = [signal for rule in ALL_RULES for signal in rule(df)]
    # Молодой счёт только усиливает другие признаки и сам по себе баллов не даёт.
    flagged = {s.transaction_id for s in signals if s.points >= 30}
    young = df[(df["sender_account_age_days"] < YOUNG_DAYS) & df["transaction_id"].isin(flagged)]
    signals += [Signal(r.transaction_id, "young", 10,
                       f"Счёту отправителя всего {int(r.sender_account_age_days)} дн.", 10, 0)
                for r in young.itertuples()]
    return signals
