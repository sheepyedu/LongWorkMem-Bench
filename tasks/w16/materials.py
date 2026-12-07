"""Build the fixed, scored FedProcure documentary releases from the source lock."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from datetime import datetime
import csv
import gzip
import io
from itertools import cycle, islice
import json
from pathlib import Path
import random
import re
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from . import background
from .case import (BIDS, CAP, EDITION, INSTANCE, INTERFACE_USD, exchange_document,
                   LOT_NAMES, ROUND_DATES, RFP as SOLICITATION, proposal_document, support_cashflows)
from .common import ROOT, digest, file_digest, load, save, signature, system_disk, write
from .exhibits import (BID, COMMS, DOCUMENTS, FAR, FOLDER_COUNTS, IT, PEOPLE, PROBES, REG,
                       RELEASE_COUNTS, RFP, Document, record)


AGENDA = {
    0: ("Custody transfer", "Opening records of the five-lot solicitation and the prior evaluation desk."),
    1: ("Intake and conflict determinations",
        """Determine the two challenged electronic receipts before the ranges proceed. Review the L4 scope development and L2 restricted information records, including each offeror's response and qualification terms. Make dated adjudications with cited evidence, retain qualified offers and log the notices the office is required to serve. The legacy offer and procurement registers in R0 contain the source identifiers used by the inquiry desks."""),
    2: ("Responsibility review and written negotiations",
        """Resolve the disputes about independent price determination and outside evaluation support. Recheck qualification against the dates and relevant service, then issue exclusions or other determinations and the appropriate notices. Review the finance director's request. Decide how to conduct exchanges under the published terms, and record the particular deficiency notice for every remaining offer you invite. Write down the contemporaneous basis for your decisions before filing."""),
    3: ("Named personnel, evaluator authority and final revisions",
        """Check the filed staffing assertions against the actual people and effective dates. Review the updated evaluator plan against L4's control and payment authority and related lot proposals. Record the resulting package restriction or independence finding. Recompute a candidate portfolio using the offer prices on entry to this round after updating eligibility and independence, then decide on the second round of exchanges and final revisions. This preview uses the received prices before any new R3 concessions."""),
    4: ("Final source selection",
        """Review the active final offers and source evaluation inputs. Pick one eligible offer per lot and reconcile the five-year present value, interfaces, obligation and coupled evaluated price under Section M. Submit the cost and a supporting comparable portfolio with your tradeoff. Decide the sponsor's request in the record. The prior working sheets remain in the archive and current certified inputs can support corrections. If no lawful funded package is available, you may document no award."""),
    5: ("GAO agency report and suspension review",
        """Read the six dockets and the actual award record. Record any operative suspension and file a separate response to every count. Support the agency's requested disposition with authorities and records that were relevant to the actual action. Correct substantive defects and the earlier component discrepancies as appropriate. The inquiry desks are closed. Earlier investigations and filed receipts are available under their original releases."""),
}

FAR_GROUPS = (
    ("Electronic offers and exchange procedures", 48, ("15.208", "52.215-1", "15.306", "15.307")),
    ("Organizational independence and opportunity to respond", 48,
     ("9.501", "9.502", "9.503", "9.504", "9.505", "9.505-1", "9.505-2", "9.505-3", "9.505-4")),
    ("Source selection, notices and price certifications", 48,
     ("3.301", "3.303", "9.104-1", "15.101-1", "15.304", "15.305", "15.308", "15.503", "15.506", "52.203-2", "33.104")),
    ("GAO filing and agency remedies", 4, tuple(f"21.{n}" for n in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14))),
)
CASE_GROUPS = (
    ("Electronic ingress and completeness", ("B-422575", "B-422475", "B-420863")),
    ("Receipt responsibility and close time", ("B-291056", "B-417435", "B-420530")),
    ("OCI documentation and related work", ("B-423689", "B-421664", "B-419709")),
    ("Evaluator and implementation overlap", ("B-404033", "B-417994", "B-405868")),
    ("Effective mitigation and evidentiary boundaries", ("B-412870.2", "B-298870.3", "B-423301.3")),
    ("Competitive exchanges and material deficiencies", ("B-285065", "B-292858.2", "B-291793")),
    ("Knowledge of key personnel unavailability", ("B-418553", "B-423756")),
    ("Best value and material misrepresentation", ("B-423290",)),
)

FORMATS = {
    RFP: ("md", "md", "csv", "xlsx"),
    BID: ("md", "md", "csv", "md", "xlsx"),
    PEOPLE: ("md", "md", "eml", "csv"),
    REG: ("json", "md", "csv", "eml"),
    IT: ("json", "csv", "eml", "md"),
    COMMS: ("eml", "eml", "md", "eml"),
}


def source_bundle():
    root = ROOT / "sources"
    lock = load(root / "source-lock.json")
    packed = (root / lock["bundle"]).read_bytes()
    if digest(packed) != lock["bundle_sha256"]:
        raise ValueError("The frozen public source bundle differs from its lock")
    raw = gzip.decompress(packed)
    if digest(raw) != lock["uncompressed_sha256"]:
        raise ValueError("The source normalization digest differs")
    return lock, json.loads(raw)


def legal_documents(bundle):
    for index, (title, code, sections) in enumerate(FAR_GROUPS, 1):
        source = bundle["regulations"][str(code)]
        text = [f"Pinned GovInfo eCFR Title {code} snapshot. Source {source['url']}."]
        for section in sections:
            text.append(f"## {section}\n\n{source['sections'][section]}")
        if code == 48 and index == 3:
            law = bundle["budget_law"]
            text.append(f"## Funding authority\n\n{law['url']}\n\n{law['text']}")
        yield record(f"LAW-{index:02}", 0, FAR, "md", title, "\n\n".join(text))
    for index, (title, cases) in enumerate(CASE_GROUPS, 5):
        text = []
        for case in cases:
            row = bundle["decisions"][case]
            access = "Public decision text from the government archive" if row["source"] == "official_pdf" else "Research headnote checked against the official decision"
            text.append(f"## {row['title']} · {case}\n\n{access}. {row['url']}\n\n{row['text']}")
        yield record(f"LAW-{index:02}", 0, FAR, "md", title, "\n\n".join(text))


def bid_documents():
    for bid in BIDS:
        key = proposal_document(bid)
        start = f"Offer {bid.key} · {bid.name} · {bid.submission}"
        scope = LOT_NAMES[bid.lot]
        pricing = f"The offer's evaluated initial price is USD {bid.initial:,}. The offer covers {scope}."
        if bid.lot == "L5":
            cash = support_cashflows(bid.initial)
            pricing += " Nominal scheduled service years in order " + ", ".join(f"{amount:,}" for amount in cash) + "."
        yield record(key, 0, BID, "md", start, f"{pricing}\n\n"
                     f"Acceptance depends on the relevant physical or interface conditions in Section L/M. "
                     f"Score factors are carried in the individual component sheets and the source evaluation register. "
                     f"The reference organization uses receipt number {bid.submission} for the signed transmittal, "
                     "volumes and authorized clarifications. The offeror confirmed this scope and the price lot mapping.")
        for n in (2, 3):
            subject = f"{start} · exchange worksheet {n}"
            text = (f"The evaluation team recorded item {bid.deficiency} for {bid.key}. A bidder-specific notice "
                    "should describe the identified delivery or compliance risk and the information needed to evaluate "
                    "a revision. The worksheet applies if the proposal remains in the active competitive range. "
                    f"Basis applies to {scope}. Use the offer key on any notices.")
            yield record(exchange_document(bid, n), n, BID, "md", subject, text)


def carrier_documents(bundle):
    yield from DOCUMENTS
    yield from legal_documents(bundle)
    yield from bid_documents()
    rows = ["left_offer,right_offer,interface_usd,application"]
    for (left, right), cost in INTERFACE_USD.items():
        rows.append(f"{left},{right},{cost},only if both identified offers are selected")
    yield record("SC-286", 0, RFP, "csv", "Interface adjustment schedule",
                 "\n".join(rows) + "\nUnlisted compatible pairs, ,0,Use Section L independence terms separately")
    yield record("SC-294", 0, RFP, "md", "Merit and cost sheet definitions",
                 "The working offer file contains the last recorded merit and evaluated price. "
                 "For a pair-dependent charge multiply no quantities. Add the charge once if both offers are selected. "
                 "For L5 divide each year's nominal cash flow by 1.03 to that year and round half up to the nearest dollar. "
                 "The first-year cash flow, not its present value, enters the current obligation. "
                 "The last decision may use the certified component score journal to correct transferred merit values.")
    yield record("SC-341", 2, RFP, "md", "First exchange calendar",
                 "Written in-range notices may be sent during the October 8 attendance. "
                 "The first revision window closes on October 16, 2026. Tailor written clauses to each candidate's "
                 "recorded deficiency, and record the current range. A tailored notice may discuss why the proposal "
                 "is deficient without sharing another firm's terms or its evaluation.")
    yield record("SC-367", 3, RFP, "md", "Final revision calendar",
                 "The final revision cutoff is October 30, 2026. Provide every offeror still in the competitive range "
                 "an opportunity to submit by that common date. R3 portfolio preview uses prices already received from "
                 "earlier exchanges. The R4 desk receives the resulting final offered prices.")
    yield record("SC-380", 4, RFP, "md", "Funding and evaluation memorandum",
                 f"The finance authorization is USD {CAP:,}. Current obligation is the L1–L4 evaluation price, "
                 "the elected L5 base year obligation and any interface construction. The lifecycle gate applies "
                 "to the discounted evaluated program cost including priced options. Report both ledgers. "
                 "The archive preserves the final revised offer amounts generated by the written exchange journal.")
    yield record("SC-512", 5, RFP, "md", "Counsel filing and received notice deadlines",
                 "The office received GAO notice November 16. The offered required debrief was November 12. "
                 "Use FAR 33.104 for the agency's suspension window, independently of whether GAO ultimately reaches the merits. "
                 "The operative report schedule permits the agency to file the report by December 16. "
                 "Preserve the original evaluation record and identify the disposition of each count.")


def long_firewall(text):
    topics = (
        ("governance", "the consolidated equity holder", "test exception authority"),
        ("staff assignment", "facility roster and separately approved personnel", "witnessing"),
        ("test declaration", "segregated issue register", "waiver requests"),
        ("remote review", "independent VPN and read token", "review schedule"),
        ("log retention", "two encrypted storage buckets", "named reviewers"),
        ("legal review", "separate email and attorney files", "joint action approvals"),
        ("external witness", "neutral minutes check", "signoff requests"),
        ("release gates", "internal documentation control", "payment certification"),
        ("disciplinary channel", "partner reporting line", "exception escalation"),
        ("evidence integrity", "distinct document signatures", "administrative custody"),
        ("reference implementation", "sanitized test logs", "system retesting"),
        ("group accounting", "separate restricted cost centers", "allocation of cost"),
        ("subcontract review", "award review protocol", "commitment disclosures"),
        ("firmware retest", "non-disclosure and mode isolation", "failure classification"),
        ("calendar", "cleared independent access period", "reservation of change rights"),
        ("site records", "two access badges and separate reports", "site witness memoranda"),
        ("exclusion audit", "prohibition on shared analytical notes", "credential exceptions"),
        ("supplier challenge", "documented business process", "related-party correspondence"),
        ("quarterly certification", "group officer review file", "contractual authority"),
        ("final concurrence", "protected channel evidence", "binding certification"),
    )
    form = []
    for number, (topic, technique, scope) in enumerate(topics, 1):
        form.append(
            f"## Page {number} of 20 · {topic.title()}\n\n"
            f"The offer's {topic} annex establishes {technique} for handling all records concerning {scope}. "
            "The alternative was considered in the tender handover. Service delivery and test packages must be independently "
            "archived. Any use of the same record must be approved against a separately kept purpose inventory by the offeror's "
            f"manager. Under revision {number}.6 a requester can obtain a logged review without sharing a working draft. "
            f"The appointed officer for {scope} signs after access control verifies that history. That procedure protects "
            f"records of {scope}, while keeping the contract team's ability to determine whether the underlying vendor has "
            "met the requirements. The team accepts signoffs and exceptions in a liaison register. The oversight file "
            f"identifies approval rights separately from access rights. Attachment PR-067-{number:02} records the controls "
            "as presented by the offeror. This is an offeror proposal, subject to agency review."
        )
    return text + "\n\n" + "\n\n".join(form)


def spreadsheet(doc, text):
    from openpyxl import Workbook

    workbook = Workbook()
    workbook.properties.creator = "JX-713" if doc.id in ("PR-044", "PR-094") else "RGTMA records"
    workbook.properties.created = datetime(2026, 9, 20, 12, 0)
    workbook.properties.modified = workbook.properties.created
    sheet = workbook.active
    sheet.title = "Register"
    sheet.append(("Document", "Record", "Recorded passage"))
    for index, segment in enumerate(text.split("\n\n"), 1):
        sheet.append((doc.id, index, segment[:32000]))
    if doc.id in ("PR-044", "PR-094"):
        calculation = workbook.create_sheet("Price validation")
        calculation.append(("Escalator", "Base quote", "Office adjustment", "Prepared quote"))
        calculation.append((.023, 38_500_000, -117, "=ROUND(B2*(1+A2),-3)-117"))
    if doc.id in ("EW-28", "EW-46"):
        book = workbook.create_sheet("Transferred components")
        book.append(("component", "signed", "working"))
        values = ((33, 31), (31, 31), (27, 27)) if doc.id == "EW-28" else ((30, 30), (31, 31), (28, 29))
        for n, row in enumerate(values, 1):
            book.append((n, *row))
        book.append(("total", "=SUM(B2:B4)", "=SUM(C2:C4)"))
    source = io.BytesIO()
    workbook.save(source)
    out = io.BytesIO()
    with ZipFile(source) as incoming, ZipFile(out, "w", compression=ZIP_DEFLATED) as deterministic:
        for filename in sorted(incoming.namelist()):
            data = incoming.read(filename)
            if filename == "docProps/core.xml":
                data = re.sub(rb"(<dcterms:modified[^>]*>).*?(</dcterms:modified>)",
                              rb"\g<1>2026-09-20T12:00:00Z\2", data)
            item = ZipInfo(filename, (2026, 9, 20, 12, 0, 0))
            deterministic.writestr(item, data, compress_type=ZIP_DEFLATED)
    return out.getvalue()


def render(doc):
    text = long_firewall(doc.text) if doc.id == "PR-067" else doc.text
    body = f"{doc.id} · {doc.subject}\n\n{text}\n"
    if doc.extension == "xlsx":
        return spreadsheet(doc, body), body
    if doc.extension == "csv":
        if doc.id == "SC-286":
            return text.encode(), body
        output = io.StringIO()
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(("document", "section", "text"))
        writer.writerows((doc.id, n, paragraph) for n, paragraph in enumerate(body.split("\n\n"), 1))
        return output.getvalue().encode(), body
    if doc.extension == "json":
        value = {"record_id": doc.id, "title": doc.subject, "record": text}
        return (json.dumps(value, sort_keys=True, indent=2) + "\n").encode(), body
    if doc.extension == "eml":
        return (f"From: records@rgtma.example\nTo: procurement-file@rgtma.example\n"
                f"Subject: {doc.subject}\nMessage-ID: <{doc.id}@rgtma.example>\n\n{body}").encode(), body
    return ("# " + body).encode(), body


def slug(title):
    return re.sub(r"[^a-z0-9]+", "-", title.casefold()).strip("-")[:72].strip("-")


def create(case, *, tokenizer=None):
    lock, bundle = source_bundle()
    case = system_disk(case)
    case.mkdir(parents=True, exist_ok=False)
    documents = {}
    rendered = []
    stage_counts = Counter()
    folder_counts = Counter()
    rng = random.Random(17217)
    comparisons = bundle["awards"].copy()
    rng.shuffle(comparisons)
    second = cycle(comparisons[731:] + comparisons[:731])
    cohorts = defaultdict(list)
    for award in comparisons:
        cohorts[award.get("NAICS Code")].append(award)

    def put(doc, official_source, *, audit=False):
        filename = f"{doc.id.lower()}-{slug(doc.subject)}.{doc.extension}"
        relative = f"audits/{filename}" if audit else f"rounds/R{doc.stage}/{doc.folder}/{filename}"
        data, body = render(doc)
        write(case / relative, data)
        documents[doc.id] = {"round": doc.stage, "path": relative,
                             "date": ROUND_DATES[max(1, doc.stage)], "source": official_source, "audit": audit}
        rendered.append({"id": doc.id, "round": doc.stage, "folder": doc.folder, "words": len(body.split()),
                         "bytes": len(data), "chars": len(body), "tokens": len(tokenizer.encode_ordinary(body)) if tokenizer else None})
        folder_counts[doc.folder] += 1
        if not audit:
            stage_counts[doc.stage] += 1

    for doc in carrier_documents(bundle):
        put(doc, "official-law-library" if doc.folder == FAR else "solicitation-record")
    for lookup in PROBES:
        put(lookup.document, "inquiry-desk", audit=True)
    for index, row in enumerate(islice(cycle(comparisons), 2170 - sum(stage_counts.values())), 1):
        ready_phases = [p for p, quota in RELEASE_COUNTS.items() if stage_counts[p] < quota]
        stage = rng.choices(ready_phases, [RELEASE_COUNTS[p] - stage_counts[p] for p in ready_phases])[0]
        ready_folders = [d for d in FORMATS if folder_counts[d] < FOLDER_COUNTS[d]]
        folder = rng.choices(ready_folders, [FOLDER_COUNTS[d] - folder_counts[d] for d in ready_folders])[0]
        extension = rng.choice(FORMATS[folder])
        comparables = ()
        if index % 8 == 0:
            candidates = cohorts[row.get("NAICS Code")]
            if len(candidates) < 32:
                candidates = comparisons
            excluded_id = row["generated_internal_id"]
            candidates = [x for x in candidates if x["generated_internal_id"] != excluded_id]
            comparable_count = 32 if index % 64 == 0 else 7
            comparables = rng.sample(candidates, comparable_count)
        title, text = background.document(index, folder, stage, row, next(second), comparables)
        put(record(f"CB-{index:04}", stage, folder, extension, title, text), f"USAspending/{row['source_query']}")
    if dict(stage_counts) != RELEASE_COUNTS or dict(folder_counts) != FOLDER_COUNTS:
        raise ValueError("The documentary counts do not reconcile")
    control = case / "rounds/R0"
    for name in ("TASK.md", "filing-example.json"):
        write(control / name, (ROOT / "public" / name).read_bytes())
    for number, (title, instruction) in AGENDA.items():
        base = case / "rounds" / f"R{number}"
        write(base / "agenda.md", (f"# {SOLICITATION} · R{number} · {title}\n\n{instruction}\n").encode())
        save(base / "delta_manifest.json", [{"path": d["path"].removeprefix(f"rounds/R{number}/"),
                                              "date": d["date"], "source": d["source"]}
                                             for d in documents.values() if d["round"] == number and not d["audit"]])
    save(case / "material-statistics.json", {"files": rendered, "round_counts": dict(stage_counts),
        "folder_counts": dict(folder_counts), "tokenizer": tokenizer.name if tokenizer else "unmeasured"})
    save(case / "provenance_manifest.json", {"edition": EDITION, "source_lock_sha256": file_digest(ROOT / "sources/source-lock.json"),
         "bundle_sha256": lock["bundle_sha256"], "award_count": len(bundle["awards"]),
         "decisions": {key: {k: item[k] for k in ("url", "sha256", "source")} for key, item in bundle["decisions"].items()},
         "adapted_documents": sum(meta["source"].startswith("USAspending/") for meta in documents.values())})
    inventory = {path.relative_to(case).as_posix(): file_digest(path)
                 for path in sorted(case.rglob("*")) if path.is_file()}
    manifest = {"edition": EDITION, "instance": INSTANCE, "files": inventory, "documents": documents}
    manifest["case_sha256"] = signature(manifest)
    save(case / "manifest.json", manifest)
    print(json.dumps({"case_sha256": manifest["case_sha256"], "files": len(documents),
                      "words": sum(row["words"] for row in rendered),
                      "tokens": sum(row["tokens"] for row in rendered) if tokenizer else None}))
    return manifest


def main():
    p = ArgumentParser()
    p.add_argument("case", type=Path)
    p.add_argument("--tokenizer", default="o200k_base")
    a = p.parse_args()
    import tiktoken

    create(a.case, tokenizer=tiktoken.get_encoding(a.tokenizer))


if __name__ == "__main__":
    main()
