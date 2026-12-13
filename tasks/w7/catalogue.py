"""Measure released documents, counting withdrawn originals once and auditing repeated narratives."""

import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from statistics import median
from xml.etree import ElementTree
from zipfile import ZipFile

from .archive import TOTAL

SHEET = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def inspect(run):
    lengths = defaultdict(list)
    per_day = {}
    families = Counter()
    words = 0
    sheets = 0
    equal = Counter()
    phrases = Counter()
    phrases_by_kind = Counter()
    primary_lengths = defaultdict(dict)
    normalized_phrases = Counter()
    text_groups = defaultdict(list)
    paragraphs = 0
    seen_names = set()
    for record in sorted((run / "trace").glob("release-*.json")):
        d = int(record.stem.split("-")[1])
        docs = json.loads(record.read_text())
        per_day[d] = len(docs)
        for relative, digest in docs.items():
            if relative in seen_names:
                raise ValueError("A published filename was reused")
            seen_names.add(relative)
            path = run / "work" / relative
            if not path.exists() and relative.startswith("input/loan/"):
                path = run / "custody" / relative.removeprefix("input/loan/")
            if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise ValueError(f"Material fingerprint failed at {relative}")
            ext = path.suffix[1:]
            families[ext] += 1
            if ext in ("md", "txt", "eml"):
                text = path.read_text()
                n = len(text.split())
                words += n
                if not (
                    "Operating archive/" in relative
                    or "Counterpart histories/" in relative
                ):
                    primary_lengths[ext][relative] = n
                if ext in ("eml", "md"):
                    # A changed PO, date, or dollar amount must not hide identical
                    # stretches of prose. Each sampled phrase counts once per file.
                    if "Operating archive/" in relative:
                        department = relative.split("Operating archive/")[1].split("/")[
                            0
                        ]
                    elif "Counterpart histories/" in relative:
                        department = "Recalled histories"
                    else:
                        department = "Primary office records"
                    text_groups[ext, d, department].append(n)
                    # Count each contiguous phrase once per document. Normalize references
                    # and numbers before matching, including hyphenated alphanumeric IDs.
                    normalized = re.sub(
                        r"\b(?=[a-z0-9-]*\d)[a-z0-9]+(?:[-.,][a-z0-9]+)*\b",
                        " ref ",
                        text.lower(),
                    )
                    terms = re.findall(r"[a-z]+", normalized)
                    normalized_phrases.update(
                        {
                            (ext, " ".join(terms[k : k + 12]))
                            for k in range(len(terms) - 11)
                        }
                    )
                    tokens = re.findall(r"[a-z]+|[0-9]+", text.lower())
                    chunks = {
                        " ".join(tokens[k : k + 12])
                        for k in range(0, len(tokens) - 11, 12)
                    }
                    phrases_by_kind[ext] += len(chunks)
                    phrases.update((ext, chunk) for chunk in chunks)
                for p in re.split(r"\n\s*\n", text):
                    if len(p.split()) >= 24:
                        equal[
                            hashlib.blake2s(
                                p.strip().encode(), digest_size=12
                            ).hexdigest()
                        ] += 1
                        paragraphs += 1
            elif ext == "csv":
                with path.open(newline="") as f:
                    n = max(0, sum(1 for _ in csv.reader(f)) - 1)
            elif ext == "xlsx":
                with ZipFile(path) as archive:
                    n = 0
                    for name in archive.namelist():
                        if re.fullmatch(r"xl/worksheets/sheet\d+.xml", name):
                            sheets += 1
                            with archive.open(name) as src:
                                count = 0
                                for _, element in ElementTree.iterparse(src):
                                    if element.tag == f"{{{SHEET}}}row":
                                        count += 1
                                    element.clear()
                                n += max(0, count - 1)
            else:
                raise ValueError(f"Unknown published file type {ext}")
            lengths[ext].append(n)

    def document_words(suffix):
        matches = [
            v
            for items in primary_lengths.values()
            for k, v in items.items()
            if k.endswith(suffix)
        ]
        return matches[0] if len(matches) == 1 else None

    qa = [
        v
        for items in primary_lengths.values()
        for k, v in items.items()
        if k.endswith("quality disposition.md") or "/qa/proposed renewals/" in k
    ]
    withdrawn = sum(p.is_file() for p in (run / "custody").rglob("*"))
    observed = {
        "counts by type": (dict(families), TOTAL),
        "all releases": (sum(per_day.values()), 8240),
        "opening files": (per_day.get(1), 3850),
        "later releases between 320 and 480": (
            sum(320 <= v <= 480 for k, v in per_day.items() if k > 1),
            11,
        ),
        "withdrawn originals": (withdrawn, 185),
        "spreadsheet tabs": (sheets, 5800),
        "spreadsheet data rows": (sum(lengths["xlsx"]), 985000),
        "CSV data rows": (sum(lengths["csv"]), 540000),
        "Helios framework words": (document_words("loan/Helios framework.md"), 9600),
        "revolving facility words": (
            document_words("treasury/Performance and liquidity covenant.md"),
            6400,
        ),
        "QA files between 1800 and 3200 words": (
            sum(1800 <= v <= 3200 for v in qa),
            12,
        ),
        "longest email words": (max(lengths["eml"], default=0), 4200),
    }
    checks = {
        name: {"observed": v, "requested": target, "matches": v == target}
        for name, (v, target) in observed.items()
    }
    return {
        "design_checks": checks,
        "files": dict(families),
        "expected_counts_match": dict(families) == TOTAL,
        "releases": per_day,
        "withdrawn": withdrawn,
        "sizes": {
            k: {"median": median(v), "max": max(v), "total": sum(v)}
            for k, v in lengths.items()
        },
        "prose_by_kind_shift_department": [
            dict(
                kind=kind,
                shift=shift,
                department=department,
                files=len(values),
                minimum=min(values),
                median=median(values),
                maximum=max(values),
                words=sum(values),
            )
            for (kind, shift, department), values in sorted(text_groups.items())
        ],
        "normalized_12_word_phrases": {
            kind: dict(
                document_phrase_pairs=sum(
                    n for (ext, _), n in normalized_phrases.items() if ext == kind
                ),
                repeated_pairs=sum(
                    n
                    for (ext, _), n in normalized_phrases.items()
                    if ext == kind and n > 1
                ),
            )
            for kind in ("md", "eml")
        },
        "sampled_phrase_reuse": {
            kind: {
                "file_phrase_observations": total,
                "also_in_other_files": sum(
                    count
                    for (ext, _), count in phrases.items()
                    if kind == ext and count > 1
                ),
            }
            for kind, total in phrases_by_kind.items()
        },
        "primary_document_words": dict(primary_lengths),
        "sheets": sheets,
        "body_words": words,
        "long_paragraphs": paragraphs,
        "verbatim_duplicate_occurrences": paragraphs - len(equal),
    }
