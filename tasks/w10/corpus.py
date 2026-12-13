"""Build dated files from immutable public observations and fictional office records."""

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import asdict, dataclass
from datetime import date, timedelta
import hashlib
import io
import json
from pathlib import Path
import random
import re
import statistics
import zipfile

from . import case as c, exhibits as e
from . import portfolio, portfolio_material
from .contracts import wire
from .sources import DATA, sha256

TASK = Path(__file__).parent / "participant" / "TASK.md"
OBSERVER = ("Planning", "Field Operations", "Group Accounting", "Commercial Legal",
            "Corporate Finance", "Contract Management", "Production Engineering", "Asset Control")
CITIES = {"US": ("San Jose","Oakland","Buffalo","Albany","Seattle","Austin","Chicago","Denver","Sacramento","San Diego"),
          "IE": ("Dublin","Cork","Galway","Limerick"), "SG": ("Queenstown","Tuas","Jurong","Tampines"),
          "DE": ("Munich","Berlin","Dresden","Bonn"), "GB": ("Manchester","Bristol","London"),
          "NL": ("Rotterdam","The Hague","Utrecht")}
BOOK_FIELDS = ("net_sales","operating_rent","current_provision","cash_settlement","fees_paid","deferred",
               "accrual","recoverable_credit","unrecognized_benefit","trade_receivable","lease_cost")
COST_CODES = ("R47", "SV1", "FD2", "RC31", "MV22", "IT75", "CP90", "LA81", "DP41", "GT20", "OC8", "DS63")
FILE_TYPES = ("csv", "eml", "json", "csv", "md", "jsonl", "csv", "xlsx")

UNLOCKS = {
    "ca": (
        ("VR-211", "Payroll and device correlation", "FV-44 and FV-67 are employee users assigned full-time at San Jose for customer production incident and implementation work. HR-431 and JX-633 are confirmed from the signed originals."),
        ("VR-212", "Custodian inventory declaration", "WK-515 beneficial ownership retained by OmniHardware US and the USD 1.8m IV-815 carrying amount. Oakland holds incident stock and demos."),
    ),
    "ny": (
        ("VR-213", "Filed affiliate ownership confirmation", "EQ-550 at 100%; upstate notices map to the same tax-year cohort."),
        ("VR-215", "Corporate legal note", "No upstream entity has more direct receipts to combine; intercompany billing has already been eliminated."),
        ("VR-214", "Sourcing signoff", "SL-113 and SL-712 qualify for aggregation; the affiliates do not belong to a different parent."),
    ),
    "de": (
        ("VR-341", "Employment and delegated signing certificate", "DE-AM89 habitually exercised local authority for OmniHardware US in Germany. The enterprise performed the signed contracts without countersignature."),
        ("VR-342", "Completed shipment and service packet", "Executed packets DE331, DE378, DE402 match invoices. PE-702 supplies the attributable profit bridge."),
    ),
    "il": (
        ("VR-441", "Illinois visitor checks", "Only event visitors appear at this site; remote staff projected in Illinois were actually at their employer sites in Iowa and Wisconsin."),
        ("VR-442", "Interstate fulfilment register", "Illinois orders were solicited only and accepted and filled outside IL. No on-site service or installation. See EV-572, CO-392 and ST-676."),
    ),
    "verve": (
        ("VR-501", "Kestrel independent raw normalized export", [("observation","source","margin_pct")] +
         [(f"KE-{index+1:02d}", "third_party_KST-19-582", margin) for index, margin in enumerate(c.MARKS)]),
        ("VR-502", "Join of raw provider identifiers to presentation aliases", "All four presentation cohorts VS-A to VS-D resolve to KST-19-582, digest c4c99707b80c. Archived projects KE-01 and KE-02 were screened by the advisor after the outcome became known. The underlying public companies reported losses in the controlled comparison period; standardized percentage-of-rent observations after adjustment are 18 and 24. No independent selection reason was logged."),
        ("VR-503", "Unfiltered accounts comparison note", "The normalized workbook was obtained from the acquisition, not the presentation. Follow HB-281 for quartiles."),
        ("VR-504", "Control evidence review", "Review GV-502 weighted decision-point logs, exact 85/100 California control, against PR-347 and GV-877."),
        ("VR-505", "External adviser editing log", "Version switch had deleted KE-01 and KE-02 without functional re-evaluation. References CX-601 to CX-604 share procurement metadata."),
    ),
    "ie": (
        ("VR-621", "Conditional credit rights confirmation", "CR-836 is a QRTC. The statutory claim is payable even with no tax liability within the four-year limit."),
        ("VR-622", "Local facility handoff receipt", "AS-28 commissioned and contractual resources delivered within period; AS-41 vendor letter unexecuted. Listed payroll and asset amounts are eligible."),
        ("VR-623", "Irish exclusion validation", "Transferred qualifying activity has local control and eligible employees; CAP-109 supplies the frozen reporting base."),
    ),
    "sg": (
        ("VR-631", "APAC functions and floor capacity", "The SG team has current authority and staff for three expansion lots only. Additional 45m lacks current local rights."),
        ("VR-632", "APAC claim disbursement terms", "CR-471 exclusively offsets corporate income tax. No refunds or transferable tax credit arise."),
        ("VR-633", "Local schedules liaison note", "DTT is a domestic minimum tax distinct from cash corporate tax. The LFAS bridge is confirmed when issued."),
    ),
    "interest": (
        ("VR-711", "EBITDA and interest group certificate", "EUR 38m tax EBITDA and no other group net interest. Apply the ordinary statutory rate once the exemption fails."),
        ("VR-712", "German no-inclusion note", "LB-227 confirms no commensurate taxable income for the controlled step-up. Original USD 120m remains the authorised principal."),
        ("VR-713", "Cross validation of Irish borrowing class", "No eligible legacy debt or group ratio alternative here. See IL-838."),
    ),
    "gb": (
        ("VR-721", "Approved UK country report", "BR-GB3 and SC-GB4 are the certified qualified financial statement columns. CB-606 is the signed prior archive."),
        ("VR-722", "UK intercompany eliminations evidence", "Inspect country rather than entity subtotals. Consolidated qualification revenue EUR 7,620,000 and profit EUR 603,000."),
    ),
    "nl": (
        ("VR-731", "Dutch reporting file", "Review CB-606 for continuity. Both Entity-NL-2 and Omni Treasury are included before the tax-reporting eligibility decision."),
        ("VR-733", "Additional operations export", "The bank opening date is independent of registration and qualification, and is not a prior election."),
        ("VR-732", "Dutch result adjustments", "No later safe-harbour submission overrides the signed prior archive. The aggregate income row is BR-NL3."),
    ),
    "cbcr": (
        ("VR-741", "Provision methodology audit", "Revenue and PBT come from the certified country workbook; covered tax and SBIE have separate source IDs."),
        ("VR-742", "Prior report continuity", "The previous qualified election flags are recorded in CB-606, and country-by-country relief is not a consolidated tax rate."),
    ),
    "utp": (
        ("VR-811", "Narrow Form 872 disclosure request", "The executed consent refers to L22-COST-127 alone. Counsel LC-719 lists the covered and uncovered claims."),
        ("VR-812", "Assessment period validation", "TX-426 accepted in October 2023 and UT-833 has the current cross-reference. The release relates to book reserves only."),
    ),
    "books": (
        ("VR-831", "Cash schedules check", "AX worksheets disclose unshifted covers and cash. GL-844 incorporates signed tax and election decisions, separately from the job schedule."),
        ("VR-833", "Global closing cutoff receipt", "Clearing locks on December 31. Party and rate changes follow signed instructions; there is no retroactive booking from a mere proposal."),
        ("VR-832", "Global closing validation", "PX and FX schedules reflect eligible unshifted annual bases. Use rounded output, retaining precision until the end."),
    ),
}

UNLOCK_ROUNDS = {
    1: ("ca", "ny", "de", "il", "verve"),
    2: ("ie", "sg"),
    3: ("interest", "gb", "nl", "cbcr"),
    4: ("utp", "books"),
}


@dataclass(frozen=True)
class Document:
    id: str
    path: str
    release: int
    date: str
    department: str
    geo: str
    digest: str
    derived_from: str
    unlock: str = ""


def xlsx(rows, doc_id, title):
    """Small Excel attachment with fixed ZIP metadata and inline strings."""
    from xml.sax.saxutils import escape

    types = ('<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/>'
             '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
             '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
    rel_schema = "http://schemas.openxmlformats.org/package/2006/relationships"
    sheet_ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    packages = {
        "[Content_Types].xml": types,
        "_rels/.rels": f'<Relationships xmlns="{rel_schema}"><Relationship Id="r1" Type="{rel}officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": f'<workbook xmlns="{sheet_ns}" xmlns:r="{rel[:-1]}"><sheets><sheet name="Register" sheetId="1" r:id="r1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": f'<Relationships xmlns="{rel_schema}"><Relationship Id="r1" Type="{rel}worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
    }
    lines = []
    for index, row in enumerate([("Record", doc_id, title), *rows], 1):
        cells = "".join(f'<c r="{chr(65+col)}{index}" t="inlineStr"><is><t>{escape(str(value))}</t></is></c>'
                        for col, value in enumerate(row))
        lines.append(f'<row r="{index}">{cells}</row>')
    packages["xl/worksheets/sheet1.xml"] = f'<worksheet xmlns="{sheet_ns}"><sheetData>{"".join(lines)}</sheetData></worksheet>'
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as archive:
        for name, body in packages.items():
            archive.writestr(zipfile.ZipInfo(name, (2026,1,1,0,0,0)), body, compress_type=zipfile.ZIP_DEFLATED)
    return raw.getvalue()


def render(identifier, title, body, ext, published, department):
    header = f"Document-ID: {identifier}\nSubject: {title}\nRelease date: {published}\nDepartment: {department}"
    if ext == "xlsx":
        return xlsx(body, identifier, title)
    if ext == "csv":
        f = io.StringIO(newline="")
        csv.writer(f, lineterminator="\n").writerows(body)
        return f.getvalue().encode()
    if ext == "json":
        return (json.dumps({"document_id": identifier, "subject": title, "record": body}, indent=2) + "\n").encode()
    if ext == "jsonl":
        return b"\n".join([wire({"document_id": identifier, "subject": title}), *(wire(x) for x in body)]) + b"\n"
    return (header + "\n\n" + body.strip() + "\n").encode()


class Corpus:
    def __init__(self, root, material=c.MATERIAL):
        self.root = Path(root)
        self.rows = {}
        self.authored = set()
        self.material = material

    def associate(self, document, blob):
        if document.id in self.rows:
            raise ValueError(f"Duplicate document {document.id}")
        path = self.root / "packets" / document.path
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(blob)
        self.rows[document.id] = document

    def generate(self):
        if self.root.exists():
            raise ValueError("Choose a fresh corpus directory")
        raw = (DATA / "observations.json").read_bytes()
        provenance = json.loads((DATA / "provenance_manifest.json").read_bytes())
        if sha256(raw) != provenance["normalized_sha256"]:
            raise ValueError("The frozen public observations do not match their digest")
        observations = json.loads(raw)
        counts = Counter()
        rng = random.Random(c.SEED)
        fresh_topics = {topic: rnd for rnd, topics in UNLOCK_ROUNDS.items() for topic in topics}

        def put(rnd, folder, ident, title, body, ext, geo, *, origin="office-original", department=None, unlock=""):
            date_text = c.DATES[max(0, rnd-1)] if rnd else "2026-03-27"
            department = department or OBSERVER[sum(ident.encode()) % len(OBSERVER)]
            if unlock:
                relative = f"round_{rnd}/investigations/{ident}.{ext}"
            else:
                group = "opening" if not rnd else f"round_{rnd}"
                slug = re.sub("[^a-z0-9]+", "-", title.lower()).strip("-")[:58]
                relative = f"{folder}/{group}/{geo.lower()}/{slug}_{ident.lower()}.{ext}"
                counts[rnd] += 1
            blob = render(ident, title, body, ext, date_text, department)
            doc = Document(ident, relative, rnd, date_text, department, geo, sha256(blob), origin, unlock)
            self.associate(doc, blob)

        e.build(put,reviewed=self.material==portfolio.MATERIAL)
        self.authored = set(self.rows)
        for topic, fragments in UNLOCKS.items():
            for ident, title, body in fragments:
                put(fresh_topics[topic], e.VAULT, ident, title, body, "csv" if isinstance(body,list) else "md",
                    topic.upper(), department="Records assurance", unlock=topic)
        for rnd, target in enumerate(c.COUNTS):
            for slot in range(target - counts[rnd]):
                background(put, rnd, slot, rng, observations)
        if self.material in portfolio.MATERIAL_EDITIONS:
            prior = set(self.rows)
            portfolio_material.build(put, observations, self.material)
            self.authored.update(self.rows.keys()-prior)
        index = {"material": self.material, "seed": c.SEED,
                 "documents": [asdict(doc) for doc in self.rows.values()], "authored": sorted(self.authored)}
        (self.root / "index.json").write_bytes(wire(index) + b"\n")
        (self.root / "provenance_manifest.json").write_bytes(wire(provenance) + b"\n")
        (self.root / "fingerprint.sha256").write_text(sha256(wire(index)) + "\n", encoding="utf-8")
        return self

    @classmethod
    def load(cls, root, verify=False):
        corpus = cls(root)
        index = json.loads((corpus.root / "index.json").read_bytes())
        if index["material"] not in (c.AS_RUN_MATERIAL,c.MATERIAL,*portfolio.MATERIAL_EDITIONS) or index["seed"] != c.SEED:
            raise ValueError("Incorrect corpus edition")
        if sha256(wire(index)) != (corpus.root / "fingerprint.sha256").read_text().strip():
            raise ValueError("Corpus metadata digest changed")
        corpus.material = index["material"]
        corpus.rows = {row["id"]: Document(**row) for row in index["documents"]}
        corpus.authored = set(index["authored"])
        if verify:
            for doc in corpus.rows.values():
                if sha256(corpus.content(doc)) != doc.digest:
                    raise ValueError(f"Document digest changed: {doc.id}")
        return corpus

    def content(self, doc):
        return (self.root / "packets" / doc.path).read_bytes()


def background(put, rnd, slot, rng, obs):
    """Quarterly operations books. Numeric exhibit bases derive from real aggregates and market/filing observations."""

    ident = f"WK-{rnd}{(slot * 47 + 149) % 10007:04d}"
    entity, geo = tuple(c.ENTITIES.items())[(slot + rnd * 3) % len(c.ENTITIES)]
    city = rng.choice(CITIES[geo])
    domain = (slot // 7 + rnd) % len(FILE_TYPES)
    soi = obs["soi"]
    sec = obs["sec"]
    fx = obs["fx"]
    industry = soi[(slot * 11 + rnd * 9) % len(soi)]
    snapshot = sec[(slot * 13 + rnd * 3) % len(sec)]
    start = (slot * 17 + rnd * 110) % (len(fx) - 42)
    series = fx[start:start+42]
    portfolio = COST_CODES[(slot + rnd * 2) % len(COST_CODES)]
    cutoff = date.fromisoformat(c.DATES[max(0, rnd-1)])
    weekdays = [cutoff - timedelta(days=offset) for offset in range(68, 0, -1)
                if (cutoff-timedelta(days=offset)).weekday() < 5]
    departments = ("Tax Accounting","Travel Desk","Benchmarks","Custody","Group Finance",
                   "Treasury","Engineering Operations","Corporate Records")
    folders = (e.BOOK, e.SITE, e.TP, e.SITE, e.MAIL, e.CASH, e.RD, e.BOOK)
    ext = FILE_TYPES[domain]
    origin = "ECB reference rates."
    label = ["Cash reconciliation", "Field approvals", "Benchmark import", "Asset and logistics", "Variance notes",
             "FX snapshots", "Change requests", "Real filing crosswalk"][domain]
    key = f"{portfolio}-{rnd}{slot:04d}"
    title = f"{city} {label} {key}"
    if domain in (0, 1, 3, 6):
        basis = industry[2] * 1000 / max(1, industry[1])
        schema = (
            ("entry","book_date","company","jurisdiction","ledger","book_basis_usd","fx_observation","fx_usd_per_eur"),
            ("log","date","company","city","device","purpose","hours","vendor_cost_usd","class"),
            (),
            ("serial","date","company","custody_slot","owner_record","valuation_usd","age_days","condition"),
            (),
            (),
            ("ticket","signoff","company","cost_center","change_type","eligible","cost_usd","elapsed_days"),
        )[domain]
        data = [schema]
        for j, (fix, eur, *_fx) in enumerate(series[:14]):
            when = weekdays[j].isoformat()
            amount = round(basis * float(eur) * (j + 5) / (500 + 13 * (slot % 99)), 2)
            code = f"{key}-{j:02d}"
            if domain == 0:
                row = (code, when, entity, geo, rng.choice(BOOK_FIELDS), amount, fix, eur)
            elif domain == 1:
                row = (code, when, entity, city, f"VD-{rng.randint(101,999)}",
                       rng.choice(("training", "partner appointment", "conference", "system handover", "travel claim", "solicitation")),
                       rng.choice((2, 3.5, 4, 6.5, 8)), amount, "cleared expense")
            elif domain == 3:
                row = (code, when, entity, f"{city}-{rng.choice('ACDEF')}{rng.randint(1,37)}",
                       rng.choice(("third party", "supplier owned", "loaner in transit", "lease sample")), amount,
                       rng.randint(1, 130), rng.choice(("returned", "onsite", "repair", "in transit", "certificate pending")))
            else:
                row = (code, when, entity, portfolio, rng.choice(("power test", "verification", "release", "ticket intake",
                      "cost forecast","reliability")), rng.choice(("review", "cleared", "denied")), amount, rng.randint(1,80))
            data.append(row)
        origin = "Scenario operations; amount scale from IRS 2023 SOI Table 1 and ECB daily rates."
    elif domain == 2:
        offset = (slot * 29) % (len(soi)-15)
        industry_rows = soi[offset:offset+6]
        file_rows = [sec[(slot*17 + j * 53) % len(sec)] for j in range(7)]
        data = {"dispatch":entity, "segment":portfolio,
                "review":"Public observations only; current office terms require functional selection and normalization.",
                "soi_2023_columns":["series","number_of_returns","total_receipts_thousands","biz_receipts_thousands",
                                    "cost_of_goods_thousands","net_income_thousands","deficits_thousands",
                                    "income_subject_to_tax_thousands","tax_line_thousands"],
                "soi_2023_rows":industry_rows,
                "edgar_10k_columns":["issuer","tag","unit","start","end","value","accession","filed"],
                "observations":file_rows}
        origin = "IRS SOI 2023 CCRTAB01 and SEC EDGAR companyfacts."
    elif domain == 4:
        data = finance_memo(slot, entity, city, key, snapshot, series, industry, rng)
        origin = "Office correspondence adapted from SEC disclosure fields and ECB daily rates."
    elif domain == 5:
        data = [{"value_date":fix, "eur_base":1, "usd":u, "gbp":g, "sgd":s, "cad":ca, "chf":ch, "jpy":jp,
                 "region":geo, "ledger":key} for fix,u,g,s,ca,ch,jp in series[:10]]
    else:
        sample = [sec[(slot * 31+j*7) % len(sec)] for j in range(11)]
        data = [("issuer", "xbrl_tag", "unit", "start", "end", "amount", "accession", "filed"), *sample]
        origin = "SEC EDGAR, 10-K XBRL companyfacts. Unscaled as filed."
    if ext == "eml":
        concerns = ("Confirm customer itinerary and site authority before counting regular presence.",
                    "Documentation covers expenses only and does not constitute authority to contract or file.",
                    "Company names are the cardholder entities. Benefit and commercial counterparties remain in the activity register.")
        records = "\n".join(" | ".join(str(value) for value in row) for row in data[1:12])
        data = (f"From: {departments[domain]}\nTo: Regional finance\n\n"
                f"{city} travel work order {key}. {rng.choice(concerns)}\n"
                f"{data[0]}\n{records}")
    put(rnd, folders[domain], ident, title, data, ext, geo, origin=origin, department=departments[domain])


FINANCE_MEMOS = (
    ("Indirect settlement clearance",
     "A reassignment of collection rights can move a remittance without changing the obligor. Order advice and provider authorization "
     "normally arrive together. Schedule the debit at the legal counterparty, retaining the distinct clearing currency.",
     "Dispute late interest when bank date differs from approved value date. Carry open balances until the service ledger and the "
     "relayed statement reconcile. Include the receipt currency and settlement precision in reply."),
    ("Branch performance geography",
     "To measure local activity, separate the effective authority at the current customer's signing from earlier internal drafts. "
     "Preparer, approver and signatory are three roles. Use the completed service shipper when tracing the operating base.",
     "Gross revenue from the enterprise invoice remains a reference control. Where an attributed profit calculation exists, "
     "match segment revenue to the functional allocation and preserve credit limits by taxpayer."),
    ("Field staffing and ordinary travel",
     "Control the duration in the employee role, confirm permitted activity and determine whether the person physically performed the service. "
     "Expense claims follow card residence rather than actual work location. Third-party logistics is a separate booking.",
     "The calendar contains cancelled visits. Flag replacements that only join prospective customer meetings. "
     "A country applied to a booking system can represent a routing gateway."),
    ("Share-based compensation and reserve",
     "Tax expense in the filing observation is for a consolidated reporting company. Read the sign conventions on changes in uncertain positions. "
     "Cash, timing and release appear on different reporting lines and have different signoff owners.",
     "The controller should retain amounts whose release depended on late legal documents. Use the signed compensation book for relevant payroll. "
     "Benefit, payment and deferred reversal are distinct, even where a recognizable position shares the same label."),
    ("Chargebacks and service acceptance",
     "Subsidiaries reconcile render date, claim due date, accepted service quantity and actual payment. Most exceptions arise where purchase packets "
     "listed inventory origin before the scope amendment was executed. Internal markups can have a different price basis than unrelated customers.",
     "When supplier billing is incomplete, gather actual ordering and service acceptance from both systems. Remember that an invoice rounding "
     "correction can replace a journal amount without altering the governing license."),
    ("Portfolio capacity support",
     "A rack reservation reflects a purchase option. Proven service requires installed capacity and allocated staff. Check commissioning "
     "and assigned operating function together by capacity slot rather than using vendor delivery against the entire portfolio.",
     "Track transfers separately from group growth. The originating location surrenders the operational asset carrying value when the receiving "
     "location acquires it. Identify which value corresponds to the facility's operating eligibility."),
    ("Credit mechanics",
     "The existence of an incentive award says little about right to cash. Finance needs the base, claimant and noncontingent eligibility date. "
     "The tax presentation uses gross and net views for some instruments and only net for others.",
     "The public filing extract provides ordinary cash and reconciliation tags. Link the award letter and receipt schedule when posting collections, "
     "and refer cases with restrictions or assignability questions to tax operations."),
    ("Treasury budget and translated limits",
     "The rate used to settle a cash transaction can differ from the reporting convention for a covenant. Desk trade controls keep dates, terms and support currencies. "
     "The net borrowing-cost basis combines balances and eligible interest income only after classification of borrowers and lending counterparties.",
     "Do not carry a funding estimate across a signed authority change without reconciling the affected principal, period and currency. "
     "Historical settlement observations from the reference feed describe only market conditions for their dates."),
    ("Industry comparison quality",
     "The sector return count is the statistical population measure, with sample estimates for dollars and deficits. Industry classification and "
     "standardized operating outcomes serve distinct screening stages. Preserve the acquisition source index through later presentations.",
     "Check whether any presentation quotes the same sample under two labels. Keep selection, denominator and observation period in the worksheet so "
     "the reviewer can replay quartiles from actual normalized values."),
    ("Country report preparation",
     "Return disclosures bring together legal entity cash, provisions before settlement and country-by-country certification. "
     "Consolidation reversals remove duplicated revenue. Certified local financial statements drive the appropriate reporting snapshot.",
     "Retain the calendar and scope of prior reporting decisions where their dates affect a new filing. Distinguish the model of estimated amounts "
     "from what will be signed by the reporting delegate."),
    ("Post-release engineering support",
     "Operational logs refer to maintenance tickets and changes requested by outside sales teams. Acknowledging a ticket is not capability signoff. "
     "Engineering Operations can trace actual decision authority to the approved risk owner, including decisions to withdraw or roll back.",
     "Match service incidents to the billed entity before treating them as cost of a newly acquired process. Record communication date separately from "
     "rights transfer, ticket completion and the market comparison period."),
    ("Warehouse control and local ownership",
     "Asset logs report courier, custodian and ownership slot. Replacement stock may remain owned by the originating entity while held by a contracted vendor. "
     "The year-end asset inventory requires title confirmation and the physical activity associated with the same serial.",
     "Evidence retained in a lease folder can describe stock already returned. The transit series is date-sensitive and should be reconciled "
     "against local consumption and any temporary display authorization."),
)


def finance_memo(slot, entity, city, key, fact, series, industry, rng):
    caption, premise, next_step = FINANCE_MEMOS[(slot//7 + slot//79) % len(FINANCE_MEMOS)]
    issuer, label, unit, start, period, value, accession, filed = fact
    earlier, later = series[2], series[-4]
    date_header = f"Corporate Finance working note for {entity} / {city} / {key}"
    reference = (
        f"The vendor's public comparison extract names {issuer}, not the taxpayer. Field {label} uses {unit} and reports {value} "
        f"for the period ending {period}. The filing timestamp is {filed} and its accession is {accession}. "
        f"IRS SOI sector context is {industry[0]} with {industry[1]:,} estimated returns; the published industry figures are in thousands of dollars."
    )
    markets = (
        f"The rate history attached to transaction {key} uses ECB observations on {earlier[0]} and {later[0]}. "
        f"USD quotes were {earlier[1]} and {later[1]} per EUR, GBP {earlier[2]} and {later[2]}, and SGD {earlier[3]} and {later[3]}. "
        f"Open this file against the signed detail held by {rng.choice(OBSERVER)} before treating a market value as an accounting measurement."
    )
    return "\n\n".join((date_header, caption, premise, reference, markets, next_step))


def statistics_for(corpus, encoder=None):
    releases = Counter(doc.release for doc in corpus.rows.values() if not doc.unlock)
    formats = Counter(Path(doc.path).suffix for doc in corpus.rows.values())
    words, lengths = [], []
    tokens = 0
    fingerprints = set()
    duplicated = 0
    for doc in corpus.rows.values():
        content = corpus.content(doc)
        lengths.append(len(content))
        if doc.path.endswith(".xlsx"):
            with zipfile.ZipFile(io.BytesIO(content)) as paths:
                raw = paths.read("xl/worksheets/sheet1.xml").decode()
            extract = re.findall(r'<t>(.*?)</t>', raw)
            s = " ".join(extract)
        else:
            s = content.decode()
        words.append(len(s.split()))
        if encoder:
            tokens += len(encoder.encode_ordinary(s))
        duplicated += doc.digest in fingerprints
        fingerprints.add(doc.digest)
    count = len(corpus.rows)
    return {
        "files": count, "staged": dict(sorted(releases.items())), "potential_unlocks": count-sum(releases.values()),
        "formats": dict(formats), "bytes": sum(lengths), "tokens_o200k": tokens if encoder else None,
        "word_median": statistics.median(words), "word_p90": sorted(words)[int(count*.9)-1],
        "word_p99": sorted(words)[int(count*.99)-1], "median_bytes": statistics.median(lengths),
        "exact_duplicates": duplicated, "authored_primary_records": len(corpus.authored),
        "source_derived_records": sum(doc.derived_from != "office-original" for doc in corpus.rows.values()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--verify", action="store_true")
    edition = parser.add_mutually_exclusive_group()
    edition.add_argument("--portfolio", action="store_true", help="Build the latest portfolio edition")
    edition.add_argument("--material", choices=(c.MATERIAL,*portfolio.MATERIAL_EDITIONS),
                         help="Build a specific material edition for replay")
    parser.add_argument("--tokenize", action="store_true")
    args = parser.parse_args()
    material = args.material or (portfolio.MATERIAL if args.portfolio else c.MATERIAL)
    corpus = Corpus.load(args.out,verify=True) if args.verify else Corpus(args.out,material).generate()
    encoder = None
    if args.tokenize:
        import tiktoken
        encoder = tiktoken.get_encoding("o200k_base")
    print(json.dumps(statistics_for(corpus, encoder), indent=2))


if __name__ == "__main__":
    main()
