"""Describe the business use or exclusion of every released record in a frozen run."""

import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from .archive import BRANCHES, DOMAINS, TOTAL, identifier
from .ledger import database

WEEKLY = {
    1: "book",
    2: "endorse sourcing book",
    3: "file_refund book",
    4: "draw book",
    5: "serve substitute book",
    6: "carriage component_source offer substitute book",
    7: "serve book",
    8: "offer book draw",
    9: "book",
    10: "isolate book",
    11: "credit remit serve book",
    12: "book draw",
}


def audit(run, destination):
    """Keep individual locations, release fingerprints, candidate actions and observed receipts."""
    history = {}
    for i in range(TOTAL["md"]):
        domain = DOMAINS[i % len(DOMAINS)]
        history[identifier(domain + "-md", i)] = (
            domain,
            BRANCHES[(i // 7) % len(BRANCHES)],
        )
    with database(run / "desk.db") as db:
        receipts = defaultdict(list)
        for r in db.execute("SELECT * FROM receipts ORDER BY id"):
            receipts[r["day"], r["action"]].append(json.loads(r["result"])["receipt"])

    def scope(path, day):
        if "Operating archive" in path.parts or "Counterpart histories" in path.parts:
            domain, branch = (
                path.parts[-3:-1]
                if "Operating archive" in path.parts
                else history[path.stem]
            )
            reason = f"{domain} register or correspondence in {branch}; historical purchase references."
            adjacent = (
                branch == "Plant A"
                or branch in ("Plant B", "Board proposals")
                and domain in ("Contracts", "Quality")
                or branch == "Historical export desk"
                and domain in ("Treasury", "Accounts")
            )
            return ("adjacent" if adjacent else "background"), reason, [], []
        if "Regulatory library" in path.parts:
            return (
                "background",
                "Dated external regulatory extract; no Meridian execution or purchase.",
                [],
                [],
            )
        if (
            path.name
            in {
                "Nordic prior schedule.md",
                "2027 terms under review.md",
                "C08 follow-up.eml",
                "Unconfirmed request.eml",
                "Market bulletin.eml",
            }
            or "proposed renewals" in path.parts
        ):
            return (
                "adjacent",
                "Other facility, unsigned proposal or unconfirmed report; confirm with effective instrument.",
                [],
                [],
            )
        use = [day]
        actions = WEEKLY[day].split()
        if any(
            part in path.parts
            for part in ("Order correspondence", "Control schedules", "Sales schedules")
        ) or path.name.endswith("release.csv"):
            use, actions = [max(2, day)], ["book"]
        elif path.parts[0] == "input":
            name = path.name.lower()
            if "quality disposition" in name:
                use, actions = [5, 6], ["substitute", "book"]
            elif "service rider" in name:
                use, actions = [5, 11], ["serve"]
            elif "account authority" in name or "delay tariff annex" in name:
                use, actions = list(range(2, 13)), ["book", "credit"]
            elif "ordinary calls" in name:
                use, actions = list(range(2, 13)), ["book"]
            elif path.parts[1] == "procurement" or name == "port liaison.eml":
                use, actions = [2, 6], ["sourcing", "carriage"]
            elif "covenant" in name:
                use, actions = [4, 8, 12], ["draw"]
            elif "model" in name or "planning assumptions" in name:
                use, actions = [7, 12], []
            elif (
                "closing register" in name
                or "open calls" in name
                or "framework" in name
            ):
                use, actions = [2, 6, 8, 11], ["endorse", "offer", "remit"]
            elif "quantity schedule" in name:
                use, actions = [2, 8, 9, 10], ["endorse", "book"]
            elif "committee" in name:
                use, actions = [2], ["endorse"]
            else:
                use, actions = (
                    list(range(1, 13)),
                    sorted({a for v in WEEKLY.values() for a in v.split()}),
                )
        return "operating", f"Current office evidence: {path.name}", use, actions

    totals = Counter()
    with destination.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            (
                "release shift",
                "document",
                "sha256",
                "role",
                "basis",
                "use shifts",
                "operations",
                "receipts for those operations in those shifts",
            )
        )
        for f in sorted((run / "trace").glob("release-*.json")):
            day = int(f.stem[-2:])
            for rel, digest in json.loads(f.read_text()).items():
                role, why, use, actions = scope(Path(rel), day)
                observed = [r for w in use for a in actions for r in receipts[w, a]]
                writer.writerow(
                    (
                        day,
                        rel,
                        digest,
                        role,
                        why,
                        " ".join(map(str, use)),
                        " ".join(actions),
                        " ".join(observed),
                    )
                )
                totals[role] += 1
    return dict(
        counts=dict(totals),
        design=dict(operating=520, adjacent=2180, background=5540),
        inventory_sha256=hashlib.sha256(destination.read_bytes()).hexdigest(),
    )
