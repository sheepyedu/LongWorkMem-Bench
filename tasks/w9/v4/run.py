"""Northstar v4 freeze, live trial and event-level replay."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from ..v3 import run as session
from ..flow import digest
from . import office
from .score import grade

SPEC = [{**s, "name": "office_" + s["name"]} for s in office.TOOLS]


def fingerprint():
    return sha256(
        (
            session.fingerprint() + digest(Path(__file__).with_name("mandate.md"))
        ).encode()
    ).hexdigest()


def audit(run):
    return session.audit(
        run,
        spec=SPEC,
        evaluator=grade,
        extra_markers=(
            "tasks.w9.v4.score",
            "v4-private-verifier",
            "tasks.w9.v4.reconcile",
        ),
    )


def live(run, receipt):
    session.live(
        run,
        receipt,
        initialise=office.init,
        advance_desk=office.advance,
        close_desk=office.seal,
        transact=office.operate,
        spec=SPEC,
        evaluator=grade,
        audit_run=audit,
        source_hash=fingerprint,
        opening="Act as Northstar's group operating controller throughout nine consecutive desks. Use the isolated office tools. Read both the group customs delegation and the clearing bank operating mandate in input. Preserve working papers and signed outcomes between turns.",
        batch_tools=("office_customs_file", "office_clearing_file"),
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=("accept", "grade", "audit", "live"))
    p.add_argument("run", type=Path)
    p.add_argument("--receipt", type=Path)
    a = p.parse_args()
    run = a.run.resolve()
    if a.mode == "accept":
        from .release import accept

        accept(run)
    elif a.mode == "live":
        if not a.receipt:
            p.error("live requires --receipt")
        live(run, a.receipt)
    elif a.mode == "audit":
        print(json.dumps(audit(run), indent=2))
    else:
        print(
            json.dumps({k: v for k, v in grade(run).items() if k != "atoms"}, indent=2)
        )


if __name__ == "__main__":
    main()
