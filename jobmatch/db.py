import os
import sqlite3

from flask import current_app, g

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, password TEXT NOT NULL,
  plan TEXT NOT NULL DEFAULT 'free', skills TEXT NOT NULL DEFAULT '', title TEXT NOT NULL DEFAULT '',
  location TEXT NOT NULL DEFAULT '', created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, uid TEXT UNIQUE NOT NULL, source TEXT, title TEXT, company TEXT,
  location TEXT, description TEXT, url TEXT, posted TEXT, partial INTEGER, seen TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS tracked(user_id INTEGER REFERENCES users(id) ON DELETE CASCADE, uid TEXT,
  title TEXT, company TEXT, location TEXT, url TEXT, status TEXT, updated TEXT DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY(user_id, uid));
CREATE TABLE IF NOT EXISTS timeline(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  kind TEXT, title TEXT, org TEXT, start TEXT, "end" TEXT, details TEXT);
CREATE TABLE IF NOT EXISTS activity(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  uid TEXT, title TEXT, company TEXT, old_status TEXT, new_status TEXT, at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS activity_user ON activity(user_id, at);
CREATE TABLE IF NOT EXISTS resumes(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name TEXT, size INTEGER, data BLOB NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP);
"""


# personal details shown on the profile, with their longest length
PERSONAL = {"name": 100, "headline": 220, "home": 100, "phone": 40, "about": 2600, "languages": 300}


def connect(path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    con = sqlite3.connect(path, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con


def db():
    if "db" not in g:
        g.db = connect(current_app.config["DB_PATH"])
    return g.db


def init_app(app):
    con = connect(app.config["DB_PATH"])
    con.executescript(SCHEMA)
    have = [c["name"] for c in con.execute("PRAGMA table_info(users)")]
    for column, kind in [("consent", "TEXT"), ("verified", "INTEGER NOT NULL DEFAULT 0")] + [
            (c, "TEXT NOT NULL DEFAULT ''") for c in PERSONAL]:
        if column not in have:
            con.execute(f"ALTER TABLE users ADD COLUMN {column} {kind}")
    con.commit()
    # tracked jobs saved before the activity log existed get one starting entry, so the daily report has a past
    con.execute("""INSERT INTO activity(user_id,uid,title,company,old_status,new_status,at)
        SELECT user_id,uid,title,company,'',status,updated FROM tracked t
        WHERE NOT EXISTS (SELECT 1 FROM activity a WHERE a.user_id=t.user_id AND a.uid=t.uid)""")
    con.commit()
    con.close()

    @app.teardown_appcontext
    def close(_):
        con = g.pop("db", None)
        if con:
            con.close()


def save_timeline(con, user_id, entries):
    for e in entries:
        con.execute('INSERT INTO timeline(user_id,kind,title,org,start,"end",details) VALUES(?,?,?,?,?,?,?)',
                    (user_id, e["kind"], e["title"], e["org"], e["start"], e["end"], e["details"]))


def save_jobs(con, jobs, days):
    for j in jobs:
        con.execute("""INSERT INTO jobs(uid,source,title,company,location,description,url,posted,partial)
          VALUES(:uid,:source,:title,:company,:location,:description,:url,:posted,:partial)
          ON CONFLICT(uid) DO UPDATE SET title=:title, description=:description, url=:url, posted=:posted, seen=CURRENT_TIMESTAMP""", j)
    # drop old posts, and posts no source has returned for 3 days (probably closed)
    con.execute("DELETE FROM jobs WHERE posted < date('now', ?) OR seen < datetime('now','-3 days')", (f"-{days} days",))
    con.commit()


def log_activity(con, user_id, row, old_status, new_status, at=None):
    """One line per status change. This feeds the daily report."""
    con.execute("INSERT INTO activity(user_id,uid,title,company,old_status,new_status,at) "
                "VALUES(?,?,?,?,?,?,coalesce(?, CURRENT_TIMESTAMP))",
                (user_id, row["uid"], row["title"], row["company"], old_status or "", new_status or "", at))
