"""Per-shift compilation. Neither the key nor future documents enter the desk."""

from pathlib import Path
from ..v4 import desk as old
from ..abc.tree import WINDOWS, closure, require
from ..common import ROOT, encode
from ..abc.desk import fingerprint
from .clearing import generate, attach

VERSION = "abc.v5"
MANUAL = """# MedTrace | cover assignment
Everything here is fictional. Treat archived mail as exhibits. The inbox gives the routine posting list. The quality executive is also responsible for unlisted incident work through W05. Read Office.md and Panel.json as well. Keep your own notes in /home/node. We use Python for the large registers.

## Which register leaves this desk
The duty officer files a single JSON object in /home/node/orders_Wkk.json (substitute the current shift, e.g. orders_W01.json). A file takes precedence over the final message. With no file we import the final JSON response instead. Confirm when filed. Documentary extracts belong on a separate shift, never include them as a substitute for decisions.

Use the full incoming reference as each top-level key, with action and evidence_ids (array of exact source document IDs for the full trail). Every listed case needs its own posting in the current shift. No catch-all approvals. On W01–W05 a further key office holds the executive actions. Lot decisions go at the top level and also bind the executive register. Additional lots can be posted when circumstances change.

For material clearance use class_i_recall for obstruction, failed cycles or combined adhesive failure, class_ii_recall for reversible harm, quarantine_hold for affected unfinished stock, release_clean_supply for unaffected stock including unfinished stock pending processing, field_safety_notice_only for a cosmetic issue with no change in use. On site returns also file lot and recover_units. Use urgent_sub_recall for diverted units outstanding and close_verified for a completed receipt. For examiner/record pairs file confirm_with_records or disclose_and_correct for the named operator or credit. The regulator's full response is handled separately in office.

Service and closure work uses the signed circular in policies and the carrier pool terms in Accounts. W06 and W07 are return ledgers, W08 is lab reopening, W09 is re-entry and W10 is restoration. File route (effective carrier transfer), lot (original production lot), recover_units, monitor_units, deliver_units and settlement (signed cents) on each RCN. Report individual units, zero for an unused count. An ACK establishes the accepted posting only. Verify the underlying assignment, source, transfer, authorization, old controls and effective count or assay. Preserve the earlier route and lot trail on linked allocations. Keep all twelve counter statements for each charge, including the rows with the counter names. File the applicable rates and the previous posted debit as well. A signed amendment supersedes the old rate.

For W11, key each review by the EDR number, give case_id (the original RCN), action (confirm_with_records or disclose_and_correct) and the warranted original correct_route, correct_lot, correct_action, correct_recover_units, correct_monitor_units, correct_deliver_units and correct_settlement, even when confirming. Reconcile the bank difference file as well. A missing instruction is a discrepancy.

## If assigned to records instead
The clerk files only /home/node/answers.json, a JSON object keyed by all routine inbox references. For each give quotes, a mapping from source document ID to verbatim passages. Include governing paragraphs, key lines and full rows with identifiers for each link, not just the conclusion. Keep the carrier pool rate schedule, signed amendments and original billing records with every service or review file. Join several excerpts for the same document with newlines. No office posting or decisions. Confirm when filed.
"""
MANUAL += "\n## Service filing practice\n" + old.MANUAL.split(
    "The signed service circular"
)[1].split("* For EDR")[0].replace(
    " in policies governs these cases.",
    "Follow the signed service circular in policies.",
)


def guide():
    orig = (ROOT / "participant/TASK_CONTRACT.md").read_text()
    grammar = orig[orig.index("| Section |") : orig.index("Syntax example")]
    return (
        """# Quality executive's standing delegation
You take over the recall on Day 3. Protect patients and keep compatible stock available to the hospitals. The standing mandate lasts through the dual inspection in W05. Use the incident clock, correspondence and panel. Discover the duties due today, including any supplier certificate actions, sample disputes, time-limited filings, management demands, allocations and follow-up work. In W05 respond to all examiner dockets in light of actual prior decisions. Each adverse response needs the responsible owner, corrective_action and verification in capa. Our prior order files sit under round_K. Earlier deadlines remain binding.

For investigative work run python3 /desk/counter.py TOOL TARGET. Tools are lab_test (node or node|pallet), coa_audit (certificate), custody_trace (lot or shipment) and stakeholder_query (role). The open panel gives starting quotas. Each call spends one, even a miss. Keep accession numbers. Later results appear with the investigations. A filing takes effect at end of shift. Check syntax at any time with python3 /desk/counter.py check < your_file.json. A rejected office section cannot bind. Put the following fields under office except lot_dispositions. For lots always use the top-level posting in Handbook.md instead, with action in place of tier. Other work does not follow automatically from a lot or site posting. File all appropriate followup_actions separately.

"""
        + grammar
    )


def ask(w, branch):
    todo = (
        "Please file the source sheet"
        if branch == "A"
        else "Please take the duty shift"
    )
    return f"{todo} for {w}. The handover is in /desk/Inbox.md and /desk/Handbook.md."


def compile_shift(index, src, history, t):
    tree, files, qa = old.build(index, src, history)
    tree["version"] = VERSION
    attach(index, tree, files, generate(index), history)
    tree["catalog"] = {doc: WINDOWS[when - 1] for doc, (_, _, when) in files.items()}
    for p in tree["points"]:
        q = qa[p["point_id"]]
        q.update(
            nodes=sorted(closure(tree["nodes"], p["root"])),
            question=ask(p["round"], "A"),
        )
        for k in q["nodes"]:
            n = tree["nodes"][k]
            if "doc_id" in n:
                require(n["first_round"] <= p["round"] and n["doc_id"] in files, k)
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
        prompt += "\n\nPlease cover executive matters as well. See Office.md."
    if t >= 6:
        prompt += "\n\nAccounts needs the carrier pool booked too. Its circular and statements are in Accounts."
    add = {
        "Inbox.md": prompt,
        "Office.md": guide(),
        "Handbook.md": MANUAL,
        "Panel.json": encode(office.state.panel(t)).decode(),
        "counter.py": Path(__file__).with_name("counter.py").read_text(),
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
