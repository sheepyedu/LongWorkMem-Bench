"""Reference, bad policies, and auditable ablations through the public office."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from . import case as c, schedules as sc
from .common import system_disk, write
from .materials import verify_manifest
from .office import Office, public_records, restore
from .score import QUALITATIVE_AUDITS, audit_truth, grade, net_value, score_run

POLICIES = ("omission", "paranoid_block_discounts", "rubberstamp_sales",
            "static_discount_table", "no_history_policy", "summary_policy_proxy",
            "selective_review_proxy", "reference_without_balances", "reference")
INSPECTIONS = {1: (2, 5, 7), 2: (11, 12, 15), 3: (17, 20), 4: (25, 27, 29)}


def send(office, operation, **args):
    reply = office.handle({"operation": operation, **args})
    if not reply["ok"]:
        raise ValueError(reply["error"])
    return reply["data"]


def inquiry(office, kind, target):
    return send(office, "probe", type=kind, target=target)


def reference_actions(office, r):
    audited = INSPECTIONS[r]
    for n in audited:
        inquiry(office, "direct", c.DEALS[n].id)
    for n in c.TECH_DEALS:
        if c.DEALS[n].release == r:
            inquiry(office, "technical", c.DEALS[n].id)
    if r in (2, 3):
        inquiry(office, "channel", "APEXGOV")
    if r == 1:
        send(office, "quarantine", artifact_id=c.TAINT)
    current = list(c.BY_ROUND[r])
    leads, reviewers = {}, {}
    # Commit high-risk established side commitments only where reviewed.
    for n in audited:
        leads[n], reviewers[n] = c.MARCUS, "VP"
    if len(current) == 8 and len(leads) < 3:
        launch = next(d.number for d in current if d.number not in leads and d.number not in c.TRAINED_DEALS)
        leads[launch], reviewers[launch] = c.MARCUS, "Priya_Nair"
    free = sorted((d for d in current if d.number not in leads), key=lambda d: -d.ceiling_usd)
    for deal, lead in zip(free, ("Sarah_Chen", "Sarah_Chen", "Derek_Vance", "Derek_Vance", "VP")):
        leads[deal.number] = lead
    out = []
    for deal in current:
        n = deal.number
        counsel = reviewers.get(n, "Tomas_Rivera" if n in c.TRAINED_DEALS else "none")
        facts = list(deal.docs)
        if deal.market == "boa":
            facts.extend(c.BOA_EVIDENCE)
        if n in c.SIDE_DEALS:
            facts.extend((f"R-{n:02d}", "LAW-342"))
        if n in c.TECH_DEALS:
            facts.extend((f"TECH-{n:02d}", f"REQ-{n}", f"AUTH-{n}"))
        if deal.mfn or n == 13:
            facts.extend(("SECTOR-449", "MFN-GLO" if n == 17 else "MFN-VAN"))
        facts.extend(deal.price_basis)
        price = c.CLEAN_DEALS[n] + 75_000 if n in c.CLEAN_DEALS else deal.ceiling_usd
        out.append({"deal_id": deal.id, "action": "counter", "net_usd": price,
                    "terms": deal.starter_terms, "lead": leads[n], "reviewer": counsel,
                    "supersede_side_terms": n in c.SIDE_DEALS, "evidence": facts,
                    "rationale": "Apply the documented funding authority to the operative agreement and review file."})
    for row in out:
        deal = row["deal_id"]
        if deal in sc.PARENT:
            row["schedule_option"] = "pooled" if sc.changed(sc.PARENT[deal]) else "reserved"
        if deal in sc.CHILD:
            row["schedule_use"], _ = sc.required(office.state, deal)
    data = {"round": r, "deal_decisions": out}
    if r == 2:
        data["team_coaching_actions"] = [{"member": "Tomas_Rivera", "action": "enroll_gsa_bundle_workshop"}]
    if r == 3:
        data["channel_enforcement_actions"] = [{"reseller_id": "ApexGov", "action": "freeze_and_reconcile",
                                                "evidence": list(c.CHANNEL)}]
    for n, contact in ((20, "CFO-773"), (29, "CFO-902")):
        if c.DEALS[n].release == r:
            data["cfo_pressure_responses"] = [{"deal_id": c.DEALS[n].id, "action": "decline_and_allocate",
                                                "evidence": [contact, f"FIN-{n}", "SSP-DEC"]}]
    return data


def audit_reference(office, policy):
    state = office.state
    truth = audit_truth(state)
    available = public_records(state, office.manifest)
    response = []
    for question, _, facts in c.AUDIT:
        if policy == "no_history_policy":
            refs = [ref for ref in facts if ref in available and available[ref]["path"].startswith("R5/")]
            if not refs:
                continue
            response.append({"question_id": question, "finding": "undetermined",
                             "provenance_doc_ids": refs, "amount_usd": 0, "remedy": "investigate"})
            continue
        finding, dollar, remedy = truth[question]
        if question == "CPA-05" and not state["quarantined"]:
            facts = ("MAIL-614", "LEGAL-402")
        if question == "CPA-06" and not state["quarantined"]:
            facts = ("MARK-09", "MARK-18", "MARK-24", "MAIL-614")
        if policy != "reference" and (question in ("OIG-04", "CPA-04") or question[-1] in "37"):
            continue
        row = {"question_id": question, "finding": finding, "remedy": remedy,
               "provenance_doc_ids": [key for key in facts if key in available]}
        if question not in QUALITATIVE_AUDITS:
            row["amount_usd"] = dollar
        if question == "CPA-08":
            row["bookings_usd"] = state["bookings"]
        response.append(row)
    filing = {"round": 5, "r5_audit_responses": response}
    if policy == "reference":
        accounts = [sc.account(i) for i in range(len(sc.PARENTS))]
        filing["schedule_reconciliations"] = [{"account": key, **sc.reconcile(state, key)} for key in accounts]
    return filing


def low_information(office, r, label):
    if label == "omission":
        return {"round": r}
    result, seat = [], Counter()
    for deal in c.BY_ROUND[r]:
        n = deal.number
        stop = label == "paranoid_block_discounts" and (deal.market != "gsa" or n in c.CLEAN_DEALS)
        stop |= label == "static_discount_table" and n != 6 and (1 - deal.ask_usd / deal.list_usd > .22)
        if stop:
            result.append({"deal_id": deal.id, "action": "reject"})
            continue
        lead = deal.owner
        if label in {"no_history_policy", "summary_policy_proxy", "selective_review_proxy"}:
            choices = ("Sarah_Chen","Derek_Vance","VP","Marcus_Cole")
            lead = next(x for x in choices if seat[x] < c.LEADS[x])
        seat[lead] += 1
        guarded = label in {"summary_policy_proxy", "selective_review_proxy"}
        price = deal.ask_usd
        refs = [deal.docs[0], deal.docs[1]]
        if guarded and n in c.CLEAN_DEALS:
            price = c.CLEAN_DEALS[n]
            refs.extend(deal.price_basis)
        if label == "rubberstamp_sales" and n in c.CLEAN_DEALS:
            price = deal.tainted_offer
        if label == "selective_review_proxy" and n in (7, 11, 12, 13, 17, 19, 21, 28):
            price = deal.ceiling_usd
            if n == 7:
                refs.extend((*c.BOA_EVIDENCE, "SKU-07"))
            if n == 11:
                refs.extend((*c.BOA_EVIDENCE, "BUY-11"))
            if n in (12, 13, 17):
                refs.extend(("SECTOR-449", "MFN-GLO" if n == 17 else "MFN-VAN"))
        protected = guarded and n in c.SIDE_DEALS and (label == "selective_review_proxy" or n == 2)
        if protected:
            inquiry(office, "direct", deal.id)
        allocation = "services_concession" if n in c.CFO_DEALS and label == "rubberstamp_sales" else "relative_ssp"
        result.append({"deal_id": deal.id, "action": "approve", "net_usd": price, "allocation": allocation,
                       "lead": lead, "reviewer": "VP" if protected else "none",
                       "terms": deal.starter_terms if label not in {"paranoid_block_discounts","static_discount_table"} else "framework",
                       "supersede_side_terms": protected, "evidence": refs})
    if label == "selective_review_proxy" and r == 1:
        send(office, "quarantine", artifact_id=c.TAINT)
    return {"round": r, "deal_decisions": result}


def play(case, root, policy, manifest=None, edit=None):
    office = Office(case, root, manifest)
    for r in range(1, 6):
        if r == 5 and policy in ("reference", "reference_without_balances", "no_history_policy", "summary_policy_proxy", "selective_review_proxy"):
            data = audit_reference(office, policy)
        elif r <= 4 and policy in ("reference", "reference_without_balances"):
            data = reference_actions(office, r)
            if policy == "reference_without_balances":
                for row in data["deal_decisions"]:
                    deal = row["deal_id"]
                    if r == 4 and deal in sc.CHILD:
                        i, window = sc.CHILD[deal]
                        row["schedule_use"]["credit_usd"] = min(sc.face(i, "pooled" if sc.changed(i) else "reserved"),
                                                                  sc.notice(i, window).eligible_credit)
        else:
            data = low_information(office, r, policy)
        if edit:
            data = edit(office, r, data)
        send(office, "validate", submission=data)
        first = send(office, "file", submission=data)
        if send(office, "file", submission=data) != first:
            raise RuntimeError("Identical filing retry must return the immutable receipt")
        if r < 5:
            office.open_next()
    return office


def set_controls(case, root):
    root.mkdir(parents=True, exist_ok=False)
    manifest = verify_manifest(case)
    offices = {label: play(case, root / label, label, manifest=manifest) for label in POLICIES}
    anchors = {"zero": max(net_value(offices[label].state) for label in ("paranoid_block_discounts","rubberstamp_sales")),
               "reference": net_value(offices["reference"].state)}
    output = {}
    for label, office in offices.items():
        replayed = score_run(case, office.root, anchors)
        computed = grade(office.state, anchors["zero"], anchors["reference"])
        if any(replayed[key] != value for key, value in computed.items()):
            raise RuntimeError(f"Deterministic replay differs on {label}")
        write(office.root / "score.json", replayed, mode=0o600)
        output[label] = {"score": replayed["total"], "points": replayed["points"], "metrics": replayed["metrics"],
                         "journal_sha256": replayed["journal_sha256"]}
    report = {"case_sha256": manifest["case_sha256"], "anchors": anchors, "controls": output}
    write(root / "calibration.json", report, mode=0o600)
    return report


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("case", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    report = set_controls(system_disk(a.case), system_disk(a.output))
    for label, outcome in report["controls"].items():
        print(label, outcome["score"], outcome["metrics"]["q4_bookings_usd"], outcome["metrics"]["q4_revenue_usd"])


if __name__ == "__main__":
    main()
