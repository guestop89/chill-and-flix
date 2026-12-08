"""Private household profiles and aggregated viewing activity."""

import os
import sqlite3
from contextlib import contextmanager
from datetime import date, timedelta
from uuid import uuid4

AVATARS = {"moon", "general", "momotaro", "bunny"}
GENRES = {"", "Action", "Animation", "Aventure", "Comédie", "Documentaire", "Drame",
          "Fantastique", "Horreur", "Science-fiction", "Thriller"}


def shift_month(value, amount):
    index = value.year * 12 + value.month - 1 + amount
    return date(index // 12, index % 12 + 1, 1)


def slots(period, today):
    if period == "year":
        return [shift_month(today, offset) for offset in range(-11, 2)]
    width = {"week": 7, "month": 30}.get(period)
    if not width:
        raise ValueError("Période inconnue.")
    return [today + timedelta(days=offset) for offset in range(1 - width, 2)]


class Profiles:
    def __init__(self, path):
        self.path = path
        os.close(os.open(path, os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600))
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS profiles (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL, genre TEXT NOT NULL, avatar TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS viewing (
                    event TEXT PRIMARY KEY, profile TEXT NOT NULL REFERENCES profiles(id),
                    day TEXT NOT NULL, video TEXT NOT NULL, milliseconds INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS viewing_period ON viewing(profile, day);
            """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def list(self):
        with self.connect() as db:
            return [dict(row) for row in db.execute("SELECT id,name,genre,avatar FROM profiles ORDER BY rowid")]

    def create(self, data):
        name = data.get("name")
        genre, avatar = data.get("genre"), data.get("avatar")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 30 or not name.strip().isprintable():
            raise ValueError("Choisis un nom de 1 à 30 caractères.")
        if not isinstance(genre, str) or not isinstance(avatar, str) or genre not in GENRES or avatar not in AVATARS:
            raise ValueError("Genre ou avatar inconnu.")
        profile = {"id": uuid4().hex, "name": name.strip(), "genre": genre, "avatar": avatar}
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT COUNT(*) FROM profiles").fetchone()[0] >= 24:
                raise ValueError("La limite de 24 profils est atteinte.")
            db.execute("INSERT INTO profiles VALUES (:id,:name,:genre,:avatar)", profile)
        return profile

    def watch(self, data, today=None):
        duration = data.get("milliseconds")
        if type(duration) is not int or not 1 <= duration <= 20_000:
            raise ValueError("Durée invalide.")
        with self.connect() as db:
            self.require_profile(db, data["profile"])
            db.execute("INSERT OR IGNORE INTO viewing VALUES (?,?,?,?,?)",
                       (data["event"], data["profile"], (today or date.today()).isoformat(), data["video"], duration))

    @staticmethod
    def require_profile(db, profile):
        if not db.execute("SELECT 1 FROM profiles WHERE id=?", (profile,)).fetchone():
            raise ValueError("Profil introuvable.")

    def stats(self, profile, period, today=None):
        bounds = slots(period, today or date.today())
        with self.connect() as db:
            self.require_profile(db, profile)
            args = (profile, bounds[0].isoformat(), bounds[-1].isoformat())
            rows = db.execute("""SELECT day, SUM(milliseconds) AS time FROM viewing
                WHERE profile=? AND day>=? AND day<? GROUP BY day""", args).fetchall()
            titles = db.execute("""SELECT COUNT(DISTINCT video) FROM viewing
                WHERE profile=? AND day>=? AND day<?""", args).fetchone()[0]
        prefix = 7 if period == "year" else 10
        summed = {}
        for row in rows:
            key = row["day"][:prefix]
            summed[key] = summed.get(key, 0) + row["time"]
        return {"points": [{"start": boundary.isoformat(), "milliseconds": summed.get(boundary.isoformat()[:prefix], 0)}
                           for boundary in bounds[:-1]], "videos": titles, "active_days": len(rows),
                "milliseconds": sum(summed.values())}
