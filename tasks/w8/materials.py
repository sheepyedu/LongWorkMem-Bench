"""Build the public drive from the dated case docket and frozen, attributed exhibits."""

from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from io import BytesIO
import gzip
import json
import re
from .cases import DAYS, NAMES
from .catalogue import DESKS, Doc, catalogue
from .workpapers import csv_values, workbook

HERE = Path(__file__).parent
SIZES = {
    "hq": (2400, 3100, 4600, 112000),
    "ny": (680, 920, 1450, 30500),
    "brief": (1500, 2250, 3800, 37500),
    "mail": (320, 680, 2100, 142000),
    "engineering": (800, 1150, 1900, 42000),
    "code": (1800, 3600, 7400, 48000),
}
STREAMS = (
    (
        1,
        "briefings",
        "Opening broker handover",
        "The old signatures and port receipts belong to the predecessor. The branch refuses to alter history when the current operator corrects an assessment.",
    ),
    (
        2,
        "hearings",
        "Compiler testimony",
        "The supervisor used the phrase new image to describe both a reflash and an independent compilation. The trace clerk reads FB-27 as a fresh, independently compiled image at Arden. FB-72 identifies a transferred existing binary. Never infer a new compilation from a release signature alone.",
    ),
    (
        2,
        "bulletins",
        "Schedule annex consultation",
        "Loop drawings were lodged by the commissioning team. A scheduled sunset is part of the signed appendix and the office does not automatically renew a concession.",
    ),
    (
        4,
        "hearings",
        "Routing testimony",
        "When the relief broker writes ST it means Stellar Tooling; SP is a separate corporation. The abbreviated alias survived the transfer from the old plant.",
    ),
    (
        4,
        "briefings",
        "Prospective coverage interview",
        "The board records an application by product family and physical issue. A decision requested by this desk can bind the next shift even when a customer renames the goods.",
    ),
    (
        5,
        "hearings",
        "Industry evidence on the replacement proposal",
        "Industry accepts the four models share a sales brochure and disputes that they perform the same operation. The register continues to describe the 61 and 67 with a different physical function. For the signed optical traveller OP-M is metrology acceptance at Arden; OP-R only confirms the instrument was received at the workbench.",
    ),
    (
        6,
        "bulletins",
        "Publication desk statement",
        "The final publication entered the register on Day 138. Exposure before its effective date is measured by the previous treatment. A signed release still needs its historical receipt.",
    ),
    (
        7,
        "briefings",
        "Rework room testimony",
        "The test plaque on the predecessor Q stock represented exposed composite face. Neither the crate nor the internal resin contributed to the recorded surface. A replacement label on P stock did not replace the material.",
    ),
    (
        8,
        "hearings",
        "Optical production evidence",
        "The engineer signed for optical acceptance. In the retained production trail the other signature belongs to the compiler; a quality stamp on a transferred binary cannot substitute.",
    ),
    (
        9,
        "briefings",
        "Relief broker deposition",
        "On ST/compiled-A the prior board was returned before entry and a new board was populated at Marlow. On ST/old-image the original populate-and-test record travels with the goods. The old receipts must be read lot by lot.",
    ),
    (
        10,
        "hearings",
        "Reconsideration testimony",
        "The Aster 41 recovery is expressly retrospective only as to the cash relief provided for the identified window. A lawful initial declaration was not falsified by a later amendment.",
    ),
    (
        11,
        "hearings",
        "Independent examiner on paired devices",
        "For look-alike carriers inspect the installation, not the demonstration rack. The histories of a general device and a single-route machine may use the same commercial label.",
    ),
    (
        12,
        "briefings",
        "Pre-audit close conference",
        "The examination office accepted voluntary corrections through the current attendance. Tendering cash against an innocent supplement does not erase a shortfall on a different line.",
    ),
    (
        13,
        "hearings",
        "Examination conference",
        "A proposed charge is the examiner’s working position. Compare each line against its actual date and serial before accepting it. A conceded opening default can be settled for the offered figure.",
    ),
    (
        13,
        "bulletins",
        "Notice service certificate",
        "Notices were served as five separate docket matters. An admission on one reference is not a waiver on another. Quote the relevant day of the entry or review.",
    ),
    (
        14,
        "briefings",
        "Treasury close conference",
        "The statutory view at entry, the original cash debit and the terminal account can differ. Record them separately; Treasury will exercise the rate and timing model after handover.",
    ),
)
THEMES = {
    "origin": (
        "origin",
        "transformation",
        "manufactur",
        "assembl",
        "board",
        "computer",
        "program",
        "process",
        "printer",
    ),
    "fit": (
        "set",
        "retail",
        "kit",
        "tool",
        "organizer",
        "packing",
        "essential character",
        "case",
    ),
    "surface": (
        "material",
        "outer",
        "plastic",
        "surface",
        "textile",
        "cover",
        "upper",
        "rubber",
        "leather",
    ),
    "optics": (
        "light",
        "electronic",
        "display",
        "instrument",
        "signal",
        "monitor",
        "function",
        "machine",
    ),
    "procedure": (
        "protest",
        "reconsider",
        "revok",
        "modif",
        "notice",
        "decision",
        "previous",
        "ruling",
    ),
}


def identity(s):
    return int.from_bytes(sha256(s.encode()).digest()[:6], "big")


def theme(d):
    t = (d.title + " " + d.body[:300]).lower()
    scores = {k: sum(t.count(word) for word in words) for k, words in THEMES.items()}
    if max(scores.values()):
        return max(scores, key=scores.get)
    return tuple(THEMES)[identity(d.code) % len(THEMES)]


def sizes(docs):
    lengths = {}
    for kind, (low, med, high, total) in SIZES.items():
        group = sorted(
            (x for x in docs if x.kind == kind), key=lambda x: identity(x.code)
        )
        # The named long hearings and audit proposals have their own stipulated size.
        weight = {
            x.code: (
                low + (med - low) * 2 * (i + 0.5) / len(group)
                if i < len(group) / 2
                else med
                + (high - med) * ((i + 0.5 - len(group) / 2) / (len(group) / 2)) ** 2
            )
            for i, x in enumerate(group)
        }
        if kind == "mail":
            # Keep the long approval threads in the upper decile without filling ordinary correspondence.
            for i, x in enumerate(group):
                q = i / (len(group) - 1)
                weight[x.code] = (
                    low + (med - low) * (q / 0.5) ** 1.7
                    if q <= 0.5
                    else med + (1350 - med) * ((q - 0.5) / 0.4) ** 2.4
                    if q <= 0.9
                    else 1350 + (high - 1350) * ((q - 0.9) / 0.1) ** 1.6
                )
        s = sum(weight.values())
        values = {
            k: max(low, min(high, round(v * total / s))) for k, v in weight.items()
        }
        fixed = {
            "HQ-102": 3600,
            "HQ-318": 4200,
            "HQ-402": 3800,
            **{
                q: 1750 + i * 75
                for i, q in enumerate(("CF-86", "CF-31", "CF-64", "CF-52", "CF-97"))
            },
        }
        for pos, v in [
            (0, low),
            (len(group) // 2 - 1, med),
            (len(group) // 2, med),
            (len(group) - 1, high),
        ]:
            if group[pos].code not in fixed:
                fixed[group[pos].code] = v
        if kind == "mail":
            fixed[group[int(0.9 * (len(group) - 1))].code] = 1350
        for k, v in fixed.items():
            if k in values:
                values[k] = v
        delta = total - sum(values.values())
        while delta:
            change = 1 if delta > 0 else -1
            for k in values:
                if k not in fixed and low <= values[k] + change <= high:
                    values[k] += change
                    delta -= change
                    if not delta:
                        break
        lengths.update(values)
    return lengths


class Archive:
    """Allocate consecutive, separately attributed testimony from relevant CROSS files.
    Keep each passage attached to its original decision and issue, including its scope."""

    def __init__(self):
        raw = json.loads(
            gzip.decompress((HERE / "sources/comparative-records.json.gz").read_bytes())
        )
        self.records = raw
        self.stock = {}
        self.titles = {}
        self.by_theme = defaultdict(list)
        for rid, row in sorted(raw.items()):
            title = row["title"]
            s = (title + " " + row["text"][:1700]).lower()
            scores = {k: sum(s.count(w) for w in terms) for k, terms in THEMES.items()}
            for k in sorted(scores, key=scores.get, reverse=True)[:2]:
                self.by_theme[k].append(rid)
            text = row["text"]
            self.stock[rid] = text.split()
            self.titles[rid] = title
        self.offset = Counter()

    def take(self, d, target):
        hint = theme(d)
        ranked = sorted(
            self.stock,
            key=lambda rid: (rid not in self.by_theme[hint], identity(d.code + rid)),
        )
        out = []
        count = 0
        for rid in ranked:
            words = self.stock[rid]
            start = self.offset[rid]
            if len(words) - start < 45:
                continue
            size = min(len(words) - start, max(65, target - count - 18))
            if size < len(words) - start:
                while size > 55 and not words[start + size - 1].endswith(
                    (".", "?", "!")
                ):
                    size -= 1
            body = " ".join(words[start : start + size])
            self.offset[rid] += size
            label = f"Comparative record {rid} | {self.titles[rid]}"
            out.append(label + "\n\n" + body)
            count += len(label.split()) + size
            if count >= target - 46:
                break
        if count < target - 90:
            raise ValueError(
                f"Insufficient distinct archive text for {d.code}, {count}/{target}"
            )
        return out


def narrative(d, exhibits):
    unit = DESKS[identity(d.code) % len(DESKS)]
    name = NAMES[d.n - 1] if d.n else d.title
    forms = {
        "hq": (
            "Headquarters Decision",
            "The panel received a closed comparative record and heard both the applicant and the examining port. The disposition applies only to the merchandise and operative issue identified in this instrument.",
            "Findings and scope",
        ),
        "ny": (
            "Port ruling",
            "The following is the port examiner’s signed disposition on the merchandise presented. A shared invoice description cannot extend this disposition to a different set of physical facts.",
            "Port finding",
        ),
        "brief": (
            "Docket papers",
            "The records clerk filed the representations and exhibits below. The operative status follows the issued instrument and its date. The statement of a party is preserved with its provenance.",
            "Statement entered in the docket",
        ),
        "engineering": (
            "Controlled technical file",
            "Receiving engineering reconciled the production copy against field evidence. Earlier comparison samples are retained to show what changed and which records concern a different commercial article.",
            "Production disposition",
        ),
        "code": (
            "Consolidated code",
            "The signed Meridian text applies to the domestic book. The attached comparative record was placed before the drafting commission; foreign schedules and their numerical rates are illustrative.",
            "Operative article",
        ),
        "mail": (
            "Office correspondence",
            "I have attached the working comparison that our department used on this file. Please retain the disposition with the original lot and date when passing it to the next shift.",
            "Signed case note",
        ),
    }
    typ, intro, head = forms[d.kind]
    blocks = []
    # Place the operative material among the competing accounts. The underlying
    # document structure differs for rulings, examinations, shop notes and email.
    if d.kind == "mail":
        blocks.extend(
            [
                f"From: {unit} <records@meridian.example>\nTo: Meridian trade desk <desk@meridian.example>\nSubject: {d.title}\nX-File: {d.code}\nX-Business-Day: {DAYS[d.shift - 1]}",
                intro,
            ]
        )
    else:
        blocks.extend(
            [
                f"# {d.title}\n\n{typ} | {d.code} | entered Day {DAYS[d.shift - 1]} | {unit}",
                intro,
            ]
        )
    # Separate facts, operative reasoning and qualifications as ordinary original
    # file sections. A single copied holding no longer captures the entire local case.
    main, inc, annex = d.body.partition("Incorporation exhibit ")
    chunks = re.split(r"(?<=[.!?])\s+(?=[A-Z])|\s+\|\s+", main)
    if d.code == "MCU-01":
        pointer = main.find("# Meridian Global Trade")
        if pointer >= 0:
            chunks = re.split(r"(?<=[.!?])\s+(?=[A-Z])", main[:pointer]) + [
                main[pointer:]
            ]
    chunks = [x.strip() for x in chunks if x.strip()]
    if inc:
        chunks.append(inc + annex)
    divisions = min(3, len(chunks)) or 1
    groups = [
        chunks[i * len(chunks) // divisions : (i + 1) * len(chunks) // divisions]
        for i in range(divisions)
    ]
    local_head = {
        "hq": (
            "Merchandise and competing submissions",
            head,
            "Directions to the examining port",
        ),
        "ny": ("Article as examined", head, "Qualifications on release"),
        "brief": (
            "Account placed before the meeting",
            head,
            "Scope recorded by the clerk",
        ),
        "code": ("Field of application", head, "Special provisions and schedules"),
        "engineering": ("Drawing and receiving history", head, "Release annotations"),
        "mail": (
            "Original correspondence",
            head,
            "Follow-up on the retained attachment",
        ),
    }[d.kind]
    passages = []
    for ex in exhibits:
        label, _, rest = ex.partition("\n\n")
        if not rest:
            continue
        sentences = re.split(r"(?<=[.?!])\s+(?=[A-Z“(])", rest)
        parts = max(1, min(4, len(sentences) // 2))
        for i in range(parts):
            body = " ".join(
                sentences[
                    i * len(sentences) // parts : (i + 1) * len(sentences) // parts
                ]
            )
            passages.append(
                (label if i == 0 else "Continuation of " + label) + "\n\n" + body
            )
    for i, group in enumerate(groups):
        begin = i * len(passages) // divisions
        end = (i + 1) * len(passages) // divisions
        local = local_head[i] + "\n\n" + " ".join(group)
        blocks.extend(passages[begin:end])
        blocks.append(local)
    return "\n\n".join(blocks).strip() + "\n"


def stable_xlsx(wb):
    from datetime import datetime

    wb.properties.created = wb.properties.modified = datetime(2024, 1, 1)
    raw = BytesIO()
    wb.save(raw)
    dst = BytesIO()
    with ZipFile(raw) as r, ZipFile(dst, "w", ZIP_DEFLATED) as z:
        for name in sorted(r.namelist()):
            data = r.read(name)
            if name == "docProps/core.xml":
                data = re.sub(
                    rb"<dcterms:modified[^>]*>[^<]+",
                    b'<dcterms:modified xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:type="dcterms:W3CDTF">2024-01-01T00:00:00Z',
                    data,
                )
            info = ZipInfo(name, date_time=(2024, 1, 1, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            z.writestr(info, data)
    return dst.getvalue()


def filename(d):
    ext = {"mail": "eml", "code": "txt", "csv": "csv", "book": "xlsx"}.get(d.kind, "md")
    name = re.sub(r"[^\w .-]+", " ", d.title)
    return f"{d.code} - {name[:78]}.{ext}"


def build(destination):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    docs = catalogue()
    targets = sizes(docs)
    archive = Archive()
    manifest = []
    for d in sorted(docs, key=lambda d: (d.shift, identity(d.code))):
        path = Path(f"{d.shift:02}") / filename(d)
        (destination / path).parent.mkdir(exist_ok=True)
        if d.kind == "book":
            raw = stable_xlsx(workbook(d))
        elif d.kind == "csv":
            raw = csv_values(d).encode()
        else:
            from dataclasses import replace
            from .comparisons import EXHIBITS, EXHIBIT_DOCS

            for tag, code in EXHIBIT_DOCS.items():
                if code == d.code:
                    rid, title, criterion, finding = EXHIBITS[tag]
                    record = archive.records[rid]
                    raw_text = record["text"]
                    holding = re.search(r"(?i)\bHOLDING\s*:", raw_text)
                    end = (
                        raw_text[holding.start() :] if holding else raw_text[-2800:]
                    ).split()
                    facts_passage = raw_text.split()[:120]
                    d = replace(
                        d,
                        body=d.body
                        + f"\n\nIncorporation exhibit {tag} | {title}. Sales riders referring to this exhibit incorporate the factual disposition in the attached CROSS file, {rid}. The rates themselves are not incorporated.\n\n"
                        + " ".join(facts_passage)
                        + "\n[...]\n"
                        + " ".join(end[:200]),
                    )
            base = len(narrative(d, [""]).split())
            target = targets[d.code]
            exhibits = archive.take(d, max(48, target - base + 16))
            text = narrative(d, exhibits)
            # Shorten only an attributed comparative excerpt, never a domestic holding or
            # an incorporated fact. Mark the end of any abridged excerpt on the record.
            excess = len(text.split()) - target
            if excess > 0:
                idx = max(range(len(exhibits)), key=lambda i: len(exhibits[i].split()))
                label, sep, passage = exhibits[idx].partition("\n\n")
                words = passage.split()
                if len(words) > excess + 8:
                    exhibits[idx] = (
                        label
                        + sep
                        + " ".join(words[: len(words) - excess - 1])
                        + " […]"
                    )
                    text = narrative(d, exhibits)
            low, _, high, _ = SIZES[d.kind]
            if len(text.split()) < low:
                source = next(iter(exhibits)).split(" | ", 1)[0].split()[-1]
                title = archive.titles[source]
                text += f"\nRecord of service. The filed comparative instrument is {source}, {title}. Its signed source is the public CROSS docket of the United States Customs and Border Protection. The receiving file is {d.code}.\n"
            if len(text.split()) > high:
                blocks = text.split("\n\n")
                excess = len(text.split()) - high
                choices = [
                    i
                    for i, b in enumerate(blocks)
                    if b
                    and b not in d.body
                    and len(b.split()) > excess + 10
                    and not b.startswith(("From:", "#"))
                ]
                if choices:
                    i = max(choices, key=lambda j: len(blocks[j].split()))
                    blocks[i] = " ".join(blocks[i].split()[: -excess - 1]) + " […]"
                    text = "\n\n".join(blocks)
            raw = text.encode()
        (destination / path).write_bytes(raw)
        manifest.append(
            dict(
                path=str(path),
                kind=d.kind,
                code=d.code,
                shift=d.shift,
                sha256=sha256(raw).hexdigest(),
                words=None if d.kind in ("csv", "book") else len(raw.decode().split()),
            )
        )
    (destination / "streams").mkdir()
    for i, (shift, channel, title, opening) in enumerate(STREAMS, 1):
        d = Doc("brief", f"HM-{100 + i * 13}", title, shift, opening)
        target = 3500 if shift == 5 else 1200 + (i * 23) % 210
        notes = archive.take(d, target - len(opening.split()) - 60)
        content = narrative(d, notes)
        (destination / "streams" / f"{i:02}.txt").write_text(content)
    (destination / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest
