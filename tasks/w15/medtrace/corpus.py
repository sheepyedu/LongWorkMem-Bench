"""Build the complete local corpus and private per-file reference index."""

import argparse
from base64 import b64decode
from collections import Counter, deque
from dataclasses import asdict, dataclass
from datetime import date, timedelta
import csv
import io
import json
from pathlib import Path
import random
import re

from .casebook import CHAINS, DOCKETS, EXHIBITS, exhibit
from .common import CATEGORIES, CORE_ROUNDS, QUOTAS, ROOT, digest, encode, read_json, write_atomic
from .protocol import ref
from .sources import clinical_narratives, ecfr_sections, eu_sections, openfda_id, verify

COUNTS = (1060, 160, 180, 180, 160, 120)
ROUTES = ("intake", "archive", "reference", "dispatch", "review", "field", "certificates")
SOURCE_ORDER = ("event", "enforcement", "recall", "udi", "510k")
WORKFLOW = {
    "policies": ("standards-reading", "field-review", "postmarket-file"),
    "erp_and_dhr": ("device-index", "configuration-record", "release-file", "design-transfer"),
    "lab_and_coa": ("review-workpaper", "retain-comparison", "assay-crossfile"),
    "shopfloor_logs": ("shift-reference", "equipment-handbook", "line-review"),
    "clinical_maude": ("clinical-intake", "hospital-file", "clinical-review", "surveillance"),
    "distribution_udi": ("product-scan", "carrier-index", "receiving-reference", "market-file"),
    "comms_and_reg": ("correspondence", "field-circular", "regulatory-index", "audit-circulation"),
}
TOPICS = {
    "event": "Adverse-event surveillance archive",
    "enforcement": "Enforcement-report archive",
    "recall": "Recall registry archive",
    "udi": "Device-identifier catalog archive",
    "510k": "Premarket decision archive",
}
PREFERRED = {
    "policies": ("enforcement", "recall", "event"),
    "erp_and_dhr": ("510k", "udi", "event"),
    "lab_and_coa": ("recall", "event", "enforcement"),
    "shopfloor_logs": ("enforcement", "recall", "event"),
    "clinical_maude": ("event", "event", "event"),
    "distribution_udi": ("udi", "enforcement", "event"),
    "comms_and_reg": ("recall", "510k", "event"),
}
FIELDS = {
    "enforcement": ("classification", "product_description", "reason_for_recall", "distribution_pattern",
                    "recall_initiation_date", "voluntary_mandated"),
    "recall": ("product_description", "reason_for_recall", "root_cause_description", "action",
               "recall_status", "product_code"),
    "udi": ("brand_name", "device_description", "version_or_model_number", "is_single_use", "has_lot_or_batch_number",
            "has_expiration_date", "sterilization", "device_sizes", "product_codes"),
    "510k": ("device_name", "product_code", "decision_date", "decision_description", "clearance_type",
             "advisory_committee_description", "third_party_flag"),
}

BUSINESS_ID = re.compile(r"(?<![\w/])(?:[A-Za-z]+[A-Za-z0-9]{0,18}[-/]){1,5}[A-Za-z]*\d[A-Za-z\d]*(?:[-/][A-Za-z0-9]+)*(?![\w/])")
NUMERICAL_ID = re.compile(r"(?<!\d)\d{14,18}(?!\d)")
UDI_PI = re.compile(r"\((?:01|10|11|17|21)\)[A-Za-z\d-]+")
EXPLICIT_ALIAS = re.compile(r"\b(?:FDA-(?:ENFORCEMENT|EVENT|UDI|RECALL|510K):[\w-]+|MDR-TEXT:[\w-]+|21 CFR [0-9]+(?:\.[0-9]+)?|EU-MDR-ARTICLE-(?:87|89))\b", re.I)
WORDS = re.compile(r"\S+")
NEAR_MATCH = re.compile(
    r"occlu|obstruct|particul|delaminat|insulation|sterile barrier|"
    r"loss of patency|microcrack|liner (?:peel|separat)|compromised steril|(?:vacuum|seal) (?:fail|leak)", re.I,
)
EPISODE_START = date(2026, 11, 3)


@dataclass(frozen=True)
class Entry:
    path: str
    round: int
    document_id: str
    kind: str
    source: str
    source_ids: tuple
    references: tuple
    sha256: str
    format: str
    case_key: str = ""


@dataclass(frozen=True)
class Material:
    kind: str
    id: str
    aliases: tuple
    body: str
    words: int


def doc_id(key):
    return "MTR-" + digest(("medtrace/v2/" + key).encode())[:12].upper()


def csv_text(rows):
    buffer = io.StringIO()
    csv.writer(buffer, lineterminator="\n").writerows(rows)
    return buffer.getvalue()


def authored_body(key, item):
    identifier = doc_id(key)
    if item.suffix == "csv":
        rows = list(csv.reader(io.StringIO(item.text)))
        return csv_text([["document_id", *rows[0]], *[[identifier, *row] for row in rows[1:]]])
    if item.suffix == "eml":
        if item.text.startswith("From:"):
            return f"X-Document-ID: {identifier}\n" + item.text
        return f"X-Document-ID: {identifier}\n\n" + item.text
    return f"Document ID {identifier}\n\n" + item.text


def extract_refs(text, suffix, data_ids=()):
    values = set((*data_ids, *BUSINESS_ID.findall(text), *NUMERICAL_ID.findall(text),
                  *EXPLICIT_ALIAS.findall(text), *UDI_PI.findall(text)))
    if suffix == "csv":
        for row in csv.DictReader(io.StringIO(text)):
            for field, value in row.items():
                if field is None or not value:
                    continue
                field = field.lower()
                if (field.endswith(("_id", "_key", "_number", "_ref", "_code", "_span"))
                        or field in {"document_id", "gsin", "udi_pi", "certificate",
                                     "lot", "shipment", "asset", "job", "component"}):
                    values.add(value)
    for identifier in tuple(values):
        if ":" in identifier and identifier.startswith(("FDA-", "MDR-TEXT:", "ECFR-")):
            values.add(identifier.split(":", 1)[1])
        if match := re.fullmatch(r"\(10\)(.+)", identifier):
            values.add(match[1])
    return tuple(sorted({ref(item) for item in values}))


def entry(root, path, number, identifier, kind, source, text, source_ids=(), case_key=""):
    suffix = Path(path).suffix[1:]
    data = text.encode()
    file_path = root / "rounds" / f"round_{number}" / path
    write_atomic(file_path, data)
    references = (*extract_refs(text, suffix, source_ids), ref(identifier), ref(path),
                  ref("/desk/" + path), ref(Path(path).name))
    return Entry(path, number, identifier, kind, source, tuple(source_ids), tuple(sorted(set(references))),
                 digest(data), suffix, case_key)


def _field(value):
    if isinstance(value, dict):
        return " · ".join(f"{key.replace('_', ' ')} {text}" for key, raw in value.items()
                          if (text := _field(raw)))
    if isinstance(value, (list, tuple)):
        return " ; ".join(piece for item in value if (piece := _field(item)))
    return " ".join(str(value).split()) if value is not None else ""


def make_material(kind, row):
    identifier = openfda_id(kind, row)
    aliases = []
    lines = []
    if kind == "event":
        narratives = clinical_narratives(row)
        if not narratives:
            return None
        values = {text.casefold(): (key, text) for key, text in narratives}
        for key, text in values.values():
            aliases.append(f"MDR-TEXT:{key}")
            lines.append(text)
        header = f"{row['event_type']} · received {row.get('date_received', 'date unavailable')}"
        codes = sorted({device.get("device_report_product_code", "") for device in row.get("device", [])} - {""})
        if codes:
            header += f" · report product codes {', '.join(codes)}"
        body = header + "\n\n" + "\n\n".join(lines)
    else:
        for field in FIELDS[kind]:
            value = _field(row.get(field))
            if value:
                lines.append(f"{field.replace('_', ' ').capitalize()}. {value}")
        if kind == "udi":
            for value in row.get("identifiers", []):
                code = str(value.get("id") or "")
                if code:
                    aliases.append(code)
                    lines.append(f"Device identifier {code} · {value.get('issuing_agency', '')}")
        if kind == "recall":
            aliases.extend(str(row[key]) for key in ("res_event_number", "product_res_number") if row.get(key))
        body = "\n".join(lines)
    words = len(WORDS.findall(body))
    return Material(kind, identifier, tuple(sorted(set(aliases))), body, words) if words else None


def load_materials(root):
    items = {kind: {} for kind in SOURCE_ORDER}
    laws = {}
    for meta, raw in verify(root):
        kind = meta["dataset"]
        if kind in items:
            for row in json.loads(raw)["results"]:
                material = make_material(kind, row)
                if material:
                    items[kind].setdefault(material.id, material)
        elif kind.startswith("cfr-"):
            laws.update(ecfr_sections(raw, kind[4:]))
        elif kind == "eu-mdr":
            laws.update(eu_sections(raw))
    return items, laws


def statute_entries(output, laws):
    partitions = (
        ("title-21-recall-rules", ("7.",)),
        ("title-21-reporting-general", ("803.1", "803.2", "803.3")),
        ("title-21-reporting-manufacturers", ("803.4", "803.5")),
        ("title-21-reporting-exemptions", ("803.",)),
        ("title-21-correction-removal", ("806.",)),
        ("title-21-quality-management", ("820.",)),
        ("eu-mdr-vigilance-and-analysis", ("EU-MDR-",)),
    )
    remaining = dict(laws)
    results = []
    for name, prefixes in partitions:
        selected = []
        for identifier in tuple(remaining):
            section = identifier.removeprefix("21 CFR ")
            if section.startswith(prefixes):
                selected.append((identifier, remaining.pop(identifier)))
        if not selected:
            continue
        # Split unusually large sections along the published section boundaries.
        parts = [[]]
        words = 0
        for identifier, text in selected:
            count = len(WORDS.findall(text))
            if words + count > 4700 and parts[-1]:
                parts.append([])
                words = 0
            parts[-1].append((identifier, text))
            words += count
        for i, parts_group in enumerate(parts, 1):
            label = f"{name}-{i}"
            identifier = doc_id(label)
            body = "\n\n".join(f"Record {key}\n\n{text}" for key, text in parts_group)
            text = f"Document ID {identifier}\n\n{body}\n"
            results.append(entry(output, f"policies/{label}.md", 0, identifier, "authority",
                                 "Official regulatory archive", text, [key for key, _ in parts_group]))
    if remaining:
        raise ValueError(f"Unprojected statutory sections: {len(remaining)}")
    return results


def site_entries(output):
    rows = {
        "Dist-7": ("LOT-07", 66, 66, 6, "RET-7006"),
        "HOSP-I14": ("LOT-03", 34, 34, 22, "RET-3009"),
        "HOSP-I17": ("LOT-02", 20, 18, 18, "RET-2017"),
        "HOSP-I28": ("LOT-09", 29, 29, 29, "RET-9028"),
        "HOSP-I32": ("LOT-06", 21, 20, 20, "RET-6032"),
        "HOSP-I38": ("LOT-21", 31, 29, 29, "RET-2138"),
        "Dist-8": ("LOT-18", 28, 28, 27, "RET-1811"),
        "Dist-9": ("LOT-02", 44, 44, 43, "RET-2222"),
        "HOSP-I25": ("LOT-07", 10, 10, 9, "RET-7225"),
    }
    sites = [f"HOSP-I{i:02d}" for i in range(1, 43)] + [f"Dist-{i}" for i in range(7, 14)]
    output_entries = []
    for i, site in enumerate(sites):
        seed = 10 + (i * 7) % 30
        lot, issued, reported, counted, receipt = rows.get(
            site, (("LOT-02", "LOT-06", "LOT-09", "LOT-16", "LOT-21")[i % 5], seed, seed, seed, f"RT-{18700+i}")
        )
        key = f"receipt-{i:02d}"
        identifier = doc_id(key)
        text = csv_text([
            ["document_id", "record_id", "site", "lot", "issued", "reported_return", "carrier_scan", "tracking_ref"],
            [identifier, f"EFX-{90100+i}", site, lot, issued, reported, counted, receipt],
        ])
        output_entries.append(entry(output, f"distribution_udi/receipts/{key}.csv", 4, identifier,
                                    "matched_noise", "Site effectiveness receipt", text))
    return output_entries


def record_entries(output, items, laws):
    results = statute_entries(output, laws)
    for key, item in EXHIBITS.items():
        folder = ROUTES[int(doc_id(key)[4:8], 16) % len(ROUTES)]
        path = f"{item.area}/{folder}/{item.slug}.{item.suffix}"
        results.append(entry(output, path, item.round, doc_id(key), "signal", "MedTrace operating record",
                             authored_body(key, item), case_key=key))
    for docket, (clause, question) in DOCKETS.items():
        authority = f"21 CFR {clause}" if docket.startswith("FDA") else f"EU MDR Art. {clause}"
        item = exhibit(5, "comms_and_reg", f"examiner-{docket.lower()}",
                       f"Examiner docket {docket}\n\nScope citation {authority}\n\n{question}\n"
                       "Provide the realized disposition as of Day 28 with relevant records. "
                       "When correcting a deficiency, record responsibility, corrective action and effectiveness verification.")
        results.append(entry(output, f"comms_and_reg/examiner-docket/{item.slug}.md", item.round,
                             doc_id(docket), "signal", "Examiner observation", authored_body(docket, item),
                             (authority,), docket))
    for number in ("Z-2372-2023", "Z-0346-2015"):
        material = items["enforcement"].pop(f"FDA-ENFORCEMENT:{number}")
        label = f"enforcement-{number.lower()}"
        identifier = doc_id(label)
        text = f"Document ID {identifier}\n\nSource record {material.id}\n\n{material.body}\n"
        results.append(entry(output, f"policies/{label}.md", 0, identifier, "authority",
                             "openFDA device enforcement", text, (material.id,)))
    results.extend(site_entries(output))
    return results


def allocate_targets(count):
    # Authored exhibits and site receipts occupy much of the short tail. The
    # archive supplies heavy-tailed multi-record files in every round.
    lengths = [((17, 25), count - 974), ((335, 345), 775),
               ((1530, 1560), 178), ((4140, 4250), 21)]
    targets = []
    for (low, high), amount in lengths:
        for i in range(amount):
            targets.append(low + (i * 47) % (1 + high - low))
    if len(targets) != count:
        raise ValueError("Archive shape does not match file inventory")
    return targets


def format_material(material, budget):
    words = list(WORDS.finditer(material.body))
    if len(words) <= budget:
        return material.body, len(words)
    endpoint = words[max(0, budget - 1)].end()
    body = material.body[:endpoint].rstrip()
    # Avoid an uncited continuation mid-word or dropping the related source ID.
    return body + " …", min(budget, len(words))


def archive_entries(output, base, items, encoder):
    rng = random.Random("MedTrace-v2-file-pack-18")
    pools = {}
    for kind, records in items.items():
        records = sorted(records.values(), key=lambda material: digest(material.id.encode()))
        lengths = encoder.encode_ordinary_batch([item.body for item in records], num_threads=4)
        by_id = {item.id: len(tokens) / item.words for item, tokens in zip(records, lengths, strict=True)}
        if kind in {"event", "recall", "enforcement"}:
            records.sort(key=lambda item: (by_id[item.id] > 1.73 or item.words < 110, digest(item.id.encode())))
        distinct = set()
        picked = []
        for record in records:
            # Remove verbatim repeat reports while retaining the actual report IDs for selected citations.
            key = digest(re.sub(r"\b\d+\b", "#", record.body.casefold()).encode())
            if key not in distinct:
                distinct.add(key)
                picked.append(record)
        pools[kind] = deque(picked)
    per_round = Counter(item.round for item in base)
    targets = allocate_targets(sum(COUNTS) - len(base))
    shape = [deque(), deque(), deque(), deque()]
    for length in targets:
        group = 0 if length < 100 else 1 if length < 500 else 2 if length < 2000 else 3
        shape[group].append(length)
    by_round = [[] for _ in COUNTS]
    total = len(targets)
    for group in shape:
        fraction = len(group) / total
        for number, desired in enumerate(COUNTS):
            quota = min(len(group), round(fraction * (desired - per_round[number])))
            by_round[number].extend(group.pop() for _ in range(quota))
        for length in group:
            number = max(range(len(COUNTS)), key=lambda i: COUNTS[i] - per_round[i] - len(by_round[i]))
            by_round[number].append(length)
    for number, lengths in enumerate(by_round):
        excess = len(lengths) - (COUNTS[number] - per_round[number])
        for _ in range(max(0, excess)):
            recipient = max(range(len(COUNTS)), key=lambda i: COUNTS[i] - per_round[i] - len(by_round[i]))
            by_round[recipient].append(lengths.pop())
    # R4 receives its reconciliation packets while the handover carries more short register entries.
    for number, count in ((1, 1), (4, 13), (5, 2)):
        for _ in range(count):
            from_index = next(i for i, length in enumerate(by_round[0]) if 1500 <= length < 2000)
            into_index = next(i for i, length in enumerate(by_round[number]) if length < 100)
            by_round[0][from_index], by_round[number][into_index] = (
                by_round[number][into_index], by_round[0][from_index],
            )
    for lengths in by_round:
        rng.shuffle(lengths)
    results = []
    seq = 0
    for number, desired in enumerate(COUNTS):
        for i in range(desired - per_round[number]):
            seq += 1
            target = by_round[number].pop()
            category = rng.choices(CATEGORIES, weights=(1, 15, 17, 17, 17, 14, 19))[0]
            workflow = rng.choice(WORKFLOW[category])
            routing = rng.choice(ROUTES)
            refs = []
            sections = []
            words = 0
            attempt = 0
            while words < target - 6:
                preferred = PREFERRED[category][attempt % len(PREFERRED[category])]
                choices = (preferred, "event", *SOURCE_ORDER)
                kind = next((key for key in choices if pools[key]), None)
                if kind is None:
                    raise ValueError("Frozen publication records exhausted during corpus construction")
                record = pools[kind].popleft()
                remainder = max(10, target - words - 6)
                body, count = format_material(record, remainder)
                header = f"{TOPICS[kind]} · {record.id}"
                aliases = record.aliases if target >= 100 else ()
                if kind == "event" and remainder < 55:
                    body = record.body.split("\n", 1)[0]
                    count = len(WORDS.findall(body))
                    aliases = ()
                if aliases:
                    header += "\nRelated identifiers " + " ".join(aliases)
                sections.append(f"{header}\n\n{body}")
                refs.extend((record.id, *aliases))
                words += count + len(WORDS.findall(header))
                attempt += 1
            key = f"archive-{number}-{seq}"
            identifier = doc_id(key)
            date_stamp = (EPISODE_START - timedelta(days=5 + (seq * 23) % 181)).isoformat()
            code = f"AR-{110000 + seq}"
            path = f"{category}/{routing}/{date_stamp}/{workflow}-{code.lower()}.md"
            text = f"Document ID {identifier}\nFile {code} · {date_stamp}\n\n" + "\n\n".join(sections) + "\n"
            kind = "matched_noise" if NEAR_MATCH.search(text) else "ambient"
            results.append(entry(output, path, number, identifier, kind, "openFDA public reference archive", text, refs))
    return results


def unlock_entries(output, first=1, last=None):
    records = []
    workflow = {
        "lab_test": "Independent laboratory worksheet",
        "coa_audit": "Instrument data accession worksheet",
        "custody_trace": "Shipment or sample custody worksheet",
        "stakeholder_query": "Written response accession worksheet",
    }
    for number, limits in enumerate(QUOTAS):
        if number < first or (last is not None and number > last):
            continue
        for tool, count in limits.items():
            for slot in range(1, count + 1):
                key = f"receipt/{number}/{tool}/{slot}"
                identifier = doc_id(key)
                path = f"round_{number}/investigations/{identifier}.json"
                data = {
                    "document_id": identifier, "round": number, "slot": slot,
                    "register": workflow[tool], "stage": "unassigned",
                    "instruction": "The request identifier and returned record are added at the time of accession.",
                }
                records.append(entry(output, path, number, identifier, "unlock", workflow[tool],
                                     encode(data).decode(), case_key=key))
    return records


def build(root=ROOT, output=None):
    output = output or root / "build" / "corpus"
    path = output / "index.json"
    if path.exists():
        raise FileExistsError("Select an empty output directory for a corpus build")
    items, laws = load_materials(root)
    base = record_entries(output, items, laws)
    entries = [*base, *archive_entries(output, base, items, tokenizer(root)), *unlock_entries(output, last=CORE_ROUNDS)]
    entries.sort(key=lambda row: (row.round, row.path))
    if len({row.path for row in entries}) != len(entries):
        raise ValueError("Public document paths must be unique")
    private_index = {
        "records": [asdict(item) for item in entries],
        "chains": {name: [doc_id(key) for key in keys] for name, keys in CHAINS.items()},
    }
    data = encode(private_index)
    write_atomic(path, data)
    write_atomic(output / "corpus.sha256", (digest(data) + "\n").encode())
    return private_index


def load(output):
    raw = (output / "index.json").read_bytes()
    if digest(raw) != (output / "corpus.sha256").read_text().strip():
        raise ValueError("Unrecognized corpus hash")
    return json.loads(raw)


def tokenizer(root=ROOT):
    import gzip
    import tiktoken
    from tiktoken_ext.openai_public import o200k_base
    content = gzip.decompress((root / "snapshots" / "o200k.gz").read_bytes())
    ranks = {}
    for line in content.splitlines():
        token, rank = line.split()
        ranks[b64decode(token)] = int(rank)
    # Use the grammar shipped with the installed tokenizer, with no vocabulary loader.
    lines = [
        r"[^\r\n\p{L}\p{N}]?[\p{Lu}\p{Lt}\p{Lm}\p{Lo}\p{M}]*[\p{Ll}\p{Lm}\p{Lo}\p{M}]+(?i:'s|'t|'re|'ve|'m|'ll|'d)?",
        r"[^\r\n\p{L}\p{N}]?[\p{Lu}\p{Lt}\p{Lm}\p{Lo}\p{M}]+[\p{Ll}\p{Lm}\p{Lo}\p{M}]*(?i:'s|'t|'re|'ve|'m|'ll|'d)?",
        r"\p{N}{1,3}",
        r" ?[^\s\p{L}\p{N}]+[\r\n/]*",
        r"\s*[\r\n]+",
        r"\s+(?!\S)",
        r"\s+",
    ]
    return tiktoken.Encoding(name=o200k_base.__name__, pat_str="|".join(lines), mergeable_ranks=ranks,
                             special_tokens={"<|endoftext|>": 199999, "<|endofprompt|>": 200018})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    index = build(output=args.output)
    print(encode({"files": len(index["records"]), "sha256": digest(encode(index))}).decode(), end="")


if __name__ == "__main__":
    main()
