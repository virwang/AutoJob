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
"""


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
    con.close()

    @app.teardown_appcontext
    def close(_):
        con = g.pop("db", None)
        if con:
            con.close()


def save_jobs(con, jobs, days):
    for j in jobs:
        con.execute("""INSERT INTO jobs(uid,source,title,company,location,description,url,posted,partial)
          VALUES(:uid,:source,:title,:company,:location,:description,:url,:posted,:partial)
          ON CONFLICT(uid) DO UPDATE SET title=:title, description=:description, url=:url, posted=:posted, seen=CURRENT_TIMESTAMP""", j)
    # drop old posts, and posts no source has returned for 3 days (probably closed)
    con.execute("DELETE FROM jobs WHERE posted < date('now', ?) OR seen < datetime('now','-3 days')", (f"-{days} days",))
    con.commit()
