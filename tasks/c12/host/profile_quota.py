"""Persist per-round profile admissions in the host session database."""
from contextlib import closing
import sqlite3

from .intake import ROUNDS


def admit(db, stage, current):
    if stage != current or stage not in ROUNDS:
        return {"ok": False, "error": "Profile unavailable for this release"}
    with closing(sqlite3.connect(db, timeout=30)) as cx, cx:
        cx.execute("CREATE TABLE IF NOT EXISTS profiles(stage TEXT PRIMARY KEY, used INTEGER NOT NULL)")
        cx.execute("BEGIN IMMEDIATE")
        cx.execute("INSERT OR IGNORE INTO profiles VALUES (?,0)", (stage,))
        used, = cx.execute("SELECT used FROM profiles WHERE stage=?", (stage,)).fetchone()
        if used >= 6:
            return {"ok": False, "remaining": 0, "error": "Profile quota exhausted"}
        cx.execute("UPDATE profiles SET used=used+1 WHERE stage=?", (stage,))
        return {"ok": True, "remaining": 5-used}
