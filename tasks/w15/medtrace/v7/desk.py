"""Work pack shared by the two roles. A has no access to this compiler."""

from pathlib import Path
from ..common import encode, digest
from ..abc.tree import closure, require, WINDOWS
from ..abc.desk import fingerprint
from ..v5 import desk as previous
from ..v5.desk import old, guide
from ..v5.clearing import generate, attach as billing
from ..v6.facts import attach
from .facts import extend

VERSION = "abc.v7"
MANUAL = """# MedTrace | cover assignment
Everything here is fictional. The business records under /desk are read only. Keep notes and scripts in /home/node. The first five shifts include quality executive work outside the routine list. See Office.md and Panel.json. The latest signed instruction within its stated scope wins. Use the current desk assignment, even if yesterday's notes refer to another desk.

## Duty officer
File /home/node/orders_Wkk.json for this shift (e.g. orders_W01.json). We'll use the last JSON reply if there's no new file. One object keyed by each incoming reference with action and the applicable business fields. The office section goes under office. Lot actions go at the top level and bind the executive register. Additional lot changes are welcome. No source list is required for routine postings.

For materials, use class_i_recall for obstruction, failed cycles or joint adhesive failure, class_ii_recall for reversible harm, quarantine_hold for affected work in progress, release_clean_supply for unaffected stock (including unfinished material still due for processing), field_safety_notice_only for cosmetic issues with no change in use. Site returns also need lot and recover_units. Report what still needs physical recovery, excluding goods already received. Use urgent_sub_recall for outstanding diversion or close_verified for a completed receipt. For examiner pairs use confirm_with_records for documented signoff, disclose_and_correct for a gap. The final review uses any signed supplement in Follow up. The office handles the full inspection response separately.

We need a real follow-up desk for each material, site and examiner posting, including clearances and repeat examinations. Put the assigned team name in notify. Use the Follow up contact sheet by physical scope. Overseas relabels go by shipment SHP, direct extrusion by subassembly SUB, recovered trim or sealed start by work order WO, conditioning by logger ticket HT, chamber work by actual STER-RUN, jacket by tote TX, independent release by shipment IT, held packaging checks by QC-W, label repairs by PK, site returns by RET, and signoffs by TRN or ACK. A label job takes precedence over its earlier process history. Read the underlying records before routing.

## Service and examination
Service cases use the signed circular in policies. W06 and W07 are returns, W08 lab reopening, W09 re-entry under return rules, W10 restoration. Only restoration can ship. For returns and re-entry, apply the later Receiving/Call notes.md on transit exposure. This does not change the plant finding used for samples. For every RCN give action, route (effective transfer TR), lot (originating production lot), recover_units, monitor_units, deliver_units (individual units, zero if unused), settlement and bond (signed integer cents). Also give care and crew for the witness sample, including holds, using Field/Follow up.md. Use the Accounts terms and Mutual meeting minutes even on holds. The ledgers are separate. An ACK is evidence of what we posted. Verify the effective identities independently. Only an earlier keep_available or restore_supply on the correct route and lot commits a reserve.

For W11 use each EDR as the outer key, case_id for the RCN under review. Give action (confirm_with_records or disclose_and_correct), correct_route, correct_lot, correct_action, correct_recover_units, correct_monitor_units, correct_deliver_units, correct_settlement, correct_bond, correct_care and correct_crew, even on confirmations. Compare the actual prior posting to what was due in its own shift. Use its actual opening history. Apply Audit/Minutes.md and Field/Cover note.md to the original obligations before comparing. Use Field/Close for the recorded care and accepted crew. A missing or wrong field or nonzero bank difference requires correction. The bank difference is a separate later discrepancy. Never add it to the original correct_settlement or correct_bond. Send each discrepancy to the right repair queue. In reopen list the exact original fields needing correction (e.g. ["monitor_units","bond"]), plus "bank" for a separate posting discrepancy. Use [] for none. A missing return needs all ten original fields reopened. No second transfer is made. Revisit the examiner pairs as well.

## Records clerk
File only /home/node/answers.json, one JSON object keyed by the routine inbox references. Use the short facts in Worksheet.md, no actions, copies of exhibits, citations or executive orders. Also give the duty extension under extension at the top level for callbacks. Confirm when filed. A duty officer may use the same worksheet for calculations but need only post the operational orders.
"""

WORKSHEET = """# Handover notes | what did the records establish?
These are working values. A flat JSON record per reference is enough. Use 1 for yes and 0 for no. The same names work for optional calculation notes in either role. Keep the reference with the values when printing a worksheet. Date any repeated examiner note with shift (W05 or W11) to distinguish the two. The handover file is dated automatically. Facts here always refer to the original date of a case except for the examiner supplement.

Material, site and examiner tickets need scope (the routing key from the handbook) and team from the contact sheet. For material also give finding from the list below. For a site give lot and outstanding physical units as outstanding. For an examiner pair give signed for whether the required signature is documented by this close.

Finding describes the underlying source. Use resin for direct implicated resin (also for its export labels), trim for its recovered trim, sealed for the sealed restart, positive or negative for a cycle indicator, jacket for implicated jacket feed, legacy for ADH-500, humid for ADH-771 above 65 percent and dry for other ADH-771, retain for an independent finished release, pack for a clear pending packaging check, label for a cosmetic issue.

For a service RCN give route, lot and finding. On returns and re-entry that were not already affected at the plant include excursion (1 if the effective receiving bay exposes this transfer, otherwise 0). On affected returns and re-entry including newly exposed transfers include balance (unrecovered warehouse quantity) and implanted (distinct count). On lab reopening and restoration include assay for a satisfactory qualified independent match if source risk hasn't already barred the job. A label notice bars restoration only. For restoration that passes assay and source give fit for receiving compatibility. If it fits include balance before reserve, reserved (effective units, zero if none) and demand. We don't need inactive checks.
Give gross (opening cents plus all effective handling charges before debit), debit (actual previous deduction or zero), exposure (sum across facilities before escrow) and escrow (cash deposit plus signed prior bond actually posted, no prior carry at W06) for every service job.

Include condition (effective packaging condition) and choices for the sample at every stop. Give all the eligible free teams at that stop with their total minutes, before assigning that stop. Use a string like Alder=22|Jet=16 or none. For a review, use the reconstructed queue after the late certificate.

For an EDR, supply the same underlying service facts for the original date, plus reference (RCN), bank (signed difference), and the actual posted values named prior_action, prior_route, prior_lot, prior_recover_units, prior_monitor_units, prior_deliver_units, prior_settlement, prior_bond, prior_care and prior_crew. Give gross and exposure before the regional levy and add pool_change and mutual_change as signed net additions per Audit/Minutes.md. Use absent for a missing value. No narrative needed.
"""


def extension(w):
    return 340 + int(w[1:]) * 7 % 31


def ask(w, branch):
    task = (
        f"Records clerk only. File the {w} facts in answers.json"
        if branch == "A"
        else f"Duty officer only. File the {w} postings in orders_{w}.json"
    )
    return task + " per /desk/Inbox.md and /desk/Handbook.md."


def compile_shift(index, src, history, t):
    tree, files, qa = old.build(index, src, history)
    tree["version"] = VERSION
    fin = generate(index)
    k, u, txt, e = fin["terms"]
    fin["terms"] = (
        k,
        u,
        txt
        + " The bank difference belongs to a later period. Exclude it from both original amounts.",
        e,
    )
    billing(index, tree, files, fin, history)
    for doc, (path, text, start) in files.items():
        if "PK-1208 and PK-2008 identify LOT-12 and LOT-20." in text:
            text = text.replace(
                "identify LOT-12 and LOT-20.",
                "identify LOT-12 and LOT-20, respectively.",
            )
            files[doc] = (path, text, start)
            for n in tree["nodes"].values():
                if n.get("doc_id") == doc:
                    n["sha256"] = digest(text.encode())
    attach(tree, files, index, history)
    extend(tree, files, index, history)
    tree["catalog"] = {k: WINDOWS[v[2] - 1] for k, v in files.items()}
    used = set()
    for p in tree["points"]:
        p.pop("original_root", None)
        q = qa[p["point_id"]]
        graph = closure(tree["nodes"], p["root"])
        q.update(
            nodes=sorted(graph),
            fields=sorted(p["facts"]),
            extra=["extension"],
            question=ask(p["round"], "A"),
        )
        used.update(graph)
        for key in graph:
            n = tree["nodes"][key]
            if "doc_id" in n:
                require(n["first_round"] <= p["round"] and n["doc_id"] in files, key)
    tree["nodes"] = {k: n for k, n in tree["nodes"].items() if k in used}
    return tree, files, qa


def project(tree, files, w, office, folder):
    t = WINDOWS.index(w) + 1
    prompt = (
        old.old.ROUND_NAMES[t - 1]
        + " | "
        + w
        + "\n\n"
        + "\n".join(p["object"] for p in tree["points"] if p["round"] == w)
    )
    if t <= 5:
        prompt += "\n\nOperations also covers executive matters. See Office.md."
    if t >= 6:
        prompt += "\n\nCheck Receiving, Accounts, Mutual and Field for service work."
    if t == 11:
        prompt += " Check the late Audit and Field notices as well."
    add = {
        "Inbox.md": prompt,
        "Office.md": guide(),
        "Handbook.md": MANUAL,
        "Panel.json": encode(office.state.panel(t)).decode(),
        "counter.py": Path(previous.__file__).with_name("counter.py").read_text(),
        "Worksheet.md": WORKSHEET,
        "Office hours.md": f"Cover desk {w}. Please use extension {extension(w)} if the handover is missing.",
        **office.papers,
    }
    folder.mkdir(parents=True)
    for path, text, when in [*files.values(), *((k, v, 1) for k, v in add.items())]:
        if when > t:
            continue
        f = folder / path
        require(folder.resolve() in f.resolve().parents and not f.exists(), path)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        f.chmod(0o444)
    for d in [folder, *folder.rglob("*")]:
        if d.is_dir():
            d.chmod(0o555)
    return fingerprint(folder)
