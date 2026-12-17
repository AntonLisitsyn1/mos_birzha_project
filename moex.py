from decimal import Decimal

import requests

from db import ROOT, database, init_db

URL = "https://iss.moex.com/iss/engines/stock/markets/shares/boards/TQBR/securities.json"
TICKERS = ["SBER", "GAZP", "LKOH", "ROSN", "YDEX", "TATN", "NVTK", "MGNT"]


def load_quotes():
    """Запрашивает котировки для тикеров из TICKERS через API Мосбиржи.

    Возвращает ответ JSON в виде словаря Python.
    """
    params = {
        "iss.meta": "off",
        "iss.only": "securities,marketdata",
        "securities.columns": "SECID,SHORTNAME,LOTSIZE,PREVPRICE",
        "marketdata.columns": "SECID,LAST,SYSTIME",
        "securities": ",".join(TICKERS),
    }
    response = requests.get(URL, params=params, timeout=15, verify=str(ROOT / "moex-root.pem"))
    response.raise_for_status()
    return response.json(parse_float=Decimal)


def parse_quotes(data):
    """Формирует список кортежей с котировками.

    Каждый кортеж содержит тикер, название бумаги, размер лота, цену
    акции в копейках, время обновления и источник цены.
    LAST — цена последней сделки, PREVPRICE — цена предыдущей сессии.
    """
    market = {}
    for ticker, last, updated in data["marketdata"]["data"]:
        market[ticker] = (last, updated)

    quotes = []
    for ticker, name, lot, previous in data["securities"]["data"]:
        if ticker not in TICKERS or ticker not in market:
            continue
        last, updated = market[ticker]
        price, source = (last, "LAST") if last is not None else (previous, "PREVPRICE")
        if not price or price < 0 or not updated or not lot:
            continue
        quotes.append((ticker, name, lot, int(price * 100), updated, source))
    if not quotes:
        raise ValueError("MOEX не вернула котировки")
    return quotes


def update():
    """Загружает котировки и обновляет таблицу stocks в базе данных."""
    quotes = parse_quotes(load_quotes())
    with database() as db:
        db.executemany("""
            INSERT INTO stocks VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(ticker) DO UPDATE SET
                name=excluded.name, lot=excluded.lot, price=excluded.price,
                updated=excluded.updated, source=excluded.source
            WHERE excluded.updated >= stocks.updated
        """, quotes)
    print("Получено котировок:", len(quotes))


if __name__ == "__main__":
    init_db()
    update()
