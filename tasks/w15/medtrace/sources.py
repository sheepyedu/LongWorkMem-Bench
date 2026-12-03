"""Capture public sources once, then validate and load solely from the lock."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from html import unescape
from html.parser import HTMLParser
import gzip
import json
import re
import subprocess
from urllib.parse import urlencode
from xml.etree import ElementTree

from .common import ROOT, digest, encode, read_json, utc, write_atomic

OPENFDA = "https://api.fda.gov/device/"
ECFR = "https://www.ecfr.gov/api/versioner/v1/"
EU = "https://eur-lex.europa.eu/eli/reg/2017/745"
PRODUCTS = "(DQY OR FOZ OR DTB OR NVY OR DQO OR KRA OR DQX OR LJS)"
REDACTION = re.compile(r"\(\s*b\s*\)\s*\(\s*\d+\s*\)", re.I)
PARTS = ("7", "803", "806", "820")
EU_IDS = ("EU-MDR-ARTICLE-87", "EU-MDR-ARTICLE-89")


@dataclass(frozen=True)
class Request:
    name: str
    kind: str
    urls: tuple


def query(kind, name, expression, limit=100, skip=0, sort=None):
    params = {"search": expression, "limit": limit}
    if skip:
        params["skip"] = skip
    if sort:
        params["sort"] = sort
    return Request(name, kind, (OPENFDA + kind + ".json?" + urlencode(params),))


def fda_requests():
    requests = []
    # Separate product cohorts rather than drawing a single manufacturer's repeated reports.
    for code in ("DQY", "FOZ", "DTB", "NVY", "DQO", "KRA", "DQX", "LJS"):
        for skip in (0, 500):
            expression = (
                f"device.device_report_product_code:{code} AND "
                "event_type:(Malfunction OR Injury) AND date_received:[20220101 TO 20251231]"
            )
            requests.append(query("event", f"event-{code.lower()}-{skip}", expression, 500, skip))
    product_fields = (
        ("recall", "product_code"),
        ("udi", "product_codes.code"),
        ("510k", "product_code"),
    )
    for kind, field in product_fields:
        for skip in (0, 400, 800):
            requests.append(query(kind, f"{kind}-{skip}", f"{field}:{PRODUCTS}", 400, skip))
    for skip in (0, 400, 800):
        requests.append(query(
            "enforcement", f"enforcement-{skip}",
            "reason_for_recall:(catheter OR sterility OR delamination OR particulate OR lead)", 400, skip,
        ))
    for number in ("Z-2372-2023", "Z-0346-2015"):
        requests.append(query("enforcement", "case-" + number.lower(), f'recall_number:"{number}"', 5))
    return requests


def legal_requests(date):
    result = [Request("ecfr-titles", "ecfr-titles", (ECFR + "titles.json",))]
    for part in PARTS:
        version = f"/api/versioner/v1/full/{date}/title-21.xml?part={part}"
        volume = 1 if part == "7" else 8
        result.append(Request(f"ecfr-part-{part}", f"cfr-{part}", (
            f"https://www.ecfr.gov/api/renderer/v1/content/enhanced/{date}/title-21?part={part}",
            "https://www.ecfr.gov" + version,
            "https://ecfr.gov" + version,
            "https://www.govinfo.gov/content/pkg/CFR-2026-title21-vol"
            f"{volume}/xml/CFR-2026-title21-vol{volume}-part{part}.xml",
        )))
    result.append(Request("eu-mdr", "eu-mdr", (
        "https://publications.europa.eu/resource/celex/02017R0745-20260101.ENG.xhtml",
        "https://publications.europa.eu/resource/celex/32017R0745.ENG.xhtml",
        EU + "/oj/eng",
        "https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX%3A32017R0745",
    )))
    result.append(Request("o200k", "tokenizer", (
        "https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken",
    )))
    return result


def clinical_narratives(row):
    narratives = []
    if row.get("event_type", "").casefold() not in {"injury", "malfunction"}:
        return narratives
    for item in row.get("mdr_text", ()):
        source = item.get("text", "")
        clean = " ".join(REDACTION.sub(" ", source).split())
        if len(clean) >= 300 and len(re.findall(r"[A-Za-z]{3,}", clean)) >= 35:
            narratives.append((str(item["mdr_text_key"]), clean))
    return narratives


def openfda_id(kind, row):
    fields = {
        "event": "mdr_report_key", "recall": "cfres_id", "enforcement": "recall_number",
        "udi": "public_device_record_key", "510k": "k_number",
    }
    return f"FDA-{kind.upper()}:{row[fields[kind]]}"


class EUArticles(HTMLParser):
    def __init__(self):
        super().__init__()
        self.output = {f"art_{number}": [] for number in (87, 89)}
        self.active = None
        self.depth = 0

    def handle_starttag(self, tag, attrs):
        if tag != "div":
            return
        if self.active is not None:
            self.depth += 1
        elif (identifier := dict(attrs).get("id")) in self.output:
            self.active = identifier
            self.depth = 1

    def handle_endtag(self, tag):
        if self.active is None:
            return
        if tag == "div":
            self.depth -= 1
            if not self.depth:
                self.active = None
        elif tag in {"p", "li", "td"}:
            self.output[self.active].append("\n")

    def handle_data(self, data):
        if self.active is not None:
            self.output[self.active].append(data)


def eu_sections(data):
    parser = EUArticles()
    parser.feed(data.decode("utf-8", errors="replace"))
    sections = {}
    for number in (87, 89):
        pieces = "".join(parser.output[f"art_{number}"]).splitlines()
        body = "\n".join(clean for line in pieces if (clean := " ".join(line.split())))
        if len(body.split()) < 260:
            raise ValueError("Unexpected EUR-Lex article content")
        sections[f"EU-MDR-ARTICLE-{number}"] = body
    return sections


def ecfr_sections(data, part):
    if data.lstrip().startswith(b"<div"):
        source = data.decode("utf-8")
        pattern = r'<div class="section" id="([^"]+)">'
        pieces = re.split(pattern, source)
        sections = {}
        for number, html in zip(pieces[1::2], pieces[2::2], strict=True):
            if not number.startswith(part + "."):
                continue
            body = re.sub(r"</(?:p|h[1-6]|li)>", "\n", html, flags=re.I)
            lines = unescape(re.sub(r"<[^>]+>", "", body)).splitlines()
            sections[f"21 CFR {number}"] = "\n".join(
                clean for line in lines if (clean := " ".join(line.split()))
            )
        if not sections:
            raise ValueError(f"No Title 21 Part {part} renderer sections")
        return sections
    tree = ElementTree.fromstring(data)
    sections = {}
    for element in tree.iter():
        if element.tag == "DIV8" and element.get("TYPE") == "SECTION":
            number = element.get("N")
        elif element.tag == "SECTION" and element.find("SECTNO") is not None:
            number = (element.findtext("SECTNO") or "").replace("§", "").strip().rstrip(".")
        else:
            continue
        if not number or not number.startswith(part + "."):
            continue
        lines = [" ".join("".join(child.itertext()).split()) for child in element]
        sections[f"21 CFR {number}"] = "\n".join(line for line in lines if line)
    if not sections:
        raise ValueError(f"No Title 21 Part {part} sections")
    return sections


def identify(kind, data):
    if kind == "tokenizer":
        if digest(data) != "446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d":
            raise ValueError("Unexpected o200k_base vocabulary")
        return ["O200K_BASE"], []
    if kind == "eu-mdr":
        return list(eu_sections(data)), []
    if kind.startswith("cfr-"):
        return list(ecfr_sections(data, kind[4:])), []
    payload = json.loads(data)
    if kind == "ecfr-titles":
        row = next(row for row in payload["titles"] if row["number"] == 21)
        return [f"ECFR-TITLE-21:{row['up_to_date_as_of']}"], []
    records = payload["results"]
    if not records:
        raise ValueError("Source returned zero records")
    ids = sorted({openfda_id(kind, row) for row in records})
    clinical = sorted({
        f"MDR-TEXT:{key}" for row in records for key, _ in clinical_narratives(row)
    }) if kind == "event" else []
    return ids, clinical


def fetch(request):
    errors = []
    for url in request.urls:
        for direct in (True, False):
            command = ["curl", "-4", "-fLsS", "--globoff", "--max-time", "32",
                       "-H", "Accept: application/xml, application/xhtml+xml, text/html, */*",
                       "-A", "LongWorkMem-MedTrace-Research/2"]
            if direct:
                command.extend(("--noproxy", "*"))
            result = subprocess.run([*command, url], capture_output=True)
            if not result.returncode:
                try:
                    ids, clinical = identify(request.kind, result.stdout)
                except (ValueError, KeyError, StopIteration, ElementTree.ParseError) as error:
                    errors.append(type(error).__name__)
                else:
                    return request, url, result.stdout, ids, clinical
            else:
                errors.append(str(result.returncode))
    raise ValueError(f"{request.name} capture unavailable ({', '.join(errors)})")


def existing_or_fetch(root, request, resume):
    path = root / "snapshots" / (request.name + ".gz")
    if resume and len(request.urls) == 1 and path.is_file():
        data = gzip.decompress(path.read_bytes())
        ids, clinical = identify(request.kind, data)
        return request, request.urls[0], data, ids, clinical
    return fetch(request)


def capture(root, resume=False):
    lock_path = root / "provenance_manifest.json"
    if lock_path.exists():
        raise FileExistsError("A frozen provenance manifest already exists")
    metadata = existing_or_fetch(root, legal_requests("")[0], resume)
    date = metadata[3][0].rsplit(":", 1)[1]
    requests = [*fda_requests(), *legal_requests(date)[1:]]
    lock = {"version": 2, "captured_utc": utc(), "sources": [], "ecfr_as_of": date}
    with ThreadPoolExecutor(max_workers=5) as workers:
        tasks = [(request, workers.submit(existing_or_fetch, root, request, resume)) for request in requests]
        for future in [None, *(item for _, item in tasks)]:
            request, url, data, ids, clinical = metadata if future is None else future.result()
            path = f"snapshots/{request.name}.gz"
            packed = gzip.compress(data, compresslevel=9, mtime=0)
            write_atomic(root / path, packed)
            lock["sources"].append({
                "path": path, "dataset": request.kind, "request_uri": url,
                "bytes": len(data), "sha256": digest(data), "gzip_sha256": digest(packed),
                "record_ids": ids, "accepted_mdr_text_ids": clinical,
            })
            print(f"{request.name} records={len(ids)} narratives={len(clinical)}", flush=True)
    write_atomic(lock_path, encode(lock))


def verify(root=ROOT):
    lock = read_json(root / "provenance_manifest.json")
    counts = {}
    for entry in lock["sources"]:
        path = root / entry["path"]
        packed = path.read_bytes()
        data = gzip.decompress(packed)
        ids, clinical = identify(entry["dataset"], data)
        if (
            digest(packed) != entry["gzip_sha256"] or digest(data) != entry["sha256"]
            or len(data) != entry["bytes"] or ids != entry["record_ids"]
            or clinical != entry["accepted_mdr_text_ids"]
        ):
            raise ValueError(f"Invalid snapshot lock for {entry['path']}")
        seen = counts.setdefault(entry["dataset"], {"records": set(), "narratives": set(), "pages": 0})
        seen["records"].update(ids)
        seen["narratives"].update(clinical)
        seen["pages"] += 1
        yield entry, data
    kinds = {"event", "recall", "enforcement", "udi", "510k", "ecfr-titles", "eu-mdr", "tokenizer"}
    kinds.update(f"cfr-{part}" for part in PARTS)
    if counts.keys() != kinds or len(counts["event"]["narratives"]) < 1000:
        raise ValueError("Incomplete source lock")


def summary(root=ROOT):
    result = {}
    for entry, _ in verify(root):
        stats = result.setdefault(entry["dataset"], {"pages": 0, "ids": set(), "narratives": set()})
        stats["pages"] += 1
        stats["ids"].update(entry["record_ids"])
        stats["narratives"].update(entry["accepted_mdr_text_ids"])
    return {
        kind: {key: len(value) if isinstance(value, set) else value for key, value in stats.items()}
        for kind, stats in result.items()
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("capture", "verify"))
    parser.add_argument("--root", default=ROOT, type=type(ROOT))
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if args.mode == "capture":
        capture(args.root, args.resume)
    print(encode(summary(args.root)).decode(), end="")


if __name__ == "__main__":
    main()
