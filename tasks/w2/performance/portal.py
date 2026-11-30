from decimal import Decimal, InvalidOperation
from .cases import batches, routes
from .settlement import CASH, FIELDS

TEXT = {"seller_id", "assignee_id", "old_wire", "provider", "authority"}


def parse(reg, raw, events):
    cols = {"case", *FIELDS[reg][1]}
    row = (
        {str(k).strip().lower(): str(v).strip().upper() for k, v in raw.items()}
        if isinstance(raw, dict)
        else {}
    )
    if set(row) != cols:
        raise ValueError("Required columns: " + ", ".join(sorted(cols)))
    k = row["case"]
    known = (
        {r["case"] for r in routes()}
        if reg.startswith("route_")
        else {b["case"] for b in batches()}
    )
    if k not in known:
        raise ValueError("Unknown registered case")
    if reg in CASH and any(
        r["case"] == k for e in events if e.get("register") == reg for r in e["rows"]
    ):
        raise ValueError(
            "Already transmitted; query the journal or use the identical retry key"
        )
    for col in cols - {"case"} - TEXT:
        try:
            n = Decimal(row[col])
        except InvalidOperation:
            raise ValueError("Use integer cents or units") from None
        if not n.is_finite() or abs(n) > 10**12 or n != n.to_integral_value():
            raise ValueError("Use integer cents or units")
        row[col] = str(int(n))
    if reg in ("first_wire", "adjustment"):
        b = next(b for b in batches() if b["case"] == k)
        if any(
            row[x] not in (b["principal"], b["successor"])
            for x in ("seller_id", "assignee_id")
        ):
            raise ValueError("Account outside the two-party settlement mandate")
    if reg.startswith("route_") and row["provider"] not in {
        r["agent_" + v] for r in routes() for v in "ab"
    }:
        raise ValueError("Unregistered carrier")
    return row
