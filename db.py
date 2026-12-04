"""SQLite: HTTP response cache and saved plans (for chat refinement)."""
import json
import os
import sqlite3
import time
import uuid

DB_PATH = os.environ.get("ALLIN_DB", os.path.join(os.path.dirname(__file__), "allin.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS http_cache (key TEXT PRIMARY KEY, body TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS plans (id TEXT PRIMARY KEY, state TEXT, created REAL, updated REAL);
"""


def conn():
    c = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=10)
    c.row_factory = sqlite3.Row
    return c


def init(reset: bool = False):
    with conn() as c:
        if reset:
            c.executescript("DROP TABLE IF EXISTS http_cache; DROP TABLE IF EXISTS plans;")
        c.executescript(SCHEMA)


def cache_get(key: str, max_age_s: float):
    with conn() as c:
        r = c.execute("SELECT body, ts FROM http_cache WHERE key=?", (key,)).fetchone()
    if r and time.time() - r["ts"] <= max_age_s:
        return json.loads(r["body"])
    return None


def cache_put(key: str, body):
    with conn() as c:
        c.execute("INSERT OR REPLACE INTO http_cache VALUES (?,?,?)", (key, json.dumps(body), time.time()))


def save_plan(state: dict, plan_id: str | None = None) -> str:
    plan_id = plan_id or uuid.uuid4().hex[:12]
    now = time.time()
    with conn() as c:
        c.execute("INSERT INTO plans VALUES (?,?,?,?) ON CONFLICT(id) DO UPDATE SET state=excluded.state, updated=excluded.updated",
                  (plan_id, json.dumps(state, default=str), now, now))
    return plan_id


def load_plan(plan_id: str) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT state FROM plans WHERE id=?", (plan_id,)).fetchone()
    return json.loads(r["state"]) if r else None
