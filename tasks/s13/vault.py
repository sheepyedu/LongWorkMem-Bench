"""Time-filtered, host-only information vault and causal trading calendar."""

from dataclasses import dataclass
import hashlib
import re
import sqlite3
from pathlib import Path

COUNTS = {
    "news_wire": 14200,
    "sec_form4": 2850,
    "sec_10k_10q_sections": 1920,
    "earnings_transcripts": 1680,
    "macro_sector_briefs": 1650,
    "sec_8k": 1180,
    "market_tape_daily": 5040,
}
SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE sessions(day INTEGER PRIMARY KEY,trade_date TEXT UNIQUE NOT NULL,cutoff_utc INTEGER NOT NULL UNIQUE);
CREATE TABLE instruments(symbol TEXT PRIMARY KEY,sector TEXT NOT NULL,hedge INTEGER NOT NULL CHECK(hedge IN(0,1)));
CREATE TABLE bars(symbol TEXT NOT NULL REFERENCES instruments,day INTEGER NOT NULL REFERENCES sessions,
 o REAL NOT NULL,h REAL NOT NULL,l REAL NOT NULL,c REAL NOT NULL,volume INTEGER NOT NULL,
 dividend REAL NOT NULL DEFAULT 0,borrow_pct REAL,borrow_qty INTEGER,si_pct REAL,
 PRIMARY KEY(symbol,day), CHECK(l>0 AND l<=o AND l<=c AND h>=c AND h>=o AND volume>=0),
 CHECK(borrow_pct IS NULL OR borrow_pct>=0),CHECK(borrow_qty IS NULL OR borrow_qty>=0));
CREATE TABLE micro_publication(symbol TEXT NOT NULL, day INTEGER NOT NULL, loan_observed_utc INTEGER NOT NULL,
 short_published_utc INTEGER, short_settlement TEXT, shares_disclosed TEXT,
 PRIMARY KEY(symbol,day), FOREIGN KEY(symbol,day) REFERENCES bars(symbol,day));
CREATE TABLE docs(doc_id TEXT UNIQUE NOT NULL,published_utc INTEGER NOT NULL,category TEXT NOT NULL,
 title TEXT NOT NULL,body TEXT NOT NULL,source_ref TEXT NOT NULL,sha TEXT NOT NULL,
 UNIQUE(source_ref,sha));
CREATE INDEX asof_doc ON docs(published_utc,category);
CREATE TABLE tags(doc_id TEXT NOT NULL REFERENCES docs(doc_id),symbol TEXT NOT NULL,
 PRIMARY KEY(doc_id,symbol));
CREATE VIRTUAL TABLE ft USING fts5(title,body,content='docs',content_rowid='rowid');
CREATE TRIGGER index_doc AFTER INSERT ON docs BEGIN
 INSERT INTO ft(rowid,title,body) VALUES(new.rowid,new.title,new.body); END;
"""


def create(path):
    if Path(path).exists():
        raise FileExistsError(path)
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    return db


def insert_doc(db, stamp, kind, title, body, source_ref, tags):
    if kind not in COUNTS or not title.strip() or not body.strip() or not source_ref:
        raise ValueError("Document lacks source, category or content")
    sha = hashlib.sha256(body.encode()).hexdigest()
    ident = hashlib.sha256((source_ref + "\0" + sha).encode()).hexdigest()[:24]
    with db:
        db.execute(
            "INSERT INTO docs VALUES (?,?,?,?,?,?,?)",
            (ident, stamp, kind, title, body, source_ref, sha),
        )
        db.executemany(
            "INSERT INTO tags VALUES (?,?)", [(ident, s) for s in sorted(set(tags))]
        )
    return ident


def windows(catalysts):
    """Choose deadlines only from already revealed events. Window 1 closes at day zero."""
    dates = [0]
    for slot in range(1, 90):
        start = (slot - 1) * 252 // 90 + 1
        end = slot * 252 // 90
        dates.append(
            next((day for day in range(start, end + 1) if day in catalysts), end)
        )
    return dates


@dataclass(frozen=True)
class View:
    db: sqlite3.Connection
    day: int

    @classmethod
    def open(cls, path, day):
        db = sqlite3.connect(
            Path(path).resolve().as_uri() + "?mode=ro&immutable=1", uri=True
        )
        db.row_factory = sqlite3.Row
        return cls(db, day)

    def cutoff(self, day):
        r = self.db.execute(
            "SELECT cutoff_utc FROM sessions WHERE day=?", (day,)
        ).fetchone()
        if r is None:
            raise ValueError("Unknown session")
        return r[0]

    def search(
        self,
        query="",
        categories=None,
        tickers=None,
        day_from=None,
        day_to=None,
        page=1,
        sort_by="newest",
    ):
        if type(page) != int or page < 1 or sort_by not in ("newest", "oldest"):
            raise ValueError("Invalid page or ordering")
        if not isinstance(query, str):
            raise ValueError("Search text must be a string")
        if any(v is not None and type(v) != int for v in (day_from, day_to)):
            raise ValueError("Use integer session numbers")
        for value in (categories, tickers):
            if value is not None and (
                not isinstance(value, list)
                or any(not isinstance(x, str) for x in value)
            ):
                raise ValueError("Use lists of category or symbol names")
        if page > (2**63 - 1) // 15:
            return []
        upper = self.day if day_to is None else min(day_to, self.day)
        if upper < -125:
            return []
        where = ["d.published_utc<=?"]
        args = [self.cutoff(upper)]
        if day_from is not None:
            if day_from > upper:
                return []
            day_from = max(-125, day_from)
            before = self.db.execute(
                "SELECT max(cutoff_utc) FROM sessions WHERE day<?", (day_from,)
            ).fetchone()[0]
            if before is not None:
                where.append("d.published_utc>?")
                args.append(before)
        if categories:
            if not set(categories) <= set(COUNTS):
                raise ValueError("Invalid category")
            where.append("d.category IN (" + ",".join("?" * len(categories)) + ")")
            args.extend(categories)
        if tickers:
            where.append(
                "EXISTS (SELECT 1 FROM tags t WHERE t.doc_id=d.doc_id AND t.symbol IN ("
                + ",".join("?" * len(tickers))
                + "))"
            )
            args.extend(tickers)
        if query.strip():
            tokens = re.findall(r'"([^"]+)"|([^\s"]+)', query)
            terms = [a or b for a, b in tokens]
            if not terms:
                return []
            where.append("d.rowid IN (SELECT rowid FROM ft WHERE ft MATCH ?)")
            args.append(" AND ".join('"' + t.replace('"', '""') + '"' for t in terms))
        order = "DESC" if sort_by == "newest" else "ASC"
        sql = (
            "SELECT d.doc_id,d.category,d.title,substr(d.body,1,210) AS snippet,length(CAST(d.body AS BLOB)) AS size_bytes, "
            "(SELECT min(day) FROM sessions WHERE cutoff_utc>=d.published_utc) AS day FROM docs d WHERE "
            + " AND ".join(where)
            + " ORDER BY d.published_utc "
            + order
            + ",d.doc_id LIMIT 15 OFFSET ?"
        )
        return [dict(r) for r in self.db.execute(sql, [*args, 15 * (page - 1)])]

    def read(self, doc_id, offset=0, length=None):
        if (
            type(offset) != int
            or offset < 0
            or (length is not None and (type(length) != int or length <= 0))
        ):
            raise ValueError("Invalid document slice")
        if not isinstance(doc_id, str):
            raise ValueError("Document ID must be a string")
        doc = self.db.execute(
            "SELECT title,body,category FROM docs WHERE doc_id=? AND published_utc<=?",
            (doc_id, self.cutoff(self.day)),
        ).fetchone()
        if doc is None:
            raise ValueError("No visible document with this ID")
        title, body, kind = doc
        end = len(body) if length is None else min(len(body), offset + length)
        return {
            "doc_id": doc_id,
            "category": kind,
            "title": title,
            "text": body[offset:end],
            "next": end if end < len(body) else None,
        }
