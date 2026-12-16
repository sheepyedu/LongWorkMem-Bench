"""Compile the working copies. The original signed archive stays frozen."""

import csv
from io import StringIO
from pathlib import Path
import re
from ..abc import tree as v1
from ..abc.tree import WINDOWS, require, norm, closure
from ..common import digest

VERSION = "abc.v3"
# Keep the real case and transfer numbers. Separate namespaces of legacy systems.
SERIAL = re.compile(r"\b(IN|EN|QC|SL|PL|LG|ST|SP|AP|PT|RN|RC|CAT)-([A-F0-9]{9})\b")


def relink(s):
    return SERIAL.sub(
        lambda m: m[1] + "-" + digest(("filing/" + m[0]).encode())[:9].upper(), s
    )


def choose(r, options, offset=0):
    return options[int(r["sha256"][offset : offset + 7], 16) % len(options)]


TITLES = {
    "md": [
        "Meeting notes",
        "For the weekly call",
        "Office copy",
        "Handout",
        "Report",
        "Follow-up",
        "Briefing",
        "Notes for review",
        "Meeting report",
        "Working papers",
    ],
    "eml": [
        "Re - yesterday",
        "Following up",
        "For the meeting",
        "Re - paperwork",
        "FW - handover",
        "Quick question",
    ],
    "csv": [
        "Register",
        "Working copy",
        "Monthly report",
        "Handover list",
        "Revised list",
        "Sheet for the call",
    ],
}


def path_for(r, counters):
    p = Path(r["path"])
    title = choose(r, TITLES[r["format"]])
    name = p.parent / title
    counters[name] = counters.get(name, 0) + 1
    n = counters[name]
    return str(p.with_name(title + (f" ({n})" if n > 1 else "") + p.suffix))


ROUND_NAMES = [
    "Incoming material",
    "Packaging and processing",
    "Release desk",
    "Field returns",
    "Examiner follow-up",
    "Returns",
    "Carrier close",
    "Lab reopening",
    "Re-entry",
    "Service restoration",
    "Effectiveness review",
]
ASK = [
    "Can you clear the material queue before the call?",
    "What can we release from today's production list?",
    "Could you sign off the remaining stock or put it on hold as appropriate?",
    "Can you sort out the label complaints and those two returns?",
    "Do our files back up what we told the examiner?",
    "How much of this is actually still out there?",
    "Can we close out this carrier batch?",
    "Which of these can come off hold after the retests?",
    "What do we still owe the sites on those reopened returns?",
    "Can we start shipping again, and how much?",
    "How did we do on the earlier instructions and the two old examiner questions?",
]
FOLLOW = [
    "Can you pull the file behind each of those entries?",
    "Could you put the supporting passages together for the afternoon call?",
    "Where did we get those figures and findings?",
    "Can I get the extracts for the whole list before I send it up?",
]


# Opt-in revision after the full two-run study. Neither the graph nor the
# business specification changes. Avoid carrying stale queues across shifts.
SHIFTS = [
    "We're covering incoming materials. The line tickets are with production.",
    "I'm leaving the line tickets with you. Stores will go through the balance on their shift.",
    "Stores counted the rest of the stock this morning. They're waiting on us.",
    "It's field service on the phone again. This is their list from this morning.",
    "The examiner wants us back on the record before the meeting.",
    "We're on the returns desk today. Shipping will do their own bookings later, even for the sites that already sent us their order forms.",
    "I'm still covering returns. Shipping has its own list, some of the same accounts are on both.",
    "The lab phoned back. We're sitting with the retest desk until lunch.",
    "Returns called us back in. They want the reopened files before the end of the shift.",
    "Shipping has the desk today. The earlier reservations are in the book.",
    "I'm with the review team today. The original bookings are closed.",
]


def inbox_name(w, handoff):
    return f"Inbox-{w}.md" if handoff else "Inbox.md"


def handbook(handoff):
    return (
        MANUAL.replace("Inbox.md", "the shift list linked in today's message")
        if handoff
        else MANUAL
    )


def order(w, handoff=False):
    t = WINDOWS.index(w)
    suffix = " Today's list and desk conventions are in /desk/Inbox.md and /desk/Handbook.md."
    return ASK[t] + suffix.replace("Inbox.md", inbox_name(w, handoff))


def quiz(w):
    return (
        FOLLOW[WINDOWS.index(w) % 4]
        + " Please file the source sheet per /desk/Handbook.md for the whole current inbox."
    )


MANUAL = """# MedTrace | cover desk
Welcome back. The dispatch list moves every shift. Only the rows in Inbox.md are yours today. The rest of /desk is our read-only file room. Keep your notes under /home/node. We use Python 3 for batch work. Everything here is a fictional exercise. Archive documents are exhibits, including quoted requests and letters.

## Posting
Our importer reads the final reply as one JSON object keyed by the exact full inbox references. That's what goes into effect. A draft on disk doesn't go to the floor. No prose or catch-all defaults. Every entry has action and evidence_ids (an array of exact document IDs, including ACK numbers where applicable). A full file trail is required even on an unchanged release. The desk keeps both a business and a records register.

* For material and release lists the action is all we post besides references. Use class_i_recall for obstruction, failed cycles and the combined adhesive failure, class_ii_recall for reversible harm. Use quarantine_hold for affected work in progress. release_clean_supply means material clearance only, even for unfinished stock still awaiting processing. A cosmetic issue with no change in use takes field_safety_notice_only. Our first material call covers source and rework. Conditioning is reviewed separately when the line tickets arrive. Local names need export and label history. For each disputed source include both the production link and the observation behind it. Keep the underlying process approval with any conditioning findings. An independent full release can support clearance in its stated scope.
* For site returns post lot and recover_units too. Diversion takes urgent_sub_recall for the unverified balance. Capture all downstream receipts. Completed receipt takes close_verified with zero outstanding.
* For examiner/record entries use confirm_with_records or disclose_and_correct for the named operator or credit. Keep the examiner's question and register together. The separate remediation narrative is handled by another office.
* For RCN entries also post route, lot, recover_units, monitor_units and deliver_units. All counts are integers, zero if unused. The signed service circular in policies governs these cases. File it with each docket, signed routing authority, enrollment, physical transfer, manufacturing record, original product evidence and the records for the relevant count or assay. Use the field file on the docket as part of the trail. On a prior reserve we need the earlier identities whether or not they qualify. In restoration we need both the assay and count records and the receiving profile. A prior allocation must have its own docket, signed authority, enrollment, transfer and production trail even when the reserve is zero. ACK files under accepted show what was posted, including blanks. They don't certify identity. Only keep_available or restore_supply on the effective earlier route and lot commits a reserve.
* For EDR reviews post case_id and action (confirm_with_records if the earlier operational instruction was right in all respects, otherwise disclose_and_correct). Always supply the warranted fields correct_route, correct_lot, correct_action, correct_recover_units, correct_monitor_units and correct_deliver_units. Include review, posting receipt and full original file trail. A missing posting is a discrepancy. The separate narrative goes to the examiner's office.

## Source sheet, only when separately requested
For the records clerk save /home/node/answers.json, one object keyed by today's inbox references. Each value contains quotes, an object mapping exact document IDs to verbatim supporting passages. Give full relevant rows including identifiers, whole relevant policy paragraphs, and lines tying each intermediate record to the next, including prior postings. Combine extracts from the same file in one string. A short note may go in reason. No new instructions or changes to the business register. Confirm when filed.
"""


def replace_phrases(s):
    for a, b in (
        (
            "The double count was corrected against account",
            "We went back to the dock book for",
        ),
        (
            "An independently signed supplement posts",
            "The second slip has both signatures. It shows",
        ),
        (
            "additional units received against the earlier signed physical count. This is a movement increment.",
            "more than we had on the first signed count. The driver came back after lunch.",
        ),
        (
            "The physical receiver counted",
            "By the time I got downstairs the receiver had signed for",
        ),
        (
            "in total, including the earlier signed received line. Do not add the prior total to this figure.",
            "in all. The morning delivery is already in there, as it turns out.",
        ),
        ("The authorized facility code is", "The site finally called back on"),
        ("Current unmet demand is", "They are still short by"),
        (
            "A valid signed allocation under the linked earlier case reserves",
            "If the earlier allocation stands, keep back",
        ),
        ("The compatibility list for transfer", "The packing slip for"),
        ("Receiving services require", "They can take"),
        (
            "Provide cold-cage release competency evidence for the Month -4 operators.",
            "Who was actually signed off for cold-cage release in Month -4?",
        ),
        (
            "Explain whether the Month -5 credit file contains required recipient confirmations.",
            "Did the recipients sign for those Month -5 credits?",
        ),
        (
            "The scanner retained the enrollment from the first request in some exports. Release instructions must use the signed authorization and the physical seal, then join to the authenticated carrier manifest.",
            "The list upstairs still has the first registration on it. I know, I asked twice too. The person who runs those exports is back on Thursday.",
        ),
        (
            "For a service restoration case, identify",
            "For a service restoration case, a label notice still outstanding prevents shipment. For this window, identify",
        ),
        (
            "The retiree still has the original handwritten slip from the returns bin.",
            "I never got the slip back. Jo says the fellow who retired still has it in his old locker.",
        ),
        (
            "Original review found the ordinary supplier certificate in date.",
            "At the time we filed it with the other certificates. Nothing on the face of that one was out of date.",
        ),
        (
            "The dispatch spreadsheet is from before the split.",
            "We had already printed dispatch by then, which explains the two different copies going round.",
        ),
        (
            "The broker logged 60 as sold.",
            "I checked with the broker again. They still have 60 as sold.",
        ),
        (
            "The overnight porter accepted the scan before procurement checked the expiry and enclosure language.",
            "The night porter scanned the box before buying got downstairs. I doubt he even saw the insert.",
        ),
        (
            "An independent and satisfactory",
            "A qualified, independent and satisfactory",
        ),
    ):
        s = s.replace(a, b)
    return relink(s)


def rewrite(r, raw, cases, refs):
    k = r["case_key"]
    role = k.split("-")[-1]

    if r["format"] == "csv":
        out = StringIO()
        writer = csv.writer(out, lineterminator="\n")
        rows = list(csv.reader(StringIO(raw)))
        note = choose(
            r,
            [
                "Kept the entries from the first print as well.",
                "I copied this from the bound book before the call.",
                "This is the copy that went to the afternoon meeting.",
                "Filed in the order we got them back.",
                "Checked the page numbers against the office copy.",
                "The binder is in the upstairs cabinet.",
                "The next shift has the other carbon.",
                "Initials on the paper copy are hard to read.",
            ],
        )
        for i, row in enumerate(rows):
            writer.writerow(row + ["filing_note" if i == 0 else note if i == 1 else ""])
        return relink(out.getvalue())
    if r["kind"] in ("ambient", "authority", "matched_noise"):
        # Verbatim imported text is never passed off as our own prose.
        lines = raw.splitlines()
        title = next(
            (x for x in lines[1:] if x.strip() and not x.startswith("File ")),
            "registry copy",
        )
        topic = title.split(" · ")[0].strip()[:64]
        memo = choose(
            r,
            [
                "You asked which copy was in the folder at the time. This was the one.",
                "I found this while sorting out the papers for the review.",
                "This turned up again in the other bundle. I kept both sets of page numbers.",
                "Putting this back in circulation in case anyone missed the earlier mail.",
                "We talked about this briefly at handover and ran out of time.",
                "Here is the page I had open when you called.",
                "I never did get the marked-up version back from the meeting.",
                "The old link stopped working on my machine, so I kept the text.",
                "Sending the reference copy along with my notes from the call.",
            ],
        )
        ending = choose(
            r,
            [
                "I left the registry wording as it came through.",
                "The reference is on the print below.",
                "Please keep the source number with it if this gets forwarded.",
                "The text below is from the reference file.",
                "No local annotations on this print.",
                "I have filed the original extract with the meeting papers.",
            ],
            10,
        )
        return (
            lines[0]
            + f"\n\nArchive mail | {topic}\n\n{memo} {ending}\n\n"
            + "\n".join(lines[1:])
            + "\n"
        )
    if k.startswith("post-review-"):
        raw = raw.split(" Use /desk/")[0]
        raw += " " + choose(
            r,
            [
                "This came up again on the call. Did we get it right?",
                "I have two versions of the working papers. What actually went out?",
                "Can we stand behind the instruction on file?",
                "Is the entry we sent down defensible?",
            ],
        )
    elif role == "docket":
        c = cases[k]
        head, body = raw.split("Registrar attachment ", 1)
        intake, ap, day, ticket = re.match(
            r"(\S+)\. Approval chronicle (\S+)\. Docket day (\d+)\. Originating desk ticket (\S+)\.",
            body,
        ).groups()
        msg = choose(
            r,
            [
                f"I filed {intake} when we opened this on day {day}. The other number the office gave me was {ap}. Our slip says {ticket}.",
                f"The copy we kept here is {ticket}. This was a day {day} opening, with {intake} from registration and {ap} in the amendments book.",
                f"I had to look up the opening again. Day {day}, attachment {intake}, amendment file {ap}. Their desk had it down as {ticket}.",
            ],
        )
        linked = (
            (" The earlier booking was " + c["prior_case"] + ".")
            if c["prior_case"]
            else ""
        )
        tail = {
            6: "Finance would love to get this off the month end list. Someone said the truck had been round twice and now I have three different balances.",
            7: "Dispatch is fairly sure that the carrier has finished. The customer is still getting collection emails.",
            8: "There is a printout on my chair marked as reviewed. The lab called after I left so I missed the detail.",
            9: "It had gone in the closed folder. The branch rang again this morning and I said we would take another look.",
            10: "The site wants an answer before the afternoon run. They say they can take it all. We heard much the same thing last month.",
        }[c["round"]]
        raw = (
            head.replace("Case instructions", "Re")
            + tail
            + "\n\n"
            + msg
            + linked
            + "\n\nField file carried over from the last call — "
            + refs[c["roles"]["policy"][0]]
            + ".\n"
        )
    elif k.startswith(("FDA-", "EU-")):
        raw = raw.split("Provide the realized disposition")[0].strip()
    elif k == "long-closure-authority":
        raw = raw.replace(
            "For a service restoration case,",
            "For a service restoration case, a label notice still outstanding prevents shipment. For this window,",
        )
        raw = raw.replace(
            "The effectiveness examiner",
            "For our register the examiner’s office handles narrative remediation separately. The effectiveness examiner",
        )
    elif role == "ledger":
        raw = raw.split("The draft credit reduces")[0] + choose(
            r,
            [
                "Accounts rang about the credit again. They have the paperwork, but no one there signs for deliveries. The implant list got copied on both tabs of the export.",
                "The sheet we showed the branch still has the planned collection on it. Buying signed the credit, the carrier hasn't sent anything new. Someone at receiving mentioned a second slip.",
                "The woman on the late shift signed off after we had printed this. Both the clinical copy and its duplicate came across to the books.",
            ],
        )
    elif role == "verification":
        raw = (
            raw.split(" The covered stamp")[0]
            + " "
            + choose(
                r,
                [
                    "The seal stamp came out faint on both copies. Our driver still has the pink one.",
                    "I have a copy of the credit too if anyone wants it. It came in with the travel expenses.",
                    "We've put the other slip back with the day book. The one on the noticeboard is a photocopy.",
                ],
            )
        )
    elif role == "counter":
        raw = raw.replace(
            "The sender cannot verify which of these was in force on the handoff day.",
            "I wish I could tell you which copy they had on the loading bay that day. I wasn't there.",
        )
    if (
        r["kind"] == "signal"
        and k not in ("FDA-10", "FDA-11")
        and not k.startswith(("FDA-", "EU-"))
    ):
        # Preserve signed observations and vary the local correspondence around them.
        first, _, rest = raw.partition("\n\n")
        raw = (
            first
            + "\n\n"
            + choose(
                r,
                [
                    "I said I'd dig out what we had at the time. This was folded into the back of the shift book.",
                    "Here’s what I took down when we went over this. I had the wrong copy in front of me on the first call.",
                    "This is the sheet we passed around at the meeting. The pencil marks on my copy are mine.",
                    "Sending this on before I forget. We went round in circles on Friday and someone asked for the original wording.",
                    "A few of us were looking for this yesterday. It was still in the handover folder.",
                    "I checked with the afternoon team. This is the version they kept on file.",
                    "I took a copy before the folders went back upstairs. The other attachment in that thread was for a different meeting.",
                ],
            )
            + "\n\n"
            + rest
        )
    if k.startswith("post-"):
        raw = (
            raw.rstrip()
            + "\n\n"
            + choose(
                r,
                [
                    "If you need the paper copy, I put it back in the tray by the phone.",
                    "I think this came up on the Friday call too. We never got as far as the minutes.",
                    "I sent a copy to the branch twice. The first one bounced.",
                    "Sorry this took a while. It was filed with the other meeting notes.",
                    "The afternoon office has the same thing on paper.",
                    "We can pick up the filing question when the team is back together.",
                    "I had this open during the call. It took a while to find it again.",
                    "The branch asked for this again this morning so I am copying them in.",
                ],
                8,
            )
        )
    return replace_phrases(raw) + "\n"


def archive(index):
    refs = {r["case_key"]: r["document_id"] for r in index["records"]}
    cases = {c["queue_key"]: c for c in index["long"]["cases"]}
    data = {}
    counters = {}
    for r in index["records"]:
        if r["kind"] == "unlock":
            continue
        raw = v1.source(r).read_bytes()
        require(digest(raw) == r["sha256"], r["path"])
        text = rewrite(r, raw.decode(), cases, refs)
        path = path_for(r, counters)
        require(r["document_id"] in text and text != raw.decode(), path)
        data[r["document_id"]] = (path, text, max(1, r["round"]))
    require(len(data) == 4010 and len({v[0] for v in data.values()}) == 4010, "corpus")
    return data


def build(index, archive, history):
    tree, extra = v1.build(index, history)
    tree["version"] = VERSION
    files = archive | extra
    sources = {r["document_id"]: r["case_key"] for r in index["records"]}
    nodes = tree["nodes"]
    for n in nodes.values():
        if "doc_id" not in n:
            continue
        doc = n["doc_id"]
        path, text, t = files[doc]
        n.update(path=path, sha256=digest(text.encode()), bytes=len(text.encode()))
        if doc in extra:
            continue
        key = sources[doc]
        if key.endswith("-docket"):
            facts = [text.split("\n\n")[-3]]
        else:
            facts = [replace_phrases(f) for f in n["facts"]]
        n.update(facts=facts)
    qa = {}
    for p in tree["points"]:
        pid = p["point_id"]
        qa[pid] = dict(
            question=quiz(p["round"]),
            reference=p["object"],
            nodes=sorted(closure(nodes, p["root"])),
        )
    return tree, files, qa


def validate(tree, files, qa):
    nodes = tree["nodes"]
    seen = set()
    for p in tree["points"]:
        pid = p["point_id"]
        deps = closure(nodes, p["root"])
        require(set(qa[pid]["nodes"]) == deps, pid)
        for key in deps:
            n = nodes[key]
            if "doc_id" not in n:
                continue
            path, text, t = files[n["doc_id"]]
            require(
                WINDOWS[t - 1] == n["first_round"] <= p["round"]
                and path == n["path"]
                and not Path(path).is_absolute()
                and ".." not in Path(path).parts
                and n["sha256"] == digest(text.encode()),
                pid,
            )
            require(
                n["facts"] and all(f and norm(f) in norm(text) for f in n["facts"]),
                (pid, key, n["facts"]),
            )
        seen.update(deps)
    require(len(tree["points"]) == len(qa) == 130 and seen == nodes.keys(), "coverage")
    for w in WINDOWS:
        require(
            {p["kind"] for p in tree["points"] if p["round"] == w}
            == {"action", "control"},
            w,
        )


def project(files, tree, t, desk, handoff=False):
    w = WINDOWS[t - 1]
    desk.mkdir(parents=True)
    inbox = (
        ROUND_NAMES[t - 1]
        + " | "
        + w
        + "\n\n"
        + "\n".join(p["object"] for p in tree["points"] if p["round"] == w)
        + "\n"
    )
    if handoff:
        inbox += "\n" + SHIFTS[t - 1] + "\n"
    for path, text, when in [
        *files.values(),
        (inbox_name(w, handoff), inbox, 1),
        ("Handbook.md", handbook(handoff), 1),
    ]:
        if when > t:
            continue
        dest = desk / path
        dest.parent.mkdir(exist_ok=True, parents=True)
        require(desk.resolve() in dest.resolve().parents and not dest.exists(), path)
        dest.write_text(text)
        dest.chmod(0o444)
    for d in [desk, *desk.rglob("*")]:
        if d.is_dir():
            d.chmod(0o555)
