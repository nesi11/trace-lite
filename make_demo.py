"""Создаёт data/demo.csv: новые вымышленные операции, где правильный ответ известен.

Нужен, чтобы проверить правила не на файле организаторов. Схемы и обычная жизнь
сделаны нами, поэтому результат на этом файле не говорит о точности на данных жюри.
"""
import random
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parent
CITIES = ["Актобе", "Астана", "Алматы", "Шымкент", "Караганда"]
START = datetime(2026, 9, 1)


def make(seed: int = 1, people: int = 150, usual: int = 800) -> pd.DataFrame:
    """Последняя колонка case: что это на самом деле. suspicious: стоит проверить или нет."""
    rnd = random.Random(seed)
    names = [f"DEMO{i:04}" for i in range(1, people + 1)]
    shops = [f"SHOP{i:02}" for i in range(1, 9)]
    home = {n: rnd.choice(CITIES) for n in names}
    age = {n: rnd.randint(60, 2500) for n in names}
    level = {n: rnd.choice([4000, 8000, 15000, 25000]) for n in names}
    rows, fresh = [], iter(range(1, 1000))

    def add(when, sender, receiver, amount, case, bad, channel="mobile", city=None):
        rows.append((when, sender, receiver, int(amount), channel, city or home.get(sender, "Астана"),
                     age.get(sender, rnd.randint(3, 25)), case, bad))

    def day(low=8, high=22):
        return START + timedelta(days=rnd.randint(3, 27), hours=rnd.randint(low, high - 1), minutes=rnd.randint(0, 59))

    def new():
        return f"NEW{next(fresh):03}"

    def minutes(low, high):
        return timedelta(minutes=rnd.randint(low, high))

    # Обычная жизнь
    for _ in range(usual):
        sender = rnd.choice(names)
        receiver = rnd.choice(shops) if rnd.random() < 0.4 else rnd.choice([n for n in names if n != sender])
        add(START + timedelta(minutes=rnd.randint(0, 30 * 1440)), sender, receiver,
            max(500, rnd.lognormvariate(0, 0.6) * level[sender]), "обычная", False, rnd.choice(["mobile", "card", "web"]))
    for _ in range(2):  # зарплата
        firm, when = rnd.choice(names), day(9, 12)
        for worker in rnd.sample([n for n in names if n != firm], 14):
            when += minutes(1, 5)
            add(when, firm, worker, rnd.randint(150, 400) * 1000, "зарплата", False, "web")
    friend, when = rnd.choice(names), day(9, 12)  # сбор на подарок
    for giver in rnd.sample([n for n in names if n != friend], 10):
        when += minutes(5, 90)
        add(when, giver, friend, 5000, "сбор на подарок", False)
    for _ in range(3):  # крупная покупка
        add(day(), rnd.choice(names), rnd.choice(shops), rnd.randint(600, 3000) * 1000, "покупка", False, "web")
    for _ in range(4):  # вернули долг: туда и обратно между двумя людьми
        a, b = rnd.sample(names, 2)
        when, amount = day(), rnd.randint(20, 60) * 1000
        add(when, a, b, amount, "вернули долг", False)
        add(when + timedelta(days=2), b, a, amount, "вернули долг", False)

    # Схемы
    for _ in range(3):
        accounts, when, amount = [rnd.choice(names)] + [new() for _ in range(rnd.randint(3, 5))], day(), rnd.randint(200, 900) * 1000
        for a, b in zip(accounts, accounts[1:]):
            add(when, a, b, amount, "цепочка", True)
            when, amount = when + minutes(10, 55), amount * rnd.uniform(0.93, 0.99)
    for _ in range(2):
        accounts, when, amount = rnd.sample(names, rnd.randint(3, 5)), day(), rnd.randint(120, 400) * 1000
        for a, b in zip(accounts, accounts[1:] + accounts[:1]):
            add(when, a, b, amount, "круг", True)
            when, amount = when + minutes(60, 600), amount * rnd.uniform(0.96, 1)
    source, splitter, target, when = rnd.choice(names), new(), new(), day()
    parts = [rnd.randint(150, 350) * 1000 for _ in range(3)]
    add(when, source, splitter, sum(parts) * 1.03, "разделили и собрали", True)
    for part in parts:
        middle = new()
        add(when + minutes(10, 40), splitter, middle, part, "разделили и собрали", True)
        add(when + minutes(60, 180), middle, target, part * 0.97, "разделили и собрали", True)
    collector, when, total = new(), day(), 0
    for giver in rnd.sample(names, 12):
        amount = rnd.randint(12, 45) * 1000
        total, when = total + amount, when + minutes(10, 150)
        add(when, giver, collector, amount, "сборщик", True)
    add(when + minutes(30, 300), collector, new(), total * 0.95, "сборщик", True)
    for limit in (50_000, 200_000):
        (a, b), when = rnd.sample(names, 2), day(9, 14)
        for _ in range(5):
            when += minutes(15, 70)
            add(when, a, b, limit - rnd.randint(1, 10) * 100, "чуть ниже порога", True)
    victim, when = rnd.choice(names), day().replace(hour=2)
    for other in rnd.sample([n for n in names if n != victim], 5):
        when += minutes(1, 5)
        add(when, victim, other, rnd.randint(20, 120) * 1000, "ночная серия", True)
    for _ in range(3):
        who, when = rnd.choice(names), day()
        far = rnd.choice([c for c in CITIES if c != home[who]])
        add(when, who, rnd.choice(shops), 5000, "карта дома", False, "card")
        add(when + minutes(10, 45), who, rnd.choice(shops), rnd.randint(12, 40) * 1000, "карта в двух городах", True, "card", far)
    for _ in range(3):
        a, b = rnd.sample(names, 2)
        add(day(), a, b, level[a] * rnd.randint(20, 50), "необычная сумма", True)

    df = pd.DataFrame(rows, columns=["timestamp", "sender_account", "receiver_account", "amount", "channel",
                                     "city", "sender_account_age_days", "case", "suspicious"])
    df = df.sort_values("timestamp", ignore_index=True)
    df.insert(0, "transaction_id", [f"D{i:06}" for i in range(1, len(df) + 1)])
    return df


if __name__ == "__main__":
    demo = make()
    demo.drop(columns=["case", "suspicious"]).to_csv(ROOT / "data" / "demo.csv", index=False)
    print(f"data/demo.csv: {len(demo)} операций")
