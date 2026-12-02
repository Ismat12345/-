"""SQLite ombori: o'yinchi, statlar, kundalik yozuvlar, questlar, xususiyatlar, panellar, suhbat tarixi."""
import json
import sqlite3
from datetime import date, datetime, timedelta

STATS = ["STR", "INT", "AGI", "VIT", "SENSE"]
STAT_NAMES = {
    "STR": "Sog'liq va kuch",
    "INT": "Bilim",
    "AGI": "Bajarish tezligi",
    "VIT": "Moliya",
    "SENSE": "O'zini boshqarish",
}
RANKS = [("E", 1), ("D", 10), ("C", 20), ("B", 35), ("A", 55), ("S", 80)]

DAILY_DEFAULTS = [
    ("STR", 20, "20 otjimaniya + 20 o'tirib-turish + 20 press + 20 daqiqa yurish"),
    ("INT", 20, "1 soat o'qish (MikroTik / Linux / Virtualizatsiya)"),
    ("AGI", 20, "Kunning eng muhim bitta ishi bajarildi"),
    ("VIT", 20, "Xarajat yozildi, limitdan oshmadim"),
    ("SENSE", 20, "5 vaqt namoz, 23:00 da uyqu"),
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (user_id INTEGER PRIMARY KEY, name TEXT, xp INTEGER DEFAULT 0, created TEXT);
CREATE TABLE IF NOT EXISTS stats (user_id INTEGER, stat TEXT, value INTEGER DEFAULT 10, PRIMARY KEY (user_id, stat));
CREATE TABLE IF NOT EXISTS logs (id INTEGER PRIMARY KEY, user_id INTEGER, ts TEXT, text TEXT, mood TEXT);
CREATE TABLE IF NOT EXISTS quests (id INTEGER PRIMARY KEY, user_id INTEGER, title TEXT, stat TEXT, xp INTEGER,
    daily INTEGER DEFAULT 0, done_date TEXT, active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS traits (id INTEGER PRIMARY KEY, user_id INTEGER, kind TEXT, text TEXT, evidence TEXT, ts TEXT);
CREATE TABLE IF NOT EXISTS panels (user_id INTEGER, name TEXT, spec TEXT, ts TEXT, PRIMARY KEY (user_id, name));
CREATE TABLE IF NOT EXISTS history (id INTEGER PRIMARY KEY, user_id INTEGER, role TEXT, content TEXT, ts TEXT);
CREATE TABLE IF NOT EXISTS streak_days (user_id INTEGER, day TEXT, PRIMARY KEY (user_id, day));
CREATE TABLE IF NOT EXISTS quest_done (user_id INTEGER, quest_id INTEGER, stat TEXT, day TEXT);
"""


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def today() -> str:
    return datetime.now().date().isoformat()


def xp_needed(level: int) -> int:
    return 100 + 20 * (level - 1)


def level_from_xp(xp: int) -> tuple[int, int, int]:
    """(level, joriy darajadagi XP, keyingi darajaga kerak XP)"""
    level = 1
    while xp >= xp_needed(level):
        xp -= xp_needed(level)
        level += 1
    return level, xp, xp_needed(level)


def rank_of(level: int) -> str:
    rank = RANKS[0][0]
    for name, min_level in RANKS:
        if level >= min_level:
            rank = name
    return rank


class Store:
    def __init__(self, path: str):
        self.con = sqlite3.connect(path, check_same_thread=False)
        self.con.row_factory = sqlite3.Row
        self.con.executescript(SCHEMA)

    def ensure_player(self, user_id: int, name: str) -> None:
        if self.con.execute("SELECT 1 FROM players WHERE user_id=?", (user_id,)).fetchone():
            return
        with self.con:
            self.con.execute("INSERT INTO players VALUES (?,?,0,?)", (user_id, name, now()))
            self.con.executemany("INSERT INTO stats VALUES (?,?,10)", [(user_id, s) for s in STATS])
            self.con.executemany(
                "INSERT INTO quests (user_id, title, stat, xp, daily) VALUES (?,?,?,?,1)",
                [(user_id, title, stat, xp) for stat, xp, title in DAILY_DEFAULTS],
            )

    def player_ids(self) -> list[int]:
        return [r["user_id"] for r in self.con.execute("SELECT user_id FROM players")]

    # --- status ---
    def status(self, user_id: int) -> dict:
        p = self.con.execute("SELECT * FROM players WHERE user_id=?", (user_id,)).fetchone()
        stats = {r["stat"]: r["value"] for r in self.con.execute("SELECT stat, value FROM stats WHERE user_id=?", (user_id,))}
        level, cur, need = level_from_xp(p["xp"])
        return {"name": p["name"], "xp": p["xp"], "level": level, "cur": cur, "need": need,
                "rank": rank_of(level), "stats": stats, "streak": self.streak(user_id)}

    def add_xp(self, user_id: int, amount: int) -> tuple[int, int]:
        before = self.status(user_id)["level"]
        with self.con:
            self.con.execute("UPDATE players SET xp = MAX(0, xp + ?) WHERE user_id=?", (amount, user_id))
        return before, self.status(user_id)["level"]

    def change_stat(self, user_id: int, stat: str, delta: int) -> int:
        stat = stat.upper()
        if stat not in STATS:
            raise ValueError(f"Noma'lum stat: {stat}")
        delta = max(-3, min(3, delta))  # bir urinishda keskin o'zgarish yo'q
        with self.con:
            self.con.execute("UPDATE stats SET value = MAX(1, MIN(100, value + ?)) WHERE user_id=? AND stat=?",
                             (delta, user_id, stat))
        return self.con.execute("SELECT value FROM stats WHERE user_id=? AND stat=?", (user_id, stat)).fetchone()[0]

    # --- kundalik yozuvlar ---
    def add_log(self, user_id: int, text: str, mood: str = "") -> int:
        with self.con:
            cur = self.con.execute("INSERT INTO logs (user_id, ts, text, mood) VALUES (?,?,?,?)", (user_id, now(), text, mood))
        return cur.lastrowid

    def recent_logs(self, user_id: int, limit: int = 30) -> list[dict]:
        rows = self.con.execute("SELECT ts, text, mood FROM logs WHERE user_id=? ORDER BY id DESC LIMIT ?", (user_id, limit))
        return [dict(r) for r in rows][::-1]

    # --- questlar ---
    def quests(self, user_id: int) -> list[dict]:
        rows = self.con.execute("SELECT * FROM quests WHERE user_id=? AND active=1 ORDER BY daily DESC, id", (user_id,))
        t = today()
        return [{**dict(r), "done": r["done_date"] == t if r["daily"] else r["done_date"] is not None} for r in rows]

    def add_quest(self, user_id: int, title: str, stat: str, xp: int, daily: bool) -> int:
        stat = stat.upper() if stat.upper() in STATS else "AGI"
        xp = max(5, min(200, xp))
        with self.con:
            cur = self.con.execute("INSERT INTO quests (user_id, title, stat, xp, daily) VALUES (?,?,?,?,?)",
                                   (user_id, title, stat, xp, int(daily)))
        return cur.lastrowid

    def complete_quest(self, user_id: int, quest_id: int) -> dict:
        q = self.con.execute("SELECT * FROM quests WHERE id=? AND user_id=? AND active=1", (quest_id, user_id)).fetchone()
        if not q:
            raise ValueError("Bunday quest topilmadi")
        done = q["done_date"] == today() if q["daily"] else q["done_date"] is not None
        if done:
            raise ValueError("Bu quest allaqachon bajarilgan")
        with self.con:
            self.con.execute("UPDATE quests SET done_date=? WHERE id=?", (today(), quest_id))
            self.con.execute("INSERT INTO quest_done VALUES (?,?,?,?)", (user_id, quest_id, q["stat"], today()))
            if not q["daily"]:
                self.con.execute("UPDATE quests SET active=0 WHERE id=?", (quest_id,))
        bonus = 0
        dailies = [x for x in self.quests(user_id) if x["daily"]]
        if q["daily"] and dailies and all(x["done"] for x in dailies):
            bonus = 40
            with self.con:
                self.con.execute("INSERT OR IGNORE INTO streak_days VALUES (?,?)", (user_id, today()))
        before, after = self.add_xp(user_id, q["xp"] + bonus)
        if self.con.execute("SELECT COUNT(*) FROM quest_done WHERE user_id=? AND stat=?",
                            (user_id, q["stat"])).fetchone()[0] % 5 == 0:
            self.change_stat(user_id, q["stat"], 1)  # har 5 bajarilishda stat +1
        return {"title": q["title"], "xp": q["xp"], "bonus": bonus, "level_before": before, "level_after": after}

    def streak(self, user_id: int) -> int:
        """Kunlik questlarning hammasi bajarilgan ketma-ket kunlar (bugun yoki kechadan sanab)."""
        days = {r["day"] for r in self.con.execute("SELECT day FROM streak_days WHERE user_id=?", (user_id,))}
        d = date.today()
        if d.isoformat() not in days:
            d -= timedelta(days=1)
        n = 0
        while d.isoformat() in days:
            n += 1
            d -= timedelta(days=1)
        return n

    def missed_yesterday(self, user_id: int) -> bool:
        y = (date.today() - timedelta(days=1)).isoformat()
        started = self.con.execute("SELECT created FROM players WHERE user_id=?", (user_id,)).fetchone()["created"][:10]
        return started < y and not self.con.execute(
            "SELECT 1 FROM streak_days WHERE user_id=? AND day=?", (user_id, y)).fetchone()

    # --- kuchli / zaif tomonlar ---
    def add_trait(self, user_id: int, kind: str, text: str, evidence: str) -> int:
        kind = "strength" if kind.lower().startswith("s") or kind.lower().startswith("k") else "weakness"
        with self.con:
            cur = self.con.execute("INSERT INTO traits (user_id, kind, text, evidence, ts) VALUES (?,?,?,?,?)",
                                   (user_id, kind, text, evidence, now()))
        return cur.lastrowid

    def traits(self, user_id: int, kind: str | None = None) -> list[dict]:
        if kind:
            rows = self.con.execute("SELECT * FROM traits WHERE user_id=? AND kind=? ORDER BY id", (user_id, kind))
        else:
            rows = self.con.execute("SELECT * FROM traits WHERE user_id=? ORDER BY id", (user_id,))
        return [dict(r) for r in rows]

    def delete_trait(self, user_id: int, trait_id: int) -> bool:
        with self.con:
            return self.con.execute("DELETE FROM traits WHERE id=? AND user_id=?", (trait_id, user_id)).rowcount > 0

    # --- panellar ---
    def save_panel(self, user_id: int, name: str, spec: dict) -> None:
        with self.con:
            self.con.execute("INSERT OR REPLACE INTO panels VALUES (?,?,?,?)",
                             (user_id, name.strip().lower(), json.dumps(spec, ensure_ascii=False), now()))

    def panel(self, user_id: int, name: str) -> dict | None:
        r = self.con.execute("SELECT spec FROM panels WHERE user_id=? AND name=?", (user_id, name.strip().lower())).fetchone()
        return json.loads(r["spec"]) if r else None

    def panels(self, user_id: int) -> list[str]:
        return [r["name"] for r in self.con.execute("SELECT name FROM panels WHERE user_id=? ORDER BY ts", (user_id,))]

    def delete_panel(self, user_id: int, name: str) -> bool:
        with self.con:
            return self.con.execute("DELETE FROM panels WHERE user_id=? AND name=?", (user_id, name.strip().lower())).rowcount > 0

    # --- suhbat tarixi (Claude uchun) ---
    def add_history(self, user_id: int, role: str, content: str) -> None:
        with self.con:
            self.con.execute("INSERT INTO history (user_id, role, content, ts) VALUES (?,?,?,?)", (user_id, role, content, now()))

    def history(self, user_id: int, limit: int = 20) -> list[dict]:
        rows = self.con.execute("SELECT role, content FROM history WHERE user_id=? ORDER BY id DESC LIMIT ?", (user_id, limit))
        msgs = [{"role": r["role"], "content": r["content"]} for r in rows][::-1]
        while msgs and msgs[0]["role"] != "user":  # tarix doim foydalanuvchi xabaridan boshlansin
            msgs.pop(0)
        return msgs
