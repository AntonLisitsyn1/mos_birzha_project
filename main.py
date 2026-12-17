from datetime import datetime, timedelta, timezone
from secrets import token_urlsafe
from threading import BoundedSemaphore, Thread
from time import sleep, time
from urllib.parse import urlencode

import uvicorn
from fastapi import FastAPI, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from db import ROOT, database, init_db
from moex import update
from saving_stat import save_day
from classes import User, Portfolio, League, ranking

init_db()
app = FastAPI(title="Лудобиржа", openapi_url=None)
auth_slots = BoundedSemaphore(2)
SESSION_TTL = 86400
app.mount("/static", StaticFiles(directory=ROOT / "static"))
templates = Jinja2Templates(directory=ROOT / "templates")


def money(kopecks):
    '''
    Красивое отображение денежек
    '''
    return f"{kopecks / 100:,.2f}".replace(",", " ").replace(".", ",") + " ₽"


templates.env.filters["money"] = money


def redirect(path, **params):
    '''
    Перенаправление пользователя на другую страницу
    '''
    if params:
        path += "?" + urlencode(params)
    return RedirectResponse(path, status_code=303)


def current_user(request, db):
    '''
    Определяет, какой пользователь авторизован
    Возвращает регистрационные данные пользователя
    '''
    token = request.cookies.get("session")
    row = db.execute("SELECT user_id FROM sessions WHERE token=? AND expires>?",
                     (token, int(time()))).fetchone()
    if row:
        return row["user_id"]


@app.get("/")
@app.get("/portfolio")
@app.get("/rating")
def page(request: Request, code: str = "", sort: str = "", error: str = "", message: str = ""):
    '''
    Проверка авторизации пользователя, подключение к базе данных и
    получение портфолио пользователя.
    В зависимости от запроса, формирует контекст для отображения
    возвращает непосредственно страницу
    '''
    path = request.url.path
    with database() as db:
        db.execute("BEGIN")
        user_id = current_user(request, db)
        if not user_id:
            return templates.TemplateResponse(request, "login.html", {"error": error})

        p = Portfolio.load(db, user_id)
        context = dict(p=p, path=path, error=error, message=message)
        template = "market.html"
        if path == "/portfolio":
            template = "portfolio.html"
            context["trades"] = db.execute("""
                SELECT * FROM trades WHERE user_id=? ORDER BY id DESC LIMIT 20
            """, (user_id,)).fetchall()
        elif path == "/rating":
            template = "rating.html"
            leagues = League.mine(db, user_id)
            if code and code not in [league.code for league in leagues]:
                return redirect("/rating", error="Сначала вступи в лигу.")
            by_risk = sort == "sharp"
            context.update(leagues=leagues, code=code, by_risk=by_risk,
                           players=ranking(db, code, by_risk))
        context["show_ludk"] = path == "/" and request.cookies.get("ludk_trade") == "1" #показ казика
        response = templates.TemplateResponse(request, template, context)
        if context["show_ludk"]:
            response.delete_cookie("ludk_trade")
        return response


@app.post("/auth")
def auth(request: Request, name: str = Form(""), password: str = Form(""), action: str = Form("")):
    '''
    Авторизация пользователя, создает новую сессию, устанавливает куки
    '''
    if not auth_slots.acquire(blocking=False):
        return redirect("/", error="Сервер занят. Повтори вход через несколько секунд.")
    try:
        with database() as db:
            authenticate = User.register if action == "register" else User.login
            user_id = authenticate(db, name.strip(), password)
            token = token_urlsafe(32)
            now = int(time())
            db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
            db.execute("INSERT INTO sessions VALUES (?, ?, ?)", (token, user_id, now + SESSION_TTL))
    except ValueError as exc:
        return redirect("/", error=str(exc))
    finally:
        auth_slots.release()

    response = redirect("/")
    response.set_cookie("session", token, max_age=SESSION_TTL, httponly=True, samesite="strict",
                        secure=request.url.scheme == "https")
    return response


@app.post("/logout")
def logout(request: Request):
    '''
    Выход из аккаунта
    '''
    with database() as db:
        db.execute("DELETE FROM sessions WHERE token=?", (request.cookies.get("session"),))
    response = redirect("/")
    response.delete_cookie("session")
    return response


@app.post("/trade")
def trade(request: Request, ticker: str = Form(), lots: str = Form(""),
          side: str = Form(), price: int = Form(), lot: int = Form()):
    '''
    Торговля акциями
    '''
    if not lots.isdecimal() or len(lots) > 9:
        return redirect("/", error="Введи целое число лотов.")
    count = int(lots)
    try:
        with database() as db:
            user_id = current_user(request, db)
            if not user_id:
                return redirect("/")
            total = Portfolio.trade(db, user_id, ticker, count, side, price, lot)
    except ValueError as exc:
        return redirect("/", error=str(exc))

    action = "Куплено" if side == "buy" else "Продано"
    response = redirect("/", message=f"{action} {ticker} · {count * lot} шт. на {money(total)}")
    if ticker == "LUDK":
        response.set_cookie("ludk_trade", "1", max_age=15, httponly=True, samesite="strict")
    return response


@app.post("/league")
def league(request: Request, name: str = Form(""), code: str = Form("")):
    '''
    Создание или вступление в лигу
    '''
    try:
        with database() as db:
            user_id = current_user(request, db)
            if not user_id:
                return redirect("/")
            if name:
                code = League.create(db, user_id, name.strip())
            else:
                code = code.strip().upper()
                League.join(db, user_id, code)
    except ValueError as exc:
        return redirect("/rating", error=str(exc))
    return redirect("/rating", code=code)


def refresh():
    moscow = timezone(timedelta(hours=3))
    last_day = None
    while True:
        try:
            update()
            now = datetime.now(moscow)
            if now.hour == 23 and now.minute >= 50 and last_day != now.date():
                with database() as db:
                    db.execute("BEGIN IMMEDIATE")
                    save_day(db, now.date().isoformat())
                last_day = now.date()
        except Exception as error:
            print("Ошибка обновления:", error)
        sleep(60)


if __name__ == "__main__":
    Thread(target=refresh, daemon=True).start()
    uvicorn.run(app, port=8000, forwarded_allow_ips="127.0.0.1", access_log=False)
