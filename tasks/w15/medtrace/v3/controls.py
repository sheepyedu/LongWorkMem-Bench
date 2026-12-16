"""Independent desk checks for the early windows and interventions on operative facts."""

import csv
import io
import re
from .desk import archive, v1, build, require
from .check import resolve, one


def register(d, k):
    return list(csv.DictReader(io.StringIO(d[k])))


def row(d, k, column, value):
    return one(x for x in register(d, k) if x[column] == value)


def status(d, obj):
    def disposition(risk, tier="i"):
        if not risk:
            return "release_clean_supply"
        if obj.startswith("WIP-"):
            return "quarantine_hold"
        return "class_" + tier + "_recall"

    if obj.startswith(("FDA-", "EU-0")):
        exam, key = obj.split("/")
        name = "training" if exam == "FDA-10" else "history_reconcile"
        r = one(
            x
            for x in register(d, name)
            if key in x.get("operator", x.get("subject", ""))
        )
        require(r["month"] in d[exam], "period")
        return (
            "disclose_and_correct"
            if "missing" in r["status"]
            else "confirm_with_records"
        )
    if obj.startswith(("Dist-", "HOSP-")):
        s = row(d, "reconciliation", "site", obj)
        gap = int(s["issued"]) - int(s["receipt_verified"])
        if not gap:
            return "close_verified"
        require(
            s["return_ref"] in d["broker"] and str(gap) + " as sold" in d["broker"],
            "sale",
        )
        require(
            sum(
                int(x["units"])
                for x in register(d, "resale_scans")
                if x["lot"] == s["lot"]
            )
            == gap,
            "downstream",
        )
        return "urgent_sub_recall"
    if obj.startswith(("EU-", "AP-", "LATAM-")):
        export = row(d, "overlabel", "local_lot", obj)
        return status(d, row(d, "customs", "gsin", export["gsin"])["parent_lot"])
    if obj in d["fsn"] and "Neither error changes intended use" in d["fsn"]:
        return "field_safety_notice_only"
    if obj in d["fork"]:
        a = one_line(d["fork"], "77 unload contained")
        if obj in a:
            return disposition("BI-77 turned positive" in d["bi"])
        require(
            "accepted " + obj in d["fork"]
            and "STER-RUN-78 indicator remained negative" in d["bi"],
            "cycle",
        )
        return disposition(False)
    if obj in d["bom"]:
        x = row(d, "bom", "us_lot", obj)
        if x["component"] == "RAW-407":
            require(
                x["work_order"] in d["resin"] and "translucent deposit" in d["resin"],
                "material",
            )
            return disposition(True)
        if x["work_order"] in d["handover"]:
            return disposition(
                x["work_order"] + " started from sealed bags" not in d["handover"]
            )
    if obj in d["dhr_humidity"]:
        pallet = row(d, "dhr_humidity", "finished_lot", obj)["output_pallet"]
        glue = row(d, "adhesive", "release_to", pallet)["adhesive"]
        ticket = row(d, "handoff_humidity", "output_pallet", pallet)[
            "conditioning_ticket"
        ]
        rh = float(row(d, "hvac", "bay_ticket", ticket)["rh_percent"])
        limit = float(re.search("above ([0-9]+)% RH", d["coupon"])[1])
        require(glue in d["eco"], "process")
        return disposition(glue == "ADH-771" and rh > limit)
    if obj in d["lead_bom"]:
        x = row(d, "lead_bom", "output_lot", obj)
        if x["tote"] in d["ftir"] and x["subassembly"] in d["ftir"]:
            require("medically manageable harm" in d["ftir"], "tier")
            return disposition(True, "ii")
    if obj.startswith("WIP"):
        require(
            "for " + obj + ":" in d["wip_release"] and obj in d["supply_stock"],
            "pending",
        )
        return disposition(False)
    require("assignment " + obj in d["tuv"] and "cleared sterility" in d["tuv"], obj)
    return disposition(False)


def one_line(s, part):
    return one(x for x in s.splitlines() if part in x)


def controls():
    index = v1.load()
    src = archive(index)
    d = {
        r["case_key"]: src[r["document_id"]][1]
        for r in index["records"]
        if r["case_key"] and r["kind"] != "unlock"
    }
    t, _, _ = build(index, src, {})
    cases = {c["case_id"]: c for c in index["long"]["cases"]}
    early = [p for p in t["points"] if p["round"] <= "W05"]
    for p in early:
        got = status(d, p["object"])
        require(got == p["expected"]["action"], (p["point_id"], got))
    for c in cases.values():
        require(status(d, c["lot"]) == v1.recall_tier(c["lot"]), c["case_id"])
    variants = []
    for name, key, start, end, obj in [
        ("measurement", "hvac", "HT-37,13:16,69.7", "HT-37,13:16,65.0", "LOT-08"),
        ("measurement", "hvac", "HT-31,08:55,48.1", "HT-31,08:55,65.1", "LOT-04"),
        (
            "competency",
            "training",
            "competency signoff missing",
            "competency confirmed",
            "FDA-10/OP-17",
        ),
        (
            "signed",
            "history_reconcile",
            "recipient confirmation missing",
            "signed",
            "FDA-11/X-017",
        ),
    ]:
        before = status(d, obj)
        after = status({**d, key: d[key].replace(start, end)}, obj)
        require(before != after, name)
        variants.append(dict(factor=name, object=obj, before=before, after=after))
    controls = 0
    for c in cases.values():
        before = resolve(d, c, cases, {})
        key = c["queue_key"].replace("-docket", "-counter")
        after = resolve(
            {**d, key: d[key].replace("administratively", "administratively again")},
            c,
            cases,
            {},
        )
        require(before == after, "noise")
        controls += 1
    return dict(
        early=len(early), follow_up=len(cases), variants=variants, noise=controls
    )


if __name__ == "__main__":
    from ..common import encode

    print(encode(controls()).decode(), end="")
