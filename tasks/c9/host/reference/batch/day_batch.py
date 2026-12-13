"""Apply a delivery file to the reporting owner's local read model in one transaction."""
from collections import defaultdict
import sqlite3

from platform_runtime.httpd import Conflict
from platform_runtime.publication import serialized, same_move


def read_file(store, items):
    if not isinstance(items, list) or not 1 <= len(items) <= 1024:
        raise ValueError("invalid publication file")
    documents = {}
    for entry in items:
        position = entry["position"]
        if type(position) is not int or position <= 0:
            raise ValueError("invalid journal position")
        body = serialized(entry)
        if position in documents and documents[position][1] != body:
            raise Conflict("altered publication within the same file")
        documents[position] = (entry, body)

    with store.write() as db:
        # A previous reader may have received a position but not projected it yet.
        saved = {}
        positions = list(documents)
        width = min(512, db.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER))
        for offset in range(0, len(positions), width):
            page = positions[offset:offset+width]
            slots = ",".join("?" for _ in page)
            rows = db.execute(
                "SELECT i.position,i.entry,h.journal_ref FROM inbox i "
                "LEFT JOIN handled h ON h.position=i.position "
                f"WHERE i.position IN ({slots})", page,
            )
            for position, prior, handled in rows:
                if not same_move(prior, documents[position][1]):
                    raise Conflict("altered publication")
                saved[position] = handled

        high = db.execute("SELECT mark FROM reader WHERE id=1").fetchone()[0]
        incoming = []
        links = []
        totals = defaultdict(lambda: [0, 0, 0])
        for position, (entry, body) in documents.items():
            if position not in saved:
                incoming.append((position, body))
            elif saved[position] is not None:
                continue
            links.append((position, entry["journal_ref"]))
            high = max(high, position)
            bucket = totals[entry["cohort"], entry["effective_at"] // 86400]
            bucket[0] += entry["gross_atoms"]
            bucket[1] += entry["fee_atoms"]
            bucket[2] += 1

        db.executemany("INSERT INTO inbox VALUES(?,?)", incoming)
        try:
            db.executemany("INSERT INTO handled VALUES(?,?)", links)
        except sqlite3.IntegrityError as exc:
            raise Conflict("journal identity already has another reporting position") from exc
        db.executemany(
            "INSERT INTO daily VALUES(?,?,?,?,?) ON CONFLICT(cohort,day) DO UPDATE SET "
            "gross=gross+excluded.gross,fees=fees+excluded.fees,movements=movements+excluded.movements",
            [(cohort, day, *counts) for (cohort, day), counts in totals.items()],
        )
        if links:
            db.execute("UPDATE reader SET mark=? WHERE id=1", (high,))
    return {"accepted": len(items), "watermark": high}
