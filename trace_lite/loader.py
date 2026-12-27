"""Чтение CSV и проверка данных. Все ошибки понятны человеку без программирования.

Главное правило: если значение можно понять по-разному, строку пропускаем и говорим об этом.
Молча угадывать нельзя, иначе оценки риска будут посчитаны по неверным данным.
"""
import csv
import io

import pandas as pd

REQUIRED = [
    "transaction_id", "timestamp", "sender_account", "receiver_account",
    "amount", "channel", "city", "sender_account_age_days",
]
DOT_DATES = ("%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M")  # так даты пишет русский Excel
MAX_AMOUNT = 1e13
MAX_NAME = 100


class DataError(ValueError):
    """Файл нельзя обработать. Текст ошибки показываем пользователю."""


def _decode(content: bytes) -> str:
    if content.startswith(b"PK\x03\x04") or content.startswith(b"\xd0\xcf\x11\xe0"):
        raise DataError("Это файл Excel. Откройте его и сохраните как CSV, затем загрузите снова.")
    if content.startswith((b"\xff\xfe", b"\xfe\xff")):
        encodings = ["utf-16"]
    else:
        encodings = ["utf-8-sig", "cp1251"]
    for encoding in encodings:
        try:
            text = content.decode(encoding)
        except UnicodeDecodeError:
            continue
        if "\x00" not in text:
            return text
    raise DataError("Это не текстовый файл. Нужна таблица в формате CSV.")


def _read_table(text: str) -> tuple[pd.DataFrame, int]:
    """Таблица из текста и число строк, где полей больше, чем колонок."""
    if text.count('"') % 2:  # иначе строки после такой кавычки пропали бы незаметно
        raise DataError("В файле есть незакрытая кавычка. Исправьте её, иначе часть строк потеряется.")
    header = text.lstrip().splitlines()[0]
    separator = max(",;\t", key=header.count)
    options = {"sep": separator, "dtype": str, "keep_default_na": False, "index_col": False}
    try:
        return pd.read_csv(io.StringIO(text), **options), 0
    except pd.errors.EmptyDataError as error:
        raise DataError("Файл пустой.") from error
    except (pd.errors.ParserError, csv.Error, ValueError):
        pass
    broken = []
    try:  # медленный способ: пропускает только испорченные строки
        table = pd.read_csv(io.StringIO(text), engine="python", on_bad_lines=broken.append, **options)
    except (pd.errors.ParserError, csv.Error, ValueError) as error:
        raise DataError("Не получилось прочитать таблицу. Проверьте, что это CSV с одинаковым числом колонок в строках.") from error
    return table, len(broken)


def _parse_dates(raw: pd.Series) -> tuple[pd.Series, bool]:
    """2026-11-14 03:12:45 или 14.11.2026 03:12. Другие записи неоднозначны, их не угадываем.

    Дата без времени тоже не подходит: она стала бы полночью, и перевод выглядел бы ночным.
    """
    zone = r"(?<=\d{2}:\d{2})\s*(?:Z|[+-]\d{2}:?\d{2})$"
    has_zone = raw.str.contains(zone, regex=True).any()
    local = raw.str.replace(zone, "", regex=True)
    dates = pd.to_datetime(local, format="ISO8601", errors="coerce").where(local.str.match(r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}"))
    for template in DOT_DATES:
        dates = dates.fillna(pd.to_datetime(local, format=template, errors="coerce"))
    return dates.where(dates.dt.year.between(2000, 2100)), bool(has_zone)


def _parse_amounts(raw: pd.Series) -> pd.Series:
    """1000, 1 000, 1000,50 и 1,000.50. Запись 1,000 неоднозначна (тысяча или один), её пропускаем."""
    text = raw.str.replace(r"[\s₸]", "", regex=True)
    unclear = text.str.fullmatch(r"\d{1,3}(?:,\d{3})+")
    both = text.str.fullmatch(r"\d{1,3}(?:,\d{3})+\.\d+")
    text = text.where(~both, text.str.replace(",", "")).str.replace(",", ".")
    return pd.to_numeric(text.where(~unclear), errors="coerce")


def load_csv(content: bytes) -> tuple[pd.DataFrame, list[str]]:
    """Возвращает чистую таблицу и список предупреждений о пропущенных строках."""
    if not content.strip():
        raise DataError("Файл пустой.")
    text = _decode(content)
    if not text.strip():
        raise DataError("Файл пустой.")
    raw, broken = _read_table(text)

    raw.columns = [str(column).strip().lower() for column in raw.columns]
    missing = [column for column in REQUIRED if column not in raw.columns]
    if len(missing) == len(REQUIRED):
        raise DataError("Это не таблица с транзакциями. В первой строке нужны колонки: " + ", ".join(REQUIRED))
    if missing:
        raise DataError("В файле не хватает колонок: " + ", ".join(missing))
    twice = [c for c in REQUIRED if list(raw.columns).count(c) > 1 or f"{c}.1" in raw.columns]
    if twice:
        raise DataError("Колонка встречается дважды: " + ", ".join(twice) + ". Оставьте одну.")

    df = raw[REQUIRED].fillna("").apply(lambda column: column.str.strip())
    df["timestamp"], has_zone = _parse_dates(df["timestamp"])
    df["amount"] = _parse_amounts(df["amount"])
    age = pd.to_numeric(df["sender_account_age_days"], errors="coerce")
    df["sender_account_age_days"] = age.where(age.between(0, 100_000))

    names = df[["transaction_id", "sender_account", "receiver_account"]]
    problems = {
        "нет номера операции или счёта": names.eq("").any(axis=1),
        f"номер длиннее {MAX_NAME} символов": names.apply(lambda c: c.str.len() > MAX_NAME).any(axis=1),
        "непонятная дата или нет времени": df["timestamp"].isna(),
        "непонятная или неположительная сумма": ~df["amount"].between(0, MAX_AMOUNT, inclusive="right"),
    }
    bad = pd.concat(problems, axis=1).any(axis=1)
    details = [f"{name}: {mask.sum()}" for name, mask in problems.items() if mask.any()]
    if broken:
        details.append(f"лишние поля в строке: {broken}")
    duplicate = df["transaction_id"].duplicated() & ~bad

    df = df[~bad & ~duplicate].copy()
    if df.empty:
        reason = f" Причины: {'; '.join(details)}." if details else ""
        raise DataError("В файле нет ни одной корректной транзакции." + reason)

    warnings = []
    if details:
        warnings.append(f"Пропущено строк с ошибками: {bad.sum() + broken}. Причины: {'; '.join(details)}.")
    if duplicate.any():
        warnings.append(f"Пропущено повторов transaction_id: {duplicate.sum()}.")
    if has_zone:
        warnings.append("В датах указан часовой пояс. Мы его не учитываем и берём время как написано.")
    if df["sender_account_age_days"].isna().any():
        warnings.append("Возраст счёта не указан или неверный, операций: "
                        f"{df['sender_account_age_days'].isna().sum()}. Правило о новых счетах для них не работает.")
    df[["channel", "city"]] = df[["channel", "city"]].replace("", "не указан")
    return df.sort_values("timestamp", kind="stable").reset_index(drop=True), warnings
