"""Шаг 1. Читаем CSV и проверяем его. Плохой файл не роняет приложение."""
import io
from dataclasses import dataclass, field

import pandas as pd

COLUMNS = {
    "transaction_id": "номер операции",
    "timestamp": "дата и время",
    "sender_account": "счёт отправителя",
    "receiver_account": "счёт получателя",
    "amount": "сумма в тенге",
    "channel": "канал",
    "city": "город",
    "sender_account_age_days": "возраст счёта отправителя в днях",
}


class FileError(Exception):
    """Файл нельзя использовать. Текст ошибки показываем пользователю."""


@dataclass
class LoadResult:
    data: pd.DataFrame
    warnings: list[str] = field(default_factory=list)


def _decode(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1251"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise FileError("Не получилось прочитать файл. Сохраните его как CSV в кодировке UTF-8.")


def load_csv(raw: bytes) -> LoadResult:
    """Возвращает чистую таблицу и предупреждения или поднимает FileError."""
    if not raw.strip():
        raise FileError("Файл пустой. Выберите CSV с операциями.")
    if b"\x00" in raw:
        raise FileError("Это не похоже на CSV. Если у вас Excel, сохраните таблицу как CSV UTF-8.")

    text = _decode(raw)
    separator = ";" if text.split("\n", 1)[0].count(";") > text.split("\n", 1)[0].count(",") else ","
    try:
        # Всё читаем как текст, чтобы ACC0001 и номера не изменились.
        df = pd.read_csv(io.StringIO(text), sep=separator, dtype=str)
    except (pd.errors.ParserError, pd.errors.EmptyDataError) as error:
        raise FileError("Таблица повреждена: в строках разное число колонок.") from error

    df.columns = [str(name).strip().lower() for name in df.columns]
    missing = [name for name in COLUMNS if name not in df.columns]
    if missing:
        names = ", ".join(f"{name} ({COLUMNS[name]})" for name in missing)
        raise FileError(f"В файле не хватает колонок: {names}.")

    df = df[list(COLUMNS)].apply(lambda column: column.str.strip())
    # 2026-11-14 03:12:45 или 14.11.2026 03:12, время можно не указывать.
    dotted = df["timestamp"].str.match(r"\d{1,2}\.", na=False)
    df["timestamp"] = pd.to_datetime(df["timestamp"].where(~dotted), errors="coerce", format="mixed").fillna(
        pd.to_datetime(df["timestamp"].where(dotted), errors="coerce", format="mixed", dayfirst=True))
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
    df["sender_account_age_days"] = pd.to_numeric(df["sender_account_age_days"], errors="coerce")

    warnings = []
    accounts = ["transaction_id", "sender_account", "receiver_account"]
    checks = [
        ("нет номера операции или счёта", df[accounts].isna().any(axis=1) | (df[accounts] == "").any(axis=1)),
        ("дата не читается", df["timestamp"].isna()),
        ("сумма не число или не больше нуля", ~(df["amount"] > 0) | (df["amount"] == float("inf"))),
        ("номер операции повторяется", df["transaction_id"].duplicated() & df["transaction_id"].notna()),
    ]
    bad = pd.Series(False, index=df.index)
    for reason, mask in checks:
        fresh = mask & ~bad
        if fresh.any():
            # +2: первая строка файла занята заголовком, а счёт в Excel идёт с единицы.
            lines = ", ".join(str(i + 2) for i in df.index[fresh][:5])
            more = " и другие" if fresh.sum() > 5 else ""
            warnings.append(f"Пропущено строк: {int(fresh.sum())}, {reason} (строки {lines}{more}).")
        bad |= mask

    df = df[~bad]
    if df.empty:
        raise FileError("В файле нет ни одной правильной строки. " + " ".join(warnings))
    df[["channel", "city"]] = df[["channel", "city"]].fillna("не указано")
    return LoadResult(df.sort_values(["timestamp", "transaction_id"]).reset_index(drop=True), warnings)


def summary(df: pd.DataFrame) -> dict:
    accounts = set(df["sender_account"]) | set(df["receiver_account"])
    return {"operations": len(df), "accounts": len(accounts), "total": float(df["amount"].sum())}
