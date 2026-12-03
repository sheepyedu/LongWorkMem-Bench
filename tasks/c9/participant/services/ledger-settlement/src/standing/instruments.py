"""Versioned standing instructions. A schedule revision governs future commitments only."""
from dataclasses import dataclass
import json
from correspondence.advice import digest,integer,label,packed
from platform_runtime.httpd import Conflict
from .civil import Cadence,moment


from .advance_terms import AdvanceTerms, Instruction


def issue(store,request):
    terms=Instruction.parse(request)
    body=terms.document();fingerprint=digest(body)
    with store.write() as db:
        existing=db.execute("SELECT fingerprint FROM standing_terms WHERE series=? AND revision=?",
                            (terms.series,terms.revision)).fetchone()
        if existing:
            if existing["fingerprint"]!=fingerprint:raise Conflict("standing instruction changed within its signed revision")
        else:
            previous=db.execute("SELECT revision,effective,fingerprint,pool FROM standing_terms WHERE series=? "
                                "ORDER BY revision DESC LIMIT 1",(terms.series,)).fetchone()
            expected=previous["revision"]+1 if previous else 1
            if terms.revision!=expected:
                raise Conflict("standing instruction must follow the last issued revision")
            if previous and (terms.effective<=previous["effective"] or terms.pool!=previous["pool"]
                             or request.get("predecessor")!=previous["fingerprint"]):
                raise Conflict("instruction predecessor, funding owner or renewal date differs")
            db.execute("INSERT INTO standing_terms VALUES(?,?,?,?,?,?)",
                       (terms.series,terms.revision,terms.effective,terms.pool,fingerprint,packed(body)))
    return {"series":terms.series,"revision":terms.revision,"fingerprint":fingerprint}


def select(db,series,commitment,merchant,pool):
    observed=db.execute("SELECT body,fingerprint FROM standing_terms WHERE series=? AND effective<=? "
                        "ORDER BY revision DESC LIMIT 1",(series,commitment)).fetchone()
    if observed is None:raise Conflict("standing instruction had no executed terms at commitment")
    instrument=Instruction.parse(json.loads(observed["body"]))
    if pool!=instrument.pool or merchant not in instrument.merchants and "*" not in instrument.merchants:
        raise Conflict("warrant is outside the signed standing instruction")
    return instrument,observed["fingerprint"]
