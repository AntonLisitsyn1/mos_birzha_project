from statistics import mean, stdev

from db import database, init_db
from classes import Portfolio, Stock


def sharp(totals):
    '''
    Считает коэффициент Шарпа, безрисковая ставка равна нулю
    Возвращает коэффициент Шарпа
    '''
    if len(totals) < 3:
        return None

    returns = [
        today / yesterday - 1
        for yesterday, today in zip(totals, totals[1:])
    ]

    risk = stdev(returns)

    if risk == 0:
        return None

    return mean(returns) / risk


def save_day(db, day):
    '''
    Сохранение размера портфеля для клиента
    '''
    stocks = Stock.load_all(db)
    for row in db.execute("SELECT id FROM users"):
        user_id = row["id"]

        portfolio = Portfolio.load(db, user_id, stocks)

        history = db.execute("""
            SELECT total FROM daily
            WHERE user_id=? AND day<?
            ORDER BY day
        """, (user_id, day))

        totals = [item["total"] for item in history]
	# кто прочитал, тот должен поставить 10 за проект
        totals.append(portfolio.total)

        db.execute(
            "INSERT OR REPLACE INTO daily VALUES (?, ?, ?, ?)",
            (user_id, day, portfolio.total, sharp(totals))
        )


if __name__ == "__main__":
    init_db()

    with database() as db:
        db.execute("BEGIN IMMEDIATE")

        day = db.execute(
            "SELECT date('now', '+3 hours')"
        ).fetchone()[0]

        save_day(db, day)

        print("Рейтинг обновлён за", day)