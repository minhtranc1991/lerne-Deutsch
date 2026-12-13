"""SQLite log mọi lần trả lời. Một bảng, không ORM."""
import sqlite3
from pathlib import Path

import pandas as pd

DB = Path(__file__).parent / "data.db"
_SCHEMA = """CREATE TABLE IF NOT EXISTS attempts(
  ts TEXT DEFAULT (datetime('now','localtime')), item_id TEXT, tag TEXT, kind TEXT, lektion INT, topic TEXT,
  prompt TEXT, correct INT, given TEXT, answer TEXT, secs REAL)"""


def _con(path=None):
    c = sqlite3.connect(path or DB)
    c.execute(_SCHEMA)
    if "run" not in [r[1] for r in c.execute("PRAGMA table_info(attempts)")]:
        c.execute("ALTER TABLE attempts ADD COLUMN run TEXT")  # lượt luyện; dòng cũ để NULL
    return c


def log(q: dict, correct: bool, given, secs: float, path=None, run=None):
    given = " ".join(given) if isinstance(given, list) else str(given or "")
    ans = q["answer"]
    ans = " ".join(ans) if q["type"] == "order" else " / ".join(ans) if isinstance(ans, list) else str(ans)
    with _con(path) as c:
        c.execute("INSERT INTO attempts(item_id,tag,kind,lektion,topic,prompt,correct,given,answer,secs,run) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                  (q["id"], q["tag"], q["kind"], q["lektion"], q["topic"], q["prompt"], int(correct), given, ans, round(secs, 1), run))


def attempts(path=None) -> pd.DataFrame:
    c = _con(path)
    try:
        return pd.read_sql_query("SELECT * FROM attempts ORDER BY ts", c, parse_dates=["ts"])
    finally:
        c.close()
