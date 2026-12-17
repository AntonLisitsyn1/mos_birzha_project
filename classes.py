from dataclasses import dataclass
from secrets import token_hex

from werkzeug.security import check_password_hash, generate_password_hash

START = 1000000 * 100

@dataclass
class User:
    id: int
    name: str
    cash: int

    @staticmethod
    def register(db, name, password):
        '''
        Регистрация пользователя, проверка логина и пароля и запись в бд
        Возвращает id нового пользователя
        '''
        if not 2 <= len(name) <= 12 or not name.replace("_", "").isalnum():
            raise ValueError("Логин от 2 до 12 символов. Используй буквы, цифры и _.")
        if not 8 <= len(password) <= 16:
            raise ValueError("Пароль должен содержать от 8 до 16 символов.")

        result = db.execute("""
            INSERT INTO users(name, password_hash, cash) VALUES (?, ?, ?)
            ON CONFLICT(name) DO NOTHING
        """, (name, generate_password_hash(password), START))

        if not result.rowcount:
            raise ValueError("Логин уже занят.")

        return result.lastrowid

    @staticmethod
    def login(db, name, password):
        '''
        Осуществляет логин под конкретным логином и паролем
        Возвращает id пользователя
        '''
        row = db.execute("SELECT id, password_hash FROM users WHERE name=?", (name,)).fetchone()

        if not row or not check_password_hash(row["password_hash"], password):
            raise ValueError("Неверный логин или пароль.")

        return row["id"]


@dataclass
class Asset:
    ticker: str
    name: str
    price: int


@dataclass
class Stock(Asset):
    lot: int
    updated: str
    source: str

    @property
    def lot_price(self):
        return self.price * self.lot

    def execution_price(self, quantity):
        return self.price

    @staticmethod
    def load_all(db):
        assets = {}
        for row in db.execute("SELECT * FROM stocks ORDER BY ticker"):
            asset = SyntheticAsset if row["source"] == "GAME" else Stock
            assets[row["ticker"]] = asset(**row)
        return assets


class SyntheticAsset(Stock):
    """Цена меняется на рубль за каждую купленную или проданную акцию"""
    step = 100

    def execution_price(self, quantity):
        return self.price + quantity * self.step // 2


@dataclass
class Portfolio:
    user: User
    quantities: dict
    stocks: dict
    sharp: float | None = None

    @classmethod
    def load(cls, db, user_id, stocks=None):
        '''
        Возвращает все торговые данные по пользователю
        '''
        row = db.execute(
            "SELECT id, name, cash FROM users WHERE id=?",
            (user_id,)
        ).fetchone()

        positions = db.execute(
            "SELECT ticker, quantity FROM positions WHERE user_id=?",
            (user_id,)
        )

        if stocks is None:
            stocks = Stock.load_all(db)
        return cls(User(**row), dict(positions), stocks)

    @property
    def total(self):
        value = sum(
            self.stocks[t].execution_price(-q) * q
            for t, q in self.quantities.items()
        )
        return self.user.cash + value

    @property
    def performance(self):
        return (self.total - START) / START * 100

    @staticmethod
    def trade(db, user_id, ticker, lots, side, expected_price, expected_lot):
        '''
        Осуществление покупки/продажи акций
        '''
        if type(lots) is not int or lots <= 0 or side not in ("buy", "sell"):
            raise ValueError("Укажи положительное целое число лотов и тип сделки.")

        db.execute("BEGIN IMMEDIATE")

        portfolio = Portfolio.load(db, user_id)

        stock = portfolio.stocks.get(ticker)

        if not stock:
            raise ValueError("Неизвестная акция.")

        if stock.price != expected_price or stock.lot != expected_lot:
            raise ValueError("Цена или лот изменились. Проверь сумму и повтори сделку.")

        quantity = lots * stock.lot

        if side == "sell":
            quantity = -quantity

        price = stock.execution_price(quantity)
        cash = portfolio.user.cash - quantity * price
        remaining = portfolio.quantities.get(ticker, 0) + quantity

        if cash < 0:
            raise ValueError("Недостаточно денег.")

        if remaining < 0:
            raise ValueError("Недостаточно акций.")

        if isinstance(stock, SyntheticAsset):
            db.execute("""
                UPDATE stocks SET price=?, updated=datetime('now', '+3 hours')
                WHERE ticker=?
            """, (stock.price + quantity * stock.step, ticker))

        db.execute(
            "UPDATE users SET cash=? WHERE id=?",
            (cash, user_id)
        )

        if remaining:
            db.execute(
                "INSERT OR REPLACE INTO positions VALUES (?, ?, ?)",
                (user_id, ticker, remaining)
            )
        else:
            db.execute(
                "DELETE FROM positions WHERE user_id=? AND ticker=?",
                (user_id, ticker)
            )

        db.execute(
            "INSERT INTO trades(user_id, ticker, quantity, price) VALUES (?, ?, ?, ?)",
            (user_id, ticker, quantity, price)
        )
        return abs(quantity) * price


@dataclass
class League:
    code: str
    name: str

    @staticmethod
    def create(db, user_id, name):
        '''
        Создает лигу по названию
        возвращает идентификатор лиги
        '''
        if not 1 <= len(name) <= 20:
            raise ValueError("Название лиги должно содержать от 1 до 20 символов.")

        code = token_hex(5).upper()

        db.execute(
            "INSERT INTO leagues VALUES (?, ?)",
            (code, name)
        )

        League.join(db, user_id, code)

        return code

    @staticmethod
    def join(db, user_id, code):
        '''
        Присоединение пользователя к лиге
        '''
        if not db.execute("SELECT 1 FROM leagues WHERE code=?", (code,)).fetchone():
            raise ValueError("Лига с таким кодом не найдена.")

        db.execute(
            "INSERT OR IGNORE INTO members VALUES (?, ?)",
            (code, user_id)
        )

    @staticmethod
    def mine(db, user_id):
        '''
        Возвращает лиги, в которых состоит пользователь
        '''
        rows = db.execute("""
            SELECT code, name FROM leagues JOIN members USING(code)
            WHERE user_id=? ORDER BY name
        """, (user_id,))

        return [League(**row) for row in rows]


def ranking(db, code="", by_risk=False):
    '''
    Возвращает отсортированные портфолио пользователей
    если by_risk = False - сортировка по стоимости портфеля
    иначе: по коэффициенту риска
    Если передан code, то сортировка пользователей конкретной лиги
    '''
    if code:
        players = db.execute(
            "SELECT user_id FROM members WHERE code=?",
            (code,)
        )
    else:
        players = db.execute("SELECT id FROM users")

    stocks = Stock.load_all(db)
    portfolios = [Portfolio.load(db, row[0], stocks) for row in players]

    portfolios.sort(key=lambda p: (-p.total, p.user.name))

    for p in portfolios:
        row = db.execute(
            "SELECT sharp FROM daily WHERE user_id=? ORDER BY day DESC LIMIT 1",
            (p.user.id,)
        ).fetchone()

        if row:
            p.sharp = row["sharp"]

    if by_risk:
        portfolios.sort(
            key=lambda p: (p.sharp is not None, p.sharp),
            reverse=True
        )

    return portfolios
