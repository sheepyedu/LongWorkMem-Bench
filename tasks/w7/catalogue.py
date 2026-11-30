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
    return {
        "files": dict(families),
        "expected_counts_match": dict(families) == TOTAL,
        "releases": per_day,
        "withdrawn": sum(p.is_file() for p in (run / "custody").rglob("*")),
        "sizes": {
            k: {"median": median(v), "max": max(v), "total": sum(v)}
            for k, v in lengths.items()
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
