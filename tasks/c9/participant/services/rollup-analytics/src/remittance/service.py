"""Read-only merchant reserve analysis and immutable commercial-day advices."""
from dataclasses import dataclass
import json

from attribution.scope import name
from closebook.boundaries import Period
from platform_runtime.httpd import Conflict
from .bridge import calculate
from .policy import digest, encode, integer, register


from .advice_interval import AccountPeriod


def issue(store, data):
    scope = AccountPeriod.read(data)
    advice = name(data["advice"])
    with store.write() as db:
        row = db.execute("SELECT scope,summary FROM merchant_advice WHERE advice=?", (advice,)).fetchone()
        if row:
            if json.loads(row["scope"]) != scope.identity():
                raise Conflict("reserve advice already delivered for another account or period")
            return json.loads(row["summary"])
        totals, entries = calculate(db, scope)
        statement = {"advice": advice, "scope": scope.identity(), "lines": len(entries), "amounts": totals,
                     "detail_digest": digest(entries)}
        statement["seal"] = digest(statement)
        db.execute("INSERT INTO merchant_advice VALUES(?,?,?)",
                   (advice, encode(scope.identity()), encode(statement)))
        db.executemany("INSERT INTO merchant_advice_detail VALUES(?,?,?)",
                       ((advice, i, encode(row)) for i, row in enumerate(entries, 1)))
        return statement


def lines(store, data):
    advice = name(data["advice"])
    after = integer(data.get("after", 0), "advice cursor", 0, 2**63-1)
    limit = integer(data.get("limit", 100), "page size", 1, 250)
    db = store.connect()
    signed = db.execute("SELECT summary FROM merchant_advice WHERE advice=?", (advice,)).fetchone()
    if signed is None:
        raise ValueError("unknown reserve advice")
    summary = json.loads(signed[0])
    page = db.execute("SELECT ordinal,body FROM merchant_advice_detail WHERE advice=? AND ordinal>? "
                      "ORDER BY ordinal LIMIT ?", (advice, after, limit+1)).fetchall()
    return {"advice": advice, "seal": summary["seal"],
            "lines": [{"ordinal": r[0], **json.loads(r[1])} for r in page[:limit]],
            "next": page[limit-1][0] if len(page) > limit else None}


def revalue(store, data):
    advice = name(data["advice"])
    db = store.connect()
    db.execute("BEGIN")
    try:
        prior = db.execute("SELECT summary FROM merchant_advice WHERE advice=?", (advice,)).fetchone()
        if prior is None:
            raise ValueError("unknown reserve advice")
        signed = json.loads(prior[0])
        account, first, until = signed["scope"]
        current, entries = calculate(db, AccountPeriod(account, Period(first, until)))
        changed = {key: value - signed["amounts"][key] for key, value in current.items()
                   if value != signed["amounts"][key]}
        return {"advice": advice, "original_seal": signed["seal"], "change": changed,
                "same_lines": digest(entries) == signed["detail_digest"]}
    finally:
        db.rollback()


ROUTES = {"/v1/reserve-covenant": register, "/v1/remittance-advice": issue,
          "/v1/remittance-lines": lines, "/v1/revalue-advice": revalue}
