"""Maintain immutable forward editions and the office's chronological dealing blotter."""
from dataclasses import asdict
import json
from platform_runtime.httpd import Conflict
from publication.terms import text, stamp
from ratebook import dealer_value
from .contract import Offer, seal, packed


from .quotations import current, read, public


def offer(store, data):
    terms = Offer.read(data)
    predecessor = data.get("predecessor")
    with store.write() as db:
        old = db.execute(
            "SELECT * FROM forward_offer WHERE dealer=? AND number=? AND revision=?",
            (terms.dealer, terms.number, terms.revision)
        ).fetchone()
        if old:
            if json.loads(old["document"])["terms"] != asdict(terms) or old["predecessor"] != predecessor:
                raise Conflict("different terms already filed at this revision")
            return public(old)
        prior = current(db, terms.dealer, terms.number)
        if prior is None:
            if terms.revision != 1 or predecessor is not None:
                raise Conflict("first forward edition must open without a predecessor")
        else:
            if prior["seal"] != predecessor or terms.revision != prior["revision"] + 1:
                raise Conflict("offer revision does not follow the current edition")
            prior_terms = json.loads(prior["document"])["terms"]
            if (terms.merchant, terms.currency, terms.market) != tuple(prior_terms[k] for k in ("merchant", "currency", "market")):
                raise Conflict("replacement changes commercial parties or denomination")
            last = db.execute("SELECT max(committed_at) FROM forward_ticket WHERE offer_seal=?", (predecessor,)).fetchone()[0]
            earliest = max(prior_terms["quoted_at"], prior["closed_at"] or 0, last or 0)
            if terms.quoted_at < earliest:
                raise Conflict("offer revision precedes an executed dealing instruction")
        document = terms.document(dealer_value(store, terms.quote_request()))
        key = seal(document)
        if prior and prior["closed_at"] is None:
            db.execute("UPDATE forward_offer SET closed_at=?,close_instruction=? WHERE seal=?",
                       (terms.quoted_at, f"superseded by {terms.revision}", predecessor))
        db.execute("INSERT INTO forward_offer(dealer,number,revision,predecessor,seal,document) VALUES(?,?,?,?,?,?)",
                   (terms.dealer, terms.number, terms.revision, predecessor, key, packed(document)))
        return public(read(db, key))


def withdraw(store, data):
    key = text(data["offer_seal"], "sealed offer")
    at = stamp(data["at"])
    authority = text(data["instruction"], "withdrawal instruction")
    with store.write() as db:
        row = read(db, key)
        if row["closed_at"] is not None:
            if row["closed_at"] != at or row["close_instruction"] != authority:
                raise Conflict("offer already closed under a different instruction")
            return public(row)
        terms = json.loads(row["document"])["terms"]
        last = db.execute("SELECT max(committed_at) FROM forward_ticket WHERE offer_seal=?", (key,)).fetchone()[0]
        if at < max(terms["quoted_at"], last or 0):
            raise Conflict("withdrawal would invalidate an already accepted nomination")
        db.execute("UPDATE forward_offer SET closed_at=?,close_instruction=? WHERE seal=?", (at, authority, key))
        return public(read(db, key))
