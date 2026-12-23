"""
WORLD WAR: NEW ERA — هسته اولیه بازی
Python 3.10+ | فقط کتابخانه‌های استاندارد
این نسخه موتور پایه و پایگاه داده را می‌سازد؛ اتصال بله در مرحله بعد اضافه می‌شود.
توکن ربات را داخل این فایل ننویسید.
"""
import os
import sqlite3
import time
from pathlib import Path
from contextlib import contextmanager

DB_PATH = Path(os.getenv("WWNE_DB_PATH", "world_war_new_era.sqlite3"))
START_MONEY = 50_000

INCOME_BUILDINGS = {
    "bank": ("بانک", 100_000, 10_000),
    "commercial_center": ("مرکز تجاری", 50_000, 5_000),
    "port": ("بندر تجاری", 250_000, 20_000),
    "power_plant": ("نیروگاه برق", 80_000, 2_000),
    "water_facility": ("تأسیسات آب", 80_000, 2_000),
    "gas_facility": ("تأسیسات گاز", 80_000, 2_000),
}
PRODUCTION_BUILDINGS = {
    "oil_well": ("چاه نفت", 50_000, "crude_oil", 100),
    "gold_mine": ("معدن طلا", 100_000, "gold", 100),
    "iron_mine": ("معدن آهن", 70_000, "iron", 100),
    "steel_mine": ("معدن فولاد", 40_000, "steel", 100),
    "uranium_mine": ("معدن اورانیوم", 300_000, "uranium", 100),
}
RESOURCES = {
    "crude_oil": "نفت خام", "fuel": "سوخت", "food": "خوراک",
    "gold": "طلا", "steel": "فولاد", "uranium": "اورانیوم خام",
    "iron": "آهن",
}

class GameError(Exception):
    pass

class Game:
    def __init__(self, db_path=DB_PATH):
        self.db_path = str(db_path)
        self.initialize()

    def db(self):
        con = sqlite3.connect(self.db_path, timeout=30)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        return con

    @contextmanager
    def transaction(self):
        con = self.db()
        try:
            con.execute("BEGIN IMMEDIATE")
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def initialize(self):
        with self.transaction() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS players(
                user_id TEXT PRIMARY KEY, username TEXT, created_at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS countries(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE, flag TEXT DEFAULT '',
                population INTEGER NOT NULL DEFAULT 30000,
                ruler_id TEXT UNIQUE, money INTEGER NOT NULL DEFAULT 50000,
                satisfaction REAL NOT NULL DEFAULT 50,
                tax_rate INTEGER NOT NULL DEFAULT 0,
                created_at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS resources(
                country_id INTEGER NOT NULL, resource_key TEXT NOT NULL,
                amount INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY(country_id, resource_key),
                FOREIGN KEY(country_id) REFERENCES countries(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS buildings(
                country_id INTEGER NOT NULL, building_key TEXT NOT NULL,
                quantity INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY(country_id, building_key),
                FOREIGN KEY(country_id) REFERENCES countries(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS production_buildings(
                country_id INTEGER NOT NULL, building_key TEXT NOT NULL,
                quantity INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY(country_id, building_key),
                FOREIGN KEY(country_id) REFERENCES countries(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS game_state(
                key TEXT PRIMARY KEY, value TEXT NOT NULL
            );
            """)
            c.execute("INSERT OR IGNORE INTO game_state VALUES('last_tick', ?)",
                      (str(int(time.time())),))

    def add_country(self, name, flag="", population=30000):
        """افزودن کشور به فهرست اولیه؛ جمعیت کمتر از ۳۰هزار به حداقل می‌رسد."""
        population = max(30_000, int(population))
        with self.transaction() as c:
            try:
                cur = c.execute(
                    "INSERT INTO countries(name,flag,population,created_at) VALUES(?,?,?,?)",
                    (name.strip(), flag, population, int(time.time())))
            except sqlite3.IntegrityError:
                raise GameError("این کشور قبلاً ثبت شده است.")
            return cur.lastrowid

    def register(self, user_id, username=""):
        with self.transaction() as c:
            c.execute("""INSERT INTO players VALUES(?,?,?)
                ON CONFLICT(user_id) DO UPDATE SET username=excluded.username""",
                (str(user_id), username, int(time.time())))

    def available_countries(self):
        with self.db() as c:
            return [dict(r) for r in c.execute(
                "SELECT id,name,flag,population FROM countries WHERE ruler_id IS NULL ORDER BY name"
            )]

    def choose_country(self, user_id, country_id):
        """هر بازیکن یک کشور؛ هر کشور یک فرمانروا؛ سرمایه آغازین ۵۰هزار سکه."""
        user_id = str(user_id)
        with self.transaction() as c:
            c.execute("INSERT OR IGNORE INTO players(user_id,created_at) VALUES(?,?)",
                      (user_id, int(time.time())))
            if c.execute("SELECT 1 FROM countries WHERE ruler_id=?", (user_id,)).fetchone():
                raise GameError("شما قبلاً یک کشور انتخاب کرده‌اید.")
            country = c.execute("SELECT * FROM countries WHERE id=?", (country_id,)).fetchone()
            if not country:
                raise GameError("کشور پیدا نشد.")
            if country["ruler_id"] is not None:
                raise GameError("این کشور قبلاً انتخاب شده است.")
            c.execute("UPDATE countries SET ruler_id=?,money=? WHERE id=?",
                      (user_id, START_MONEY, country_id))
            for key in RESOURCES:
                c.execute("INSERT OR IGNORE INTO resources(country_id,resource_key) VALUES(?,?)",
                          (country_id, key))
            return country["name"]

    def my_country(self, user_id):
        with self.db() as c:
            row = c.execute("SELECT * FROM countries WHERE ruler_id=?", (str(user_id),)).fetchone()
            return dict(row) if row else None

    def build_income(self, user_id, key, quantity=1):
        if key not in INCOME_BUILDINGS or quantity < 1:
            raise GameError("ساختمان یا تعداد نامعتبر است.")
        name, price, _ = INCOME_BUILDINGS[key]
        with self.transaction() as c:
            country = c.execute("SELECT * FROM countries WHERE ruler_id=?", (str(user_id),)).fetchone()
            if not country:
                raise GameError("ابتدا کشور انتخاب کنید.")
            old = c.execute("SELECT quantity FROM buildings WHERE country_id=? AND building_key=?",
                            (country["id"], key)).fetchone()
            old_qty = old["quantity"] if old else 0
            if key in ("power_plant", "water_facility", "gas_facility") and old_qty + quantity > 1:
                raise GameError("از این تأسیسات فقط یک عدد مجاز است.")
            cost = price * quantity
            if country["money"] < cost:
                raise GameError("سکه کافی نیست.")
            c.execute("UPDATE countries SET money=money-? WHERE id=?", (cost, country["id"]))
            c.execute("""INSERT INTO buildings VALUES(?,?,?)
                ON CONFLICT(country_id,building_key)
                DO UPDATE SET quantity=quantity+excluded.quantity""",
                (country["id"], key, quantity))
            if key in ("power_plant", "water_facility", "gas_facility"):
                c.execute("UPDATE countries SET satisfaction=MIN(100,satisfaction+3) WHERE id=?",
                          (country["id"],))

    def build_production(self, user_id, key, quantity=1):
        if key not in PRODUCTION_BUILDINGS or quantity < 1:
            raise GameError("ساختمان یا تعداد نامعتبر است.")
        _, price, _, _ = PRODUCTION_BUILDINGS[key]
        with self.transaction() as c:
            country = c.execute("SELECT * FROM countries WHERE ruler_id=?", (str(user_id),)).fetchone()
            if not country:
                raise GameError("ابتدا کشور انتخاب کنید.")
            cost = price * quantity
            if country["money"] < cost:
                raise GameError("سکه کافی نیست.")
            c.execute("UPDATE countries SET money=money-? WHERE id=?", (cost, country["id"]))
            c.execute("""INSERT INTO production_buildings VALUES(?,?,?)
                ON CONFLICT(country_id,building_key)
                DO UPDATE SET quantity=quantity+excluded.quantity""",
                (country["id"], key, quantity))

    def set_tax(self, user_id, rate):
        if rate not in (0, 10, 20, 30, 40, 50):
            raise GameError("نرخ مالیات نامعتبر است.")
        with self.transaction() as c:
            row = c.execute("SELECT id,tax_rate FROM countries WHERE ruler_id=?",
                            (str(user_id),)).fetchone()
            if not row:
                raise GameError("ابتدا کشور انتخاب کنید.")
            # هر ۱۰٪ مالیات، ۲ واحد درصد رضایت کم می‌کند؛ فقط اختلاف نرخ جدید اعمال می‌شود.
            delta = max(0, rate - row["tax_rate"]) / 10 * 2
            c.execute("UPDATE countries SET tax_rate=?,satisfaction=MAX(0,satisfaction-?) WHERE id=?",
                      (rate, delta, row["id"]))

    def process_economy(self, now=None):
        """درآمد ساختمان‌ها، مالیات و تولید منابع را بر اساس ساعت‌های کامل اجرا می‌کند."""
        now = int(now or time.time())
        with self.transaction() as c:
            tick = c.execute("SELECT value FROM game_state WHERE key='last_tick'").fetchone()
            last = int(tick["value"])
            hours = max(0, (now - last) // 3600)
            if not hours:
                return 0
            countries = c.execute(
                "SELECT id,population,tax_rate FROM countries WHERE ruler_id IS NOT NULL"
            ).fetchall()
            for country in countries:
                cid = country["id"]
                income = 0
                for b in c.execute("SELECT building_key,quantity FROM buildings WHERE country_id=?",
                                   (cid,)).fetchall():
                    income += INCOME_BUILDINGS[b["building_key"]][2] * b["quantity"]
                income += int((country["population"] / 1_000_000) *
                              (country["tax_rate"] / 10) * 1000)
                c.execute("UPDATE countries SET money=money+? WHERE id=?", (income * hours, cid))
                for b in c.execute(
                    "SELECT building_key,quantity FROM production_buildings WHERE country_id=?",
                    (cid,)).fetchall():
                    _, _, resource, output = PRODUCTION_BUILDINGS[b["building_key"]]
                    c.execute("""UPDATE resources SET amount=amount+?
                        WHERE country_id=? AND resource_key=?""",
                        (output * b["quantity"] * hours, cid, resource))
            c.execute("UPDATE game_state SET value=? WHERE key='last_tick'",
                      (str(last + hours * 3600),))
            return hours

    def summary(self, user_id):
        country = self.my_country(user_id)
        if not country:
            return "هنوز کشوری انتخاب نکرده‌اید."
        with self.db() as c:
            resources = c.execute("SELECT * FROM resources WHERE country_id=?",
                                  (country["id"],)).fetchall()
            buildings = c.execute("SELECT * FROM buildings WHERE country_id=?",
                                  (country["id"],)).fetchall()
        lines = [
            f"🏳️ کشور: {country['name']}",
            f"🪙 خزانه: {country['money']:,}",
            f"👥 جمعیت: {country['population']:,}",
            f"🙂 رضایت مردم: {country['satisfaction']:.1f}٪",
            f"📊 مالیات: {country['tax_rate']}٪", "", "📦 منابع:"
        ]
        lines += [f"• {RESOURCES[r['resource_key']]}: {r['amount']:,}" for r in resources]
        lines += ["", "🏗 ساختمان‌ها:"]
        lines += [f"• {INCOME_BUILDINGS[b['building_key']][0]}: {b['quantity']}"
                  for b in buildings] or ["• هنوز ساختمانی ساخته نشده است."]
        return "\n".join(lines)


def main():
    game = Game()
    print("WORLD WAR: NEW ERA — هسته اولیه آماده است.")
    print("Database:", Path(game.db_path).resolve())
    print("کشورها را با Game.add_country(...) به فهرست اولیه اضافه کنید.")
    print("این نسخه هنوز به پیام‌رسان بله متصل نیست.")

if __name__ == "__main__":
    main()
