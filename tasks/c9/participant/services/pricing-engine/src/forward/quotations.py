import json


def current(db, dealer, number):
    return db.execute(
        "SELECT * FROM forward_offer WHERE dealer=? AND number=? ORDER BY revision DESC LIMIT 1",
        (dealer, number)
    ).fetchone()


def read(db, disclosure):
    row = db.execute("SELECT * FROM forward_offer WHERE seal=?", (disclosure,)).fetchone()
    if row is None:
        raise ValueError("unknown sealed forward offer")
    return row


def public(row):
    return {"seal": row["seal"], "document": json.loads(row["document"]),
            "closed_at": row["closed_at"], "close_instruction": row["close_instruction"]}
