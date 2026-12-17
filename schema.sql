CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    name TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    cash INTEGER NOT NULL CHECK (cash >= 0)
);

CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    expires INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS stocks (
    ticker TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    lot INTEGER NOT NULL CHECK (lot > 0),
    price INTEGER NOT NULL CHECK (price > 0),
    updated TEXT NOT NULL,
    source TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS positions (
    user_id INTEGER REFERENCES users(id),
    ticker TEXT REFERENCES stocks(ticker),
    quantity INTEGER NOT NULL CHECK (quantity >= 0),
    PRIMARY KEY (user_id, ticker)
);

CREATE TABLE IF NOT EXISTS trades (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    ticker TEXT NOT NULL REFERENCES stocks(ticker),
    quantity INTEGER NOT NULL,
    price INTEGER NOT NULL,
    created TEXT DEFAULT (datetime('now', '+3 hours'))
);

CREATE TABLE IF NOT EXISTS leagues (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS members (
    code TEXT REFERENCES leagues(code),
    user_id INTEGER REFERENCES users(id),
    PRIMARY KEY (code, user_id)
);

CREATE TABLE IF NOT EXISTS daily (
    user_id INTEGER REFERENCES users(id),
    day TEXT NOT NULL,
    total INTEGER NOT NULL CHECK (total > 0),
    sharp REAL,
    PRIMARY KEY (user_id, day)
);

INSERT OR IGNORE INTO stocks VALUES
    ('LUDK', 'Лудокоин', 1, 100000, datetime('now', '+3 hours'), 'GAME');
