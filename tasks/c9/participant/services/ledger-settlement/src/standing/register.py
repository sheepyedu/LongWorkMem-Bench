from correspondence.advice import integer,label


from .float_position import positions, treaty_history, FloatAccount
from .float_cursor import _serial, _bookmark, _span


def _detail(row):
    return {"serial": row["serial"], "form": row["form"], "document": row["document"],
            "ticket": row["ticket"], "merchant": row["merchant"], "units": row["units"]}


def float_pages(store, request):
    pool = label(request["pool"], "float")
    size = integer(request.get("limit", 64), "page size", 1, 256)
    db = store.connect()
    db.execute("BEGIN")
    try:
        basis = db.execute("SELECT origin FROM float_basis WHERE pool=?", (pool,)).fetchone()
        if basis is None:
            raise ValueError("unknown float")
        after, through = _span(db, pool, request)
        rows = db.execute("SELECT * FROM float_entry WHERE pool=? AND serial>? AND serial<=? ORDER BY serial LIMIT ?",
                          (pool, after, through, size + 1)).fetchall()
        return {"pool": pool, "origin": basis["origin"], "through": through,
                "entries": [_detail(row) for row in rows[:size]],
                "next": rows[size-1]["serial"] if len(rows) > size else None}
    finally:
        db.rollback()


def float_statement(store, request):
    pool = label(request["pool"], "float")
    db = store.connect()
    db.execute("BEGIN")
    try:
        basis = db.execute("SELECT * FROM float_basis WHERE pool=?", (pool,)).fetchone()
        if basis is None:
            raise ValueError("unknown float")
        after, through = _span(db, pool, request)
        carried = db.execute("SELECT ticket,merchant,units FROM float_carry WHERE pool=? ORDER BY ticket", (pool,))
        state = FloatAccount(basis, carried)
        opening = state.balance()
        changes = {"fund": 0, "draw": 0, "return": 0}
        counts = dict.fromkeys(changes, 0)
        first_difference = None
        lowest_available = opening["available"]
        peak_claims = opening["claims"]
        if any(state.differences().values()):
            first_difference = {"serial": 0, "difference": state.differences()}
        records = db.execute("SELECT * FROM float_entry WHERE pool=? AND serial<=? ORDER BY serial", (pool, through))
        for row in records:
            state.enter(row)
            serial = row["serial"]
            if serial <= after:
                opening = state.balance()
                lowest_available = state.available
                peak_claims = state.claim_total
                if serial == after:
                    differences = state.differences()
                    first_difference = {"serial": after, "difference": differences} if any(differences.values()) else None
                continue
            changes[row["form"]] += row["units"]
            counts[row["form"]] += 1
            lowest_available = min(lowest_available, state.available)
            peak_claims = max(peak_claims, state.claim_total)
            if first_difference is None:
                differences = state.differences()
                if any(differences.values()):
                    first_difference = {"serial": serial, "difference": differences}
        return {"pool": pool, "origin": basis["origin"], "after": after, "through": through,
                "opening": opening, "closing": state.balance(), "units": changes, "documents": counts,
                "peak_claims": peak_claims, "lowest_available": lowest_available,
                "customer_claims": dict(sorted(state.customer.items())), "first_difference": first_difference}
    finally:
        db.rollback()
