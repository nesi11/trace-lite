"""Проверка на придуманных данных, где мы сами знаем, что подозрительно.

Параметры схем нарочно шире порогов из rules.py: например, часть серий короче, чем нужно правилу. Иначе система просто нашла бы всё, что сама и описала.
Это не точность на данных жюри, а проверка, что правила работают на новых данных.
"""
import random
from datetime import datetime, timedelta

import pandas as pd

from .rules import CITIES
from .scoring import analyze

START = datetime(2026, 3, 1)


class World:
    def __init__(self, seed: int):
        self.random = random.Random(seed)
        self.rows, self.labels, self.new_accounts = [], [], 0
        r = self.random
        self.people = {f"P{i:03}": {"usual": r.lognormvariate(9.2, 0.6), "city": r.choice(list(CITIES)),
                                    "age": r.randint(60, 2500)} for i in range(180)}
        self.shops = [f"S{i}" for i in range(8)]

    def person(self):
        return self.random.choice(list(self.people))

    def drop(self):
        """Новый подставной счёт."""
        self.new_accounts += 1
        name = f"N{self.new_accounts:03}"
        self.people[name] = {"usual": 9000, "city": self.random.choice(list(CITIES)),
                             "age": self.random.randint(3, 60)}
        return name

    def moment(self, first_hour=9, last_hour=21):
        return START + timedelta(days=self.random.randint(0, 27), hours=self.random.randint(first_hour, last_hour),
                                 minutes=self.random.randint(0, 59), seconds=self.random.randint(0, 59))

    def add(self, when, sender, receiver, amount, label="", channel="mobile", city=None):
        info = self.people[sender]
        self.rows.append((when, sender, receiver, max(500, round(amount)), channel, city or info["city"], info["age"]))
        self.labels.append(label)

    # ---------- обычная жизнь ----------
    def normal_life(self):
        r = self.random
        friends = {name: r.sample(list(self.people), 3) for name in self.people}
        for _ in range(900):
            sender = self.person()
            to_shop = r.random() < 0.6
            receiver = r.choice(self.shops) if to_shop else r.choice([f for f in friends[sender] if f != sender])
            when = self.moment(0, 5) if r.random() < 0.03 else self.moment()
            self.add(when, sender, receiver, self.people[sender]["usual"] * r.lognormvariate(0, 0.6),
                     channel=r.choice(["card", "web"]) if to_shop else "mobile")
        for _ in range(2):  # зарплата
            firm, when = self.person(), self.moment(10, 11)
            for worker in r.sample([p for p in self.people if p != firm], 14):
                when += timedelta(minutes=r.randint(1, 4))
                self.add(when, firm, worker, r.randint(150, 400) * 1000, channel="web")
        for _ in range(4):  # крупная покупка в магазине
            self.add(self.moment(), self.person(), r.choice(self.shops), r.randint(300, 2000) * 1000, channel="web")
        friend, when = self.person(), self.moment(10, 12)  # складчина на подарок
        for guest in r.sample([p for p in self.people if p != friend], 9):
            self.add(when + timedelta(minutes=r.randint(0, 400)), guest, friend, 5000)
        for _ in range(2):  # помощь родственнику: честный, но необычный перевод
            sender = self.person()
            self.add(self.moment(), sender, r.choice([p for p in self.people if p != sender]),
                     r.randint(150, 500) * 1000)

    # ---------- подброшенные схемы ----------
    def chain(self, label):
        r, when, amount = self.random, self.moment(), self.random.randint(150, 900) * 1000
        sender = self.person()
        for _ in range(r.randint(3, 6)):
            receiver = self.drop()
            self.add(when, sender, receiver, amount, label)
            sender, amount = receiver, amount * r.uniform(0.75, 0.99)
            when += timedelta(minutes=r.randint(5, 80))

    def ring(self, label):
        r, when, amount = self.random, self.moment(), self.random.randint(100, 500) * 1000
        accounts = r.sample(list(self.people), r.randint(3, 5))
        for sender, receiver in zip(accounts, accounts[1:] + accounts[:1]):
            self.add(when, sender, receiver, amount, label)
            amount *= r.uniform(0.9, 1)
            when += timedelta(minutes=r.randint(30, 1200))

    def split(self, label):
        r, when, amount = self.random, self.moment(), self.random.randint(300, 1000) * 1000
        hub, collector, parts = self.drop(), self.drop(), r.randint(2, 4)
        self.add(when, self.person(), hub, amount, label)
        for _ in range(parts):
            middle, part = self.drop(), amount / parts * r.uniform(0.85, 1)
            sent = when + timedelta(minutes=r.randint(5, 70))
            self.add(sent, hub, middle, part, label)
            self.add(sent + timedelta(minutes=r.randint(10, 150)), middle, collector, part * r.uniform(0.85, 1), label)

    def fan_in(self, label):
        r, start, hub, total = self.random, self.moment(), self.drop(), 0
        hours, people = r.randint(4, 40), r.sample([p for p in self.people if p[0] == "P"], r.randint(4, 12))
        for sender in people:
            amount = r.randint(10, 50) * 1000
            total += amount
            self.add(start + timedelta(minutes=r.randint(0, hours * 60)), sender, hub, amount, label)
        self.add(start + timedelta(hours=hours, minutes=r.randint(10, 240)), hub, self.drop(),
                 total * r.uniform(0.75, 1), label)

    def night(self, label):
        r, when, sender = self.random, self.moment(1, 4), self.person()
        for receiver in r.sample([p for p in self.people if p != sender], r.randint(3, 7)):
            self.add(when, sender, receiver, r.randint(20, 150) * 1000, label)
            when += timedelta(minutes=r.randint(1, 8))

    def below_limit(self, label):
        r, when, sender, receiver = self.random, self.moment(9, 13), self.person(), self.drop()
        limit = r.choice([50_000, 100_000, 200_000])
        for _ in range(r.randint(2, 6)):
            self.add(when, sender, receiver, limit * r.uniform(0.96, 0.999), label)
            when += timedelta(minutes=r.randint(15, 120))

    def travel(self, label):
        r, when, sender = self.random, self.moment(), self.person()
        info = self.people[sender]
        self.add(when, sender, r.choice(self.shops), info["usual"], channel="card")
        other = r.choice([c for c in CITIES if c != info["city"]])
        self.add(when + timedelta(minutes=r.randint(10, 40)), sender, r.choice(self.shops),
                 info["usual"] * r.uniform(1.5, 5), label, "card", other)

    def odd_amount(self, label):
        sender = self.person()
        self.add(self.moment(), sender, self.drop(),
                 max(60_000, self.people[sender]["usual"] * self.random.uniform(6, 40)), label)


SCHEMES = {
    "Цепочка посредников": World.chain, "Кольцо": World.ring, "Разделили и собрали": World.split,
    "Сбор и вывод": World.fan_in, "Ночная серия": World.night, "Дробление": World.below_limit,
    "Карта в двух городах": World.travel, "Необычная сумма": World.odd_amount,
}


def make_world(seed: int) -> pd.DataFrame:
    world = World(seed)
    world.normal_life()
    for kind, plant in SCHEMES.items():
        for number in range(2):
            plant(world, f"{kind}|{number}")
    data = pd.DataFrame(world.rows, columns=["timestamp", "sender_account", "receiver_account", "amount",
                                             "channel", "city", "sender_account_age_days"])
    data["label"] = world.labels
    data = data.sort_values("timestamp", kind="stable").reset_index(drop=True)
    data.insert(0, "transaction_id", [f"X{i:05}" for i in range(len(data))])
    return data


def check(worlds: int = 20, first: int = 200) -> tuple[dict, pd.DataFrame]:
    """Общие числа и таблица по видам схем. Схема найдена, если 70+ получила хотя бы половина её операций.

    Пороги мы настраивали на файлах 0-9, поэтому проверяем на других, начиная с номера 200.
    """
    parts = []
    for seed in range(first, first + worlds):
        data = make_world(seed)
        scored = analyze(data.drop(columns="label")).transactions
        parts.append(data[["transaction_id", "label"]].merge(
            scored[["transaction_id", "risk_score"]], on="transaction_id").assign(seed=seed))
    result = pd.concat(parts)
    result["flag"] = result["risk_score"] >= 70
    planted = result[result["label"] != ""]
    hits, flagged = int(planted["flag"].sum()), int(result["flag"].sum())
    totals = {"operations": len(result), "planted": len(planted), "flagged": flagged, "hits": hits,
              "false": flagged - hits, "precision": hits / flagged, "recall": hits / len(planted)}
    share = planted.groupby(["label", "seed"])["flag"].mean().reset_index()
    share["kind"] = share["label"].str.split("|").str[0]
    share["found"] = share["flag"] >= 0.5
    table = share.groupby("kind")["found"].agg(["sum", "count"]).reindex(list(SCHEMES)).reset_index()
    table.columns = ["Схема", "Нашли", "Подбросили"]
    return totals, table


if __name__ == "__main__":
    totals, table = check()
    print(f"Нашли операций: {totals['recall']:.0%}, верных среди отмеченных: {totals['precision']:.0%}, "
          f"ложных тревог: {totals['false']} из {totals['flagged']}")
    print(table.to_string(index=False))
