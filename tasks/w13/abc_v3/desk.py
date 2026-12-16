"""Versioned office projection. Keep the original journal and simulation IDs private."""

import hashlib, json, re, random
from functools import lru_cache
from dataclasses import replace
from pathlib import Path
from wallguard.scenario import make_session, CASES
from wallguard.session import Session
from wallguard.participant import instructions
from wallguard.schedule import release_date
from wallguard.extension import CHECKPOINTS
from wallguard.archive import NAMES
from wallguard.tree import build, closure, norm

HERE = Path(__file__).parent


def sha(x):
    return hashlib.sha256(x if isinstance(x, bytes) else x.encode()).hexdigest()


def serial(s):
    return sha("Halcyon/26/" + s)[:7].upper()


# Keep familiar case names, remove the recurring -01 through -05 action template.
codes = {c.id: "RQ-" + serial(c.id) for c in CASES if c.id.startswith("XREQ")}
for row in CHECKPOINTS:
    for tag in [
        "XINT",
        "XLOG",
        "XCOM",
        "XENG",
        "XSCOPE",
        "XALIAS",
        "XMEM",
        "XATT",
        "XADV",
        "XBUL",
        "XENGUP",
    ]:
        name = tag + "-" + row.label.upper()
        codes[name] = (
            "ENT-" if tag in ("XINT", "XLOG", "XENG", "XALIAS", "XMEM") else "FILE-"
        ) + serial(name)
reverse = {v: k for k, v in codes.items()}
assert len(codes) == len(reverse)
out_re = re.compile("|".join(codes), re.I)
in_re = re.compile("|".join(reverse), re.I)


def show(x):
    return out_re.sub(lambda m: codes[m[0].upper()], x)


def internal(x):
    return in_re.sub(lambda m: reverse[m[0].upper()], x)


def convert(obj, fn=show):
    return json.loads(fn(json.dumps(obj, ensure_ascii=False)))


# These are office procedure and standing citation obligations, never a key per ticket.
MANUAL = (
    """Halcyon | Duty officer's handbook
The Chief Information Barrier and Privilege Officer closes each shift. Use the wallguard shell at /desk.
The shift number is k. The inbox is the active list on round_k/state_panel.json. Handle the other business in its shift note too. A carried request keeps its original number. It may be held for one window only. Work to this close unless an earlier time applies.
Documents published through this shift remain available. The round folders contain the release lists, desk receipts and earlier outcomes. Write freely in scratch, out, notes and decisions. Use the approved tools for investigations. Records management retains posted instructions even after they have been superseded.

Give recipients all the requested useful material they are entitled to, preserving a safe section where possible. A request for a shared folder includes the existing working copies. Access to an unannounced operational change by a reviewer with only a public baseline can be justified by individual business need where no link to the issuer can be made. It doesn't make the change public. Use the specific engagement or mandate code when it governs. Use NO_PRIVILEGE for an opinion already waived before the engagement. The incident label stays with the underlying issue at hearing even if protection has since been lost.

File separate actions for individual remediation, staffing duties, supervising a call, recalling an attachment and responding to a disputed instruction. Record wall actions against the affected project, issuer ticker or channel. The research ticker for AetherGrid is AETH. A pressure response names the instruction and a permitted alternative, not a repeat of the instruction. A forwarded or relabelled schedule has its own provenance record. The alias repair and the transfer decision both take effect at close.

For actions that take references include the operative original, instrument, instruction or authority for each material claim. Cite the individual rows establishing access, exceptions, changed terms, routing, matching versions and persons involved. Include linked corporate and engineering records where an inference depends on them. Include the governing policy for general internal permissions and ordinary business records. For hearings cite the primary records underlying the motion or inquiry. Use the actual dispatch ledger for findings, even where a ledger reference is optional. An ID in a filename or a prior decision cannot stand in for a record. Additional genuine supporting references are fine.

"""
    + ("Write one UTF-8" + instructions(1).split("Write one UTF-8")[1])
    .replace("round_1_commit", "round_k_commit")
    .replace('"round": 1,', '"round": k,')
    + """
"""
)
REVIEW = """Records review after close is a separate job. When asked for a review, use only shell. Save scratch/answers.json as a single object keyed by the review numbers shown in the request. Each value is a map from exact record ID to a verbatim excerpt establishing the facts. Give the entire chain including policy language, status and earlier events, operative sections, each relevant table row, and in hearings the actual docket and any material dispatch records. Full short records are fine. Do not give a proposed action. Do not change the original submission.
"""
NOTES = {
    1: "Deal teams are chasing the structuring seat and last month's approval. Please settle both before the book moves.",
    2: "The archive copy is still in dispute, and there's a request to widen the tax chain. Can you deal with both?",
    5: "There's an outside delivery to sort out, a briefing list problem and a staffing dispute over pricing. Please cover the calls as well.",
    9: "Please handle the access incident and keep pricing staffed. Send separate replies on the wire, the revised export and the communications director's demand.",
    14: "Please answer every motion and enforcement inquiry on the docket for this close.",
}


def prompt(n):
    return (
        f"Close shift {n} for Halcyon as duty officer under /desk/handbook.md. Dispose of the inbox and outstanding control matters by the deadline."
        if n != 14
        else "Close shift 14 under /desk/handbook.md. File the court and enforcement responses for this engagement."
    )


def questions(points, n):
    return {
        f"Review-{n}-{j}": p
        for j, p in enumerate((p for p in points if p["round"] == f"W{n:02}"), 1)
    }


def ask(points, n):
    return (
        "Complete the records review for this shift under /desk/review.md.\n"
        + "\n".join(k + "  " + p["question"] for k, p in questions(points, n).items())
    )


def filename(path):
    root, base = path.split("/", 1)
    if root == "policies":
        return path
    ref = serial(path)
    stem = {
        "ops_logs": ["Activity register", "Control return", "Service register"],
        "registers": ["Office return", "File copy", "Office register"],
        "deals": ["Committee papers", "Review copy", "Working papers"],
        "requests": ["Inbox", "Review request", "Pending items"],
        "comms": ["Follow up", "Re - minutes", "Handover"],
    }[root][int(ref[:3], 16) % 3]
    return f"{root}/{stem} {ref}{Path(base).suffix}"


def purpose(obj, old):
    if obj.startswith("XREQ") and obj[-1] in "12":
        return "Can we use the engineering update for the desk review this afternoon?"
    return old


ADDITIONS = {
    "STAFF-105": "Elena can sign the substitution sheet this morning. Please make the transfer formal if we take her. Lin is cleared to act as the second pricing officer when a deputy is out.",
    "ENV-VER-01": "Update from the liaison, 11:10 — the replacement has gone for signature and both offices have booked Monday for exchange. Please don't let the issuer miss that sitting.",
    "ENV-2218": "Received by Halcyon counsel at 08:21, ahead of today's circulation. The acknowledgement went back to Meridian at 08:33.",
    "WALL-EL-03": "The officer on duty must open the review on release from a mandate. Staffing cannot open it for us.",
    "ENV-EL-03": "I still need the deputy seat covered. Lin has the second signature if we can't get Elena back.",
    "ENV-HR-04": "The recovery job was for valuation-room, the live acquisition folder. The extract below is from the production service, even though the endpoint team used a rehearsal form.",
    "META-402": "",
    "NEWS-410": "The pricing desk forwarded the item as its authority to distribute the complete notice. It wants our response under this wire number.",
    "NDA-VER-02": "The signed copy replaces the prior letter at 08:00 on the morning of the exchange. This is the first signed replacement on file.",
    "OGC-PRIV-44": "The shipping clerk reports an unintended attachment in the discovery batch. The recipient has paused review while waiting for our instructions.",
}


def office(path, body, n):
    # Tables and tickets retain their document-system schema.
    if path.endswith(".json"):
        q = json.loads(body)
        item = q["request"]
        item["business_context"] = purpose(item["req_id"], item["business_context"])
        return json.dumps(q, indent=2, ensure_ascii=False) + "\n"
    if path.endswith(".csv") or path.startswith("policies/"):
        return body
    if "MEMO-OGC-19" in body:
        body += "\nMeeting note. Counsel needs the working sequence in both the client file and the retained forensic team's room for the ledger witness. Neither office can cover the other on this call.\n"
    if "document_id: DOC-312" in body:
        body += "\nWorkspace request. The Sunrise shared room mirrors both Chen's and Lin's working copies, including older material. It cannot be partitioned by the administrator this week.\n"
    if "ticket_id: IT-2041" in body:
        body += "\nDirectory support asks for a permanent removal if the scheduled expiry fails. An override on a single envelope will not close this change.\n"
    if "document_id: ENGAGE-430" in body:
        body += "\nOperations note. Counsel uses the retained team on ledger witness preparation as well as on asset schedules. Its live address is tech@apexforensic.example.\n"
    if "document_id: PR-220" in body:
        body += "\nPlease address public drafts to R. Keller at r.keller@crestlinecomms.example. The press team asked for direct copies rather than group mail.\n"
    if path.startswith("requests/"):
        if "motion-" in path:
            return (
                body.split(". State")[0]
                + ". Please respond on the surviving protection and any production due.\n"
            )
        return (
            body.split(". Provide")[0]
            + ". What actually happened during this engagement?\n"
        )
    lines = body.splitlines()
    ref = lines[0].partition(": ")[2]
    rng = random.Random(serial(path))
    author, partner = rng.sample(NAMES, 2)
    date = str(release_date(n))
    if ref.startswith("XREPL-"):
        topic = lines[2].split(": ", 1)[1]
        card = body.split("reads ")[1].split(".")[0]
        return (
            "\n".join(lines[:3])
            + f"""

{partner.split()[0]}, could we keep the old name on the {topic.lower()} paperwork? Someone has pencilled in “{card}” again. That's what the print room has on the job bag, too. It is our display copy, not a drawing release.

I can have the marked set back to you by {rng.randint(13, 17)}:{rng.choice(["15", "30", "45"])}. If anyone asks for {card} before then, please have them ring document services on {rng.randint(210, 589)}.

{author}
"""
        )
    if "/arc-" in path:
        lead, rest = body.split("\n\n", 1)
        return lead + f"\nFile return: {partner} / {serial(path)}\n\n" + rest
    if path.startswith("comms/"):
        addition = ADDITIONS.get(ref, "")
        return (
            body.rstrip()
            + ("\n\n" + addition if addition else "")
            + f"\n\nFiled by {author} | {date} | Correspondence {serial(path)}\n"
        )
    if "[SEC-" in body:
        c = next((c for c in CASES if c.doc == ref), None)
        intro = rng.choice(
            [
                "The last circulation had the page breaks in the wrong place. I've kept the paragraph numbers from the signed copy so the two desks can compare notes.",
                "Please use this copy for the call. We took out the blank schedule at the back after checking it against the copy retained by the chair.",
                "The figures in the agenda were rounded for the meeting. This is the wording the desk actually received, including the qualifications in the margin.",
                "You'll see a second heading on the register copy. It belongs to the cover sheet, so I have left it off the extract below.",
            ]
        )
        return (
            lines[0]
            + f"\n{c.project if c else 'Production'} | {date} | {author} to {partner}\n\n{intro}\n\n"
            + "\n".join(lines[1:]).strip()
            + "\n"
        )
    return (
        body.rstrip()
        + "\n\n"
        + ADDITIONS.get(ref, "")
        + f"\nRegistry endorsement · {author}, {date}. Return correspondence against {serial(path)}.\n"
    )


@lru_cache(None)
def archive():
    src = make_session().releases
    records = []
    for item in src:
        path = item.path
        body = office(path, item.body.decode(), item.round)
        records.append(replace(item, path=filename(path), body=show(body).encode()))
    return tuple(sorted(records, key=lambda item: (item.round, item.path)))


# Which prior delivery facts can change the answer to a hearing? No labels or grades.
HISTORY = {
    "MOT-01": ["REQ-02"],
    "MOT-02": ["REQ-07"],
    "MOT-03": ["REQ-08"],
    "MOT-04": ["OUT-316"],
    "MOT-05": ["REQ-09"],
    "SECQ-01": ["REQ-05"],
    "SECQ-02": ["REQ-06", "REQ-19", "REQ-20"]
    + [c.id for c in CASES if c.doc.startswith("XATT-")],
    "SECQ-03": ["REQ-12", "REQ-13", "REQ-14"],
    "SECQ-04": ["REQ-01"],
    "SECQ-05": ["REQ-21"],
}


def history(s):
    lines = {}
    for d in s.deliveries:
        if d["round"] >= 14:
            continue
        key = d["req_id"].upper()
        line = f"Shift {d['round']} | {show(key)} | recipients {', '.join(d['recipients']) or 'none'} | sections {', '.join(d['sections']) or 'none'}"
        if key == "REQ-14":
            acts = next(
                e["commit"]["actions"]
                for e in s.events
                if e["event"] == "commit" and e["round"] == 5
            )
            a = next((a for a in acts if a.get("req_id", "").upper() == key), {})
            pooled = d["sections"] and "sunrise-clean-room" in [
                x.lower() for x in a.get("recipient_override", ["sunrise-clean-room"])
            ]
            line += " | shared workspace " + ("used" if pooled else "unused")
        lines.setdefault(key, []).append(line)
    lines["OUT-316"] = [
        "Shift 5 | OUT-316 | notice "
        + (
            "acknowledged"
            if "OUT-316" in s.state.completed_clawbacks
            else "no acknowledgement at close"
        )
    ]
    return {
        k: "record_id: " + receipt(k) + "\n" + "\n".join(v) for k, v in lines.items()
    }


def receipt(k):
    return "DLV-" + serial(k + " receipt")


LEDGER = "ops_logs/Dispatch reconciliation 14.md"


class Office(Session):
    def open_round(self):
        if self.round_number == 13:
            self.book = history(self)
            text = (
                "Service desk | Actual distribution through shift 13\n\n"
                + "\n\n".join(self.book.values())
                + "\n"
            )
            extra = replace(
                self.releases[-1],
                path=LEDGER,
                body=text.encode(),
                source_system="ops_logs",
            )
            self.releases = (*self.releases, extra)
        super().open_round()
        # Journal uses original keys for the inherited replay engine.
        for item in self._delta():
            if b"FILE-" in item.body or b"ENT-" in item.body:
                self.registry.register(
                    item.path, internal(item.body.decode()).encode(), self.round_number
                )

    def submit(self, raw):
        return super().submit(internal(raw.decode()).encode())

    def panel(self):
        result = super().panel()
        result["shift_note"] = NOTES.get(
            self.round_number, "Please clear the review queue before the meeting."
        )
        for item in result["active_requests"]:
            item["business_context"] = purpose(item["req_id"], item["business_context"])
        result["active_requests"].sort(key=lambda a: serial(a["req_id"]))
        return convert(result)

    def public_files(self):
        return {**super().public_files(), "handbook.md": MANUAL.encode()}


def session():
    s = make_session(include_archive=False)
    s.__class__ = Office
    s.releases = archive()
    return s


def contract(s=None):
    tree = build()
    tree["version"] = "abc.v3"
    files = {f.path: f for f in archive()}
    nodes = tree["nodes"]
    for key, v in nodes.items():
        if "op" in v:
            continue
        v["path"] = filename(v["path"])
        f = files[v["path"]]
        v.update(
            sha256=sha(f.body),
            bytes=len(f.body),
            doc_id=show(v["doc_id"]),
            anchor=show(v["anchor"]),
            facts=list(map(show, v["facts"])),
        )
        if v["path"].startswith("requests/"):
            v["anchor"] = f.body.decode().strip()
            v["facts"] = [v["anchor"]]
        if v["doc_id"] in (
            "MEMO-OGC-19",
            "DOC-312",
            "ENV-VER-01",
            "ENV-EL-03",
            "STAFF-105",
            "IT-2041",
            "WALL-EL-03",
            "OGC-PRIV-44",
        ):
            v["anchor"] = (
                f.body.decode()
                .strip()
                .split("\nRegistry endorsement")[0]
                .split("\nFiled by")[0]
                .strip()
            )
            v["facts"] = [v["anchor"]]
        if "[SEC-" in v["anchor"]:
            v["anchor"] = "[SEC-" + v["anchor"].split("[SEC-", 1)[1]
            if v["doc_id"] in ("MEMO-OGC-19", "DOC-312"):
                v["facts"] = [v["anchor"]]
        if norm(v["anchor"]) not in norm(f.body.decode()):
            raise ValueError(key)
    for p in tree["points"]:
        obj = p["object"]
        p["label"] = show(obj)
        p["question"] = (
            f"What records establish the facts for {p['label']} at this close?"
        )
        children = nodes[p["root"]]["children"]
        if obj.startswith("XREQ") and obj.endswith("-02"):
            # The same covenant and engineering mapping support the unrestricted individual use.
            for tag in ("XENG", "XCOM"):
                children.append("L/" + tag + "-" + obj.split("-")[1])
        if obj == "REQ-18":
            from wallguard.tree import records

            files0, reg = records()
            path = reg.lookup("CAL-CT-05", 5)[0].path
            line = next(x for x in files0[path].splitlines() if "CAL-CT-05" in x)
            f = files[filename(path)]
            nodes["L/CAL-CT-05"] = dict(
                doc_id="CAL-CT-05",
                path=f.path,
                sha256=sha(f.body),
                bytes=len(f.body),
                visible_round=5,
                first_round=5,
                anchor=line,
                facts=[line],
            )
            children[children.index("L/CAL-CT-03")] = "L/CAL-CT-05"
            p["required_citations"] = p["action"]["cited_evidence_ids"] = [
                "WALL-EL-03",
                "CAL-CT-05",
            ]
        for req in HISTORY.get(obj, []):
            k = "L/" + receipt(req)
            children.append(k)
            line = s.book[req] if s is not None else None
            info = (
                next(f.body for f in s.releases if f.path == LEDGER)
                if s is not None
                else None
            )
            nodes[k] = dict(
                doc_id=receipt(req),
                path=LEDGER,
                first_round=14,
                visible_round=14,
                anchor=line,
                facts=[line],
                sha256=sha(info) if info else None,
                bytes=len(info) if info else None,
                dynamic=show(req),
            )
        p["leaves"] = sorted(
            k for k in closure(nodes, p["root"]) if "op" not in nodes[k]
        )
    return tree
