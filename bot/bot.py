"""
Бот «Раджаб 1448»: открывает мини-приложение и присылает напоминания.
Без внешних библиотек: нужен только Python 3.9+.

Запуск:
    export BOT_TOKEN="123456:ABC..."            # токен от @BotFather
    export WEBAPP_URL="https://<твой-сайт>/"    # адрес мини-приложения (HTTPS)
    python3 bot.py
"""
import json
import os
import sqlite3
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

TOKEN = os.environ["BOT_TOKEN"]
WEBAPP_URL = os.environ["WEBAPP_URL"]
TZ = ZoneInfo(os.environ.get("TZ_NAME", "Asia/Aqtau"))
DB_PATH = os.environ.get("DB_PATH", "rajab.db")
API = f"https://api.telegram.org/bot{TOKEN}/"

RAJAB_1 = date(2026, 12, 10)
SHABAN_1 = date(2027, 1, 9)
RAMADAN_1 = date(2027, 2, 8)

# Особые даты: (дата, время отправки, текст)
SPECIAL = [
    (date(2026, 12, 9), "19:00", "🌙 Начался Раджаб 1448.\n\nСегодня: намерение (3 цели до Рамазана), дуа о Раджабе, 2 ракаата покаяния."),
    (date(2026, 12, 10), "17:30", "✨ Сегодня ночь Рагаиб (10→11 декабря).\n\nМагриб и иша — в мечети, если получится. Сура «Аль-Кахф», салават, тахаджуд 2–8 ракаатов, дуа за себя и близких."),
    (date(2026, 12, 11), "11:00", "🕌 Первая джума Раджаба. Гусль, ранний приход на джума-намаз, салават."),
    (date(2027, 1, 4), "17:30", "✨ Сегодня ночь Мирадж (4→5 января).\n\nВспомни историю Исра и Мирадж (17:1), проверь свой намаз, тахаджуд, Коран, истигфар, садака."),
    (date(2027, 1, 8), "20:00", "🌙 Завтра 1 Шаабана. Раджаб — посев, Шаабан — полив. Время усилить пост и Коран."),
    (date(2027, 1, 22), "17:30", "✨ Сегодня ночь Бараат (22→23 января). Покаяние, дуа, примирение с людьми."),
    (date(2027, 2, 7), "19:00", "🌙 Завтра Рамазан (по календарю ДУМК). Ночью первый сухур — поставь будильник. Рамазан мубарак!"),
]

WHITE_DAYS = {date(2026, 12, 22), date(2026, 12, 23), date(2026, 12, 24),
              date(2027, 1, 21), date(2027, 1, 22), date(2027, 1, 23)}

WEEKS = [
    (date(2026, 12, 9), date(2026, 12, 16), "Намаз вовремя, особенно фаджр"),
    (date(2026, 12, 17), date(2026, 12, 23), "Коран каждый день"),
    (date(2026, 12, 24), date(2026, 12, 30), "Истигфар и зикр"),
    (date(2026, 12, 31), date(2027, 1, 8), "Садака и родственные связи"),
    (date(2027, 1, 9), date(2027, 1, 22), "Пост 2 дня в неделю, тахаджуд"),
    (date(2027, 1, 23), date(2027, 1, 29), "Правила поста и таравиха"),
    (date(2027, 1, 30), date(2027, 2, 7), "Режим сна под сухур, план Рамазана"),
]

END = RAMADAN_1 + timedelta(days=1)  # после этого регулярные напоминания выключаются


# ---------------- Telegram API ----------------
def api(method, **params):
    data = urllib.parse.urlencode(
        {k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v
         for k, v in params.items()}).encode()
    try:
        with urllib.request.urlopen(API + method, data=data, timeout=40) as r:
            return json.loads(r.read())
    except Exception as e:  # сеть, 403 (бот заблокирован) и т.п.
        print(f"[api] {method}: {e}")
        return {"ok": False, "error": str(e)}


def open_button():
    return {"inline_keyboard": [[{"text": "📖 Открыть Раджаб", "web_app": {"url": WEBAPP_URL}}]]}


def send(chat_id, text, button=True):
    params = {"chat_id": chat_id, "text": text}
    if button:
        params["reply_markup"] = open_button()
    return api("sendMessage", **params)


# ---------------- База ----------------
db = sqlite3.connect(DB_PATH)
db.execute("""CREATE TABLE IF NOT EXISTS users(
    chat_id INTEGER PRIMARY KEY,
    morning TEXT DEFAULT '07:30',
    evening TEXT DEFAULT '21:30',
    active INTEGER DEFAULT 1)""")
db.execute("CREATE TABLE IF NOT EXISTS sent(chat_id INTEGER, k TEXT, PRIMARY KEY(chat_id, k))")
db.execute("CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT)")
db.commit()


def users():
    return db.execute("SELECT chat_id, morning, evening FROM users WHERE active=1").fetchall()


def once(chat_id, k):
    """True, если напоминание с ключом k этому пользователю ещё не отправлялось."""
    try:
        db.execute("INSERT INTO sent VALUES(?,?)", (chat_id, k))
        db.commit()
        return True
    except sqlite3.IntegrityError:
        return False


# ---------------- Тексты ----------------
def hijri(d):
    if d < RAJAB_1:
        return "29 Джумада ас-сани 1448"
    if d < SHABAN_1:
        return f"{(d - RAJAB_1).days + 1} Раджаба 1448"
    if d < RAMADAN_1:
        return f"{(d - SHABAN_1).days + 1} Шаабана 1448"
    return f"{(d - RAMADAN_1).days + 1} Рамазана 1448"


def focus(d):
    for a, b, f in WEEKS:
        if a <= d <= b:
            return f
    return "Ежедневный минимум"


def is_fast_day(d):
    return RAJAB_1 <= d < RAMADAN_1 and (d.weekday() in (0, 3) or d in WHITE_DAYS)


def today_text(d):
    left = (RAMADAN_1 - d).days
    lines = [f"Сегодня {hijri(d)}.", f"До Рамазана: {left} дн." if left > 0 else "Рамазан мубарак!",
             f"Фокус недели: {focus(d)}."]
    if is_fast_day(d):
        lines.append("Сегодня день желательного поста.")
    return "\n".join(lines)


def morning_text(d):
    return ("☀️ Доброе утро!\n\n" + today_text(d) +
            "\n\nМинимум на день: 5 намазов вовремя, 1 страница Корана, 100 истигфаров, садака.")


def evening_text(d):
    t = "🌙 Отметь сегодняшний чек-лист в приложении."
    tomorrow = d + timedelta(days=1)
    if is_fast_day(tomorrow):
        kind = "белый день" if tomorrow in WHITE_DAYS else ("понедельник" if tomorrow.weekday() == 0 else "четверг")
        t += f"\n\nЗавтра {kind} — день желательного поста. Поставь будильник на сухур и сделай намерение."
    return t


# ---------------- Планировщик ----------------
def tick():
    now = datetime.now(TZ)
    d, hm = now.date(), now.strftime("%H:%M")
    for chat_id, morning, evening in users():
        for sd, at, text in SPECIAL:
            if d == sd and hm >= at and once(chat_id, f"sp{sd}"):
                send(chat_id, text)
        if d >= END:
            continue
        if hm >= morning and once(chat_id, f"m{d}"):
            send(chat_id, morning_text(d))
        if hm >= evening and once(chat_id, f"e{d}"):
            send(chat_id, evening_text(d))
        if d.weekday() == 4 and hm >= "15:00" and once(chat_id, f"f{d}"):
            send(chat_id, "🕌 Пятничная проверка: что получилось на этой неделе, а что нет? Фокус следующей недели — в приложении.")


def mark_past_as_sent(chat_id):
    """Новому пользователю не присылаем пачкой то, что уже прошло сегодня."""
    now = datetime.now(TZ)
    d, hm = now.date(), now.strftime("%H:%M")
    morning, evening = db.execute("SELECT morning, evening FROM users WHERE chat_id=?", (chat_id,)).fetchone()
    for sd, at, _ in SPECIAL:
        if sd < d or (sd == d and hm >= at):
            once(chat_id, f"sp{sd}")
    if hm >= morning:
        once(chat_id, f"m{d}")
    if hm >= evening:
        once(chat_id, f"e{d}")


# ---------------- Команды ----------------
HELP = ("Команды:\n"
        "/today — какой сегодня день и фокус\n"
        "/morning 07:30 — время утреннего напоминания\n"
        "/evening 21:30 — время вечернего напоминания\n"
        "/stop — выключить напоминания\n"
        "/start — включить снова")


def valid_time(s):
    try:
        datetime.strptime(s, "%H:%M")
        return len(s) == 5
    except ValueError:
        return False


def handle(msg):
    chat_id = msg["chat"]["id"]
    text = (msg.get("text") or "").strip()
    cmd, _, arg = text.partition(" ")
    cmd = cmd.split("@")[0].lower()
    d = datetime.now(TZ).date()

    if cmd == "/start":
        db.execute("INSERT INTO users(chat_id) VALUES(?) ON CONFLICT(chat_id) DO UPDATE SET active=1", (chat_id,))
        db.commit()
        mark_past_as_sent(chat_id)
        send(chat_id, "Ассаляму алейкум! Это гайд по Раджабу 1448 с напоминаниями.\n\n" + today_text(d) +
             "\n\nНапоминания: утром в 07:30, вечером в 21:30, накануне дней поста и особых ночей.\n\n" + HELP)
    elif cmd == "/today":
        send(chat_id, today_text(d))
    elif cmd in ("/morning", "/evening"):
        if not valid_time(arg):
            send(chat_id, f"Напиши время так: {cmd} " + ("07:30" if cmd == "/morning" else "21:30"), button=False)
        else:
            col = cmd[1:]
            db.execute(f"UPDATE users SET {col}=? WHERE chat_id=?", (arg, chat_id))
            db.commit()
            send(chat_id, f"Готово: {'утреннее' if col == 'morning' else 'вечернее'} напоминание в {arg}.", button=False)
    elif cmd == "/stop":
        db.execute("UPDATE users SET active=0 WHERE chat_id=?", (chat_id,))
        db.commit()
        send(chat_id, "Напоминания выключены. Включить снова — /start.", button=False)
    else:
        send(chat_id, HELP)


def setup():
    r1 = api("setMyCommands", commands=[
        {"command": "start", "description": "Включить напоминания"},
        {"command": "today", "description": "Какой сегодня день"},
        {"command": "morning", "description": "Время утреннего напоминания"},
        {"command": "evening", "description": "Время вечернего напоминания"},
        {"command": "stop", "description": "Выключить напоминания"},
    ])
    r2 = api("setChatMenuButton", menu_button={"type": "web_app", "text": "Раджаб", "web_app": {"url": WEBAPP_URL}})
    return bool(r1.get("ok") and r2.get("ok"))


def main():
    setup()
    offset = 0
    print("Бот запущен")
    while True:
        r = api("getUpdates", offset=offset, timeout=25, allowed_updates=["message"])
        for u in r.get("result", []) if r.get("ok") else []:
            offset = u["update_id"] + 1
            if "message" in u:
                try:
                    handle(u["message"])
                except Exception as e:
                    print(f"[handle] {e}")
        if not r.get("ok"):
            time.sleep(5)
        tick()


def kv_get(k, default=None):
    row = db.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
    return row[0] if row else default


def kv_set(k, v):
    db.execute("INSERT INTO kv VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, str(v)))
    db.commit()


def run_once():
    """Один проход для запуска по расписанию (GitHub Actions): команды + напоминания, затем выход."""
    if kv_get("setup") != WEBAPP_URL and setup():
        kv_set("setup", WEBAPP_URL)
    offset = int(kv_get("offset", "0"))
    r = api("getUpdates", offset=offset, timeout=0, allowed_updates=["message"])
    for u in r.get("result", []) if r.get("ok") else []:
        offset = u["update_id"] + 1
        kv_set("offset", offset)
        if "message" in u:
            try:
                handle(u["message"])
            except Exception as e:
                print(f"[handle] {e}")
    if offset:
        api("getUpdates", offset=offset, timeout=0)  # подтвердить обработанные
    tick()
    print("ok", datetime.now(TZ).isoformat(timespec="minutes"), "users:", len(users()))


if __name__ == "__main__":
    import sys
    run_once() if "--once" in sys.argv else main()
