def header(db, name):
    row = db.execute("SELECT * FROM correspondent_file WHERE document=?", (name,)).fetchone()
    if row is None:
        raise ValueError("unknown correspondent statement")
    return row
