"""Fetch public-origin regulatory snapshots, decisions and award observations."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import gzip
import io
import json
from pathlib import Path
import re
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener
from xml.etree import ElementTree

from .case import EDITION


GOVINFO = "https://www.govinfo.gov"
AWARD_API = "https://api.usaspending.gov/api/v2/search/spending_by_award/"
DECISIONS = {
    "B-420863": "Ace Electronics Defense Systems",
    "B-422575": "ICS Nett",
    "B-291056": "Sea Box",
    "B-420530": "VERSA Integrated Solutions",
    "B-417435": "SigNet Technologies",
    "B-423689": "Castro & Company",
    "B-421664": "MANDEX",
    "B-404033": "Serco",
    "B-417994": "Leidos",
    "B-405868": "Cognosante",
    "B-419709": "Steel Point Solutions",
    "B-412870.2": "NCI Information Systems",
    "B-298870.3": "Axiom Resource Management",
    "B-423756": "The Spectrum Group Members",
    "B-418553": "M.C. Dean",
    "B-285065": "Biospherics",
    "B-292858.2": "Hanford Environmental Health Foundation",
    "B-291793": "Gentex Corporation",
    "B-422475": "RELYANT Global",
    "B-423290": "Advanced Management Strategies Group",
    "B-423301.3": "Island Creek Associates",
}
MULTI = {
    "B-421664": "b-421664,b-421664.2,b-421664.3",
    "B-404033": "b-404033,b-404033.2,b-404033.3,b-404033.4",
    "B-419709": "b-419709,b-419709.2",
    "B-298870.3": "b-298870.3,b-298870.4",
    "B-418553": "b-418553,b-418553.2",
    "B-292858.2": "b-292858.2,b-292858.5",
    "B-291793": "b-291793,b-291793.2,b-291793.3",
    "B-423290": "b-423290,b-423290.2",
}
NAICS = ("237130", "238210", "335313", "541330", "541512", "541519", "561210")
FIELDS = ["Award ID", "Recipient Name", "Award Amount", "Awarding Agency",
          "Awarding Sub Agency", "Description", "Start Date", "End Date",
          "generated_internal_id", "Contract Award Type", "NAICS Code",
          "NAICS Description", "PSC Code", "PSC Description"]
PARTS = {48: {"3.301", "3.303", "9.104-1", "9.501", "9.502", "9.503", "9.504", "9.505",
              "9.505-1", "9.505-2", "9.505-3", "9.505-4", "15.101-1", "15.208",
              "15.304", "15.305", "15.306", "15.307", "15.308", "15.503", "15.506",
              "33.104", "52.203-2", "52.215-1"},
         4: {f"21.{n}" for n in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14)}}


def fetch(url, payload=None):
    req = Request(url, data=json.dumps(payload).encode() if payload else None,
                  headers={"User-Agent": "FedProcure-Benchmark/1 public-record research",
                           "Accept": "application/json" if payload else "*/*",
                           **({"Content-Type": "application/json"} if payload else {})})
    try:
        with build_opener(ProxyHandler({})).open(req, timeout=25) as reply:
            return reply.read()
    except (OSError, HTTPError) as exc:
        raise RuntimeError(f"Public source unavailable at {url} ({type(exc).__name__})") from exc


def digest(data):
    return sha256(data).hexdigest()


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n")


def regulatory(title, raw):
    url = f"{GOVINFO}/bulkdata/ECFR/title-{title}/ECFR-title{title}.xml"
    cache = raw / f"ecfr-{title}.xml"
    data = cache.read_bytes() if cache.is_file() else fetch(url)
    xml = ElementTree.fromstring(data)
    sections = {}
    for element in xml.iter():
        section = element.get("N", "").replace("§", "").strip()
        if element.get("TYPE") != "SECTION" or section not in PARTS[title]:
            continue
        if title == 48 and not element.get("NODE", "").startswith(("48:1", "48:2")):
            continue
        lines = [" ".join("".join(child.itertext()).split()) for child in element
                 if child.tag in {"HEAD", "P", "FP", "EXTRACT", "CITA", "EXAMPLE"}]
        sections[section] = "\n\n".join(line for line in lines if line)
    if set(sections) != PARTS[title]:
        raise RuntimeError(f"Title {title} is missing regulation sections {sorted(PARTS[title] - sections.keys())}")
    (raw / f"ecfr-{title}.xml").write_bytes(data)
    return {"url": url, "sha256": digest(data), "sections": sections}


def paylaw(raw):
    from lxml.html import fromstring

    url = "https://uscode.house.gov/us/usc/119-138/t31/s1341/"
    data = fetch(url)
    text = " ".join(fromstring(data).text_content().split())
    if "obligation" not in text or "1341" not in text:
        raise RuntimeError("The appropriations statute was unavailable")
    (raw / "usc-31-1341.html").write_bytes(data)
    return {"url": url, "sha256": digest(data), "text": text}


def decisions(record, raw):
    """Prefer the official downloadable government decision when available."""
    key, name = record
    stem = key.lower()
    asset = MULTI.get(key, stem)
    urls = (f"{GOVINFO}/content/pkg/GAOREPORTS-{key}/pdf/GAOREPORTS-{key}.pdf",
            f"https://www.gao.gov/assets/{asset}.pdf")
    for url in urls:
        try:
            cached = raw / (key + ".pdf")
            data = cached.read_bytes() if cached.exists() and url == urls[0] else fetch(url)
        except RuntimeError:
            continue
        if not data.startswith(b"%PDF-"):
            continue
        from pypdf import PdfReader

        pdf = PdfReader(io.BytesIO(data))
        text = "\n\n".join(page.extract_text() or "" for page in pdf.pages)
        text = text.replace("\x00", "").strip()
        if len(text) < 1200 or key.removesuffix(".2").removesuffix(".3") not in text:
            continue
        (raw / (key + ".pdf")).write_bytes(data)
        return key, {"title": name, "url": url, "sha256": digest(data), "text": text, "source": "official_pdf"}
    return key, None


def awards_job(spec, raw):
    industry, page = spec
    payload = {
        "filters": {"award_type_codes": ["A", "B", "C", "D"],
                    "time_period": [{"start_date": "2019-01-01", "end_date": "2026-09-01"}],
                    "award_amounts": [{"lower_bound": 20_000_000, "upper_bound": 120_000_000}],
                    "naics_codes": [industry]},
        "fields": FIELDS,
        "page": page, "limit": 100, "sort": "Award Amount",
        "order": "asc" if page <= 3 else "desc", "subawards": False,
    }
    scenario = f"{industry}-page-{page}"
    cache = raw / f"awards-{scenario}.json"
    data = cache.read_bytes() if cache.is_file() else fetch(AWARD_API, payload)
    response = json.loads(data)
    results = response["results"]
    cache.write_bytes(data)
    return {"query": payload, "sha256": digest(data), "records": results,
            "query_id": scenario, "row_count": len(results)}


def collect(target):
    target.mkdir(parents=True, exist_ok=True)
    raw = target / "raw"
    raw.mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=10) as pool:
        law_futures = {str(title): pool.submit(regulatory, title, raw) for title in PARTS}
        budget_f = pool.submit(paylaw, raw)
        oa = [pool.submit(awards_job, (industry, n), raw) for industry in NAICS for n in (1, 2, 3)]
        cases = [pool.submit(decisions, item, raw) for item in DECISIONS.items()]
        law = {k: f.result() for k, f in law_futures.items()}
        budget = budget_f.result()
        award_sources = [f.result() for f in oa]
        received = dict(f.result() for f in cases)
    award_records = {}
    for source in award_sources:
        for row in source.pop("records"):
            if isinstance(row.get("generated_internal_id"), str) and row.get("Description"):
                award_records.setdefault(row["generated_internal_id"], {**row, "source_query": source["query_id"]})
    if len(award_records) < 300:
        raise RuntimeError(f"Expected a production award sample. Found {len(award_records)} qualifying records")
    bundle = {"edition": EDITION, "regulations": law, "budget_law": budget,
              "decisions": {key: value for key, value in received.items() if value},
              "missing_decisions": [key for key, value in received.items() if value is None],
              "awards": [award_records[k] for k in sorted(award_records)],
              "award_queries": award_sources, "award_endpoint": AWARD_API}
    dump(target / "upstream.json", bundle)
    print(json.dumps({"laws": {k: len(v["sections"]) for k, v in law.items()},
                      "official_pdfs": list(bundle["decisions"]),
                      "missing_decisions": bundle["missing_decisions"],
                      "awards": len(bundle["awards"])}))
    return bundle


def pack(bundle, destination):
    """Freeze a normalized bundle, leaving raw capture digests in the source index."""
    if set(bundle["decisions"]) != DECISIONS.keys():
        raise ValueError("The source bundle must contain the complete decision set")
    data = (json.dumps(bundle, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n").encode()
    payload = gzip.compress(data, compresslevel=9, mtime=0)
    destination.mkdir(parents=True, exist_ok=True)
    packed = destination / "public-records.json.gz"
    packed.write_bytes(payload)
    index = {"edition": EDITION, "bundle": packed.name, "bundle_sha256": digest(payload),
             "uncompressed_sha256": digest(data),
             "regulations": {key: {k: row[k] for k in ("url", "sha256")}
                             for key, row in bundle["regulations"].items()},
             "budget_law": {k: bundle["budget_law"][k] for k in ("url", "sha256")},
             "decisions": {key: {k: row[k] for k in ("url", "sha256", "source")}
                           for key, row in bundle["decisions"].items()},
             "award_count": len(bundle["awards"]), "award_endpoint": bundle["award_endpoint"],
             "award_queries": bundle["award_queries"]}
    dump(destination / "source-lock.json", index)


def main():
    p = ArgumentParser()
    commands = p.add_subparsers(dest="action", required=True)
    download = commands.add_parser("fetch")
    download.add_argument("scratch", type=Path)
    archive = commands.add_parser("pack")
    archive.add_argument("bundle", type=Path)
    archive.add_argument("destination", type=Path)
    a = p.parse_args()
    if a.action == "fetch":
        collect(a.scratch)
    else:
        pack(json.loads(a.bundle.read_text()), a.destination)


if __name__ == "__main__":
    main()
