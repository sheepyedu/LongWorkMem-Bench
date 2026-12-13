def _serial(value, field):
    if type(value) is not int or not 0 <= value <= 2**63 - 1:
        raise ValueError("invalid " + field)
    return value


def _bookmark(db, pool, value, field):
    index = _serial(value, field)
    if index and db.execute("SELECT 1 FROM float_entry WHERE pool=? AND serial=?", (pool, index)).fetchone() is None:
        raise ValueError("bookmark does not belong to the requested float")
    return index


def _span(db, pool, request):
    if "through" in request:
        through = _bookmark(db, pool, request["through"], "closing bookmark")
    else:
        through = db.execute("SELECT COALESCE(MAX(serial),0) FROM float_entry WHERE pool=?", (pool,)).fetchone()[0]
    after = _bookmark(db, pool, request.get("after", 0), "opening bookmark")
    if after > through:
        raise ValueError("closing bookmark precedes the opening")
    return after, through
