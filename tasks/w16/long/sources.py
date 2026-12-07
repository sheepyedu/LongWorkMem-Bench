"""Freeze public award histories and the expanded federal law library."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import time
from xml.etree import ElementTree

from ..common import digest, encode, load, save, system_disk, write
from ..materials import source_bundle
from ..source_sync import AWARD_API, FIELDS, fetch


DATA = Path(__file__).parent / "data"
INDUSTRIES = ("236220", "237130", "237310", "238210", "334513", "335313",
              "541330", "541380", "541512", "541513", "541519", "561210")
EXTRA = {"15.206", "15.207", "15.403-1", "15.404-1", "17.207", "32.702",
         "32.703-2", "42.1204"}
AWARD_SOURCE = "https://api.usaspending.gov/docs/endpoints/api/search/spending_by_award/"


def cached_awards(identity, raw):
    industry, bracket, page = identity
    lower, upper = bracket
    label = f"{industry}-{lower}-{upper}-{page}"
    path = raw / (label + ".json")
    query = {
        "filters": {
            "award_type_codes": ["A", "B", "C", "D"],
            "time_period": [{"start_date": "2015-10-01", "end_date": "2026-09-01"}],
            "naics_codes": [industry],
            "award_amounts": [{"lower_bound": lower, "upper_bound": upper}],
        },
        "fields": FIELDS, "page": page, "limit": 100, "sort": "Award Amount",
        "order": "desc", "subawards": False,
    }
    for attempt in range(3):
        try:
            blob = path.read_bytes() if path.is_file() else fetch(AWARD_API, query)
            rows = json.loads(blob)["results"]
            if not path.is_file():
                write(path, blob)
            return {"query_id": label, "sha256": digest(blob), "query": query,
                    "row_count": len(rows)}, rows
        except (RuntimeError, ValueError, KeyError) as error:
            if attempt == 2:
                return {"query_id": label, "error": type(error).__name__, "query": query}, []
            time.sleep(1 + attempt)


def law_appendix(path, source_url):
    raw = path.read_bytes()
    sections = {}
    for node in ElementTree.fromstring(raw).iter():
        section = node.get("N", "").replace("§", "").strip()
        if (node.get("TYPE") != "SECTION" or section not in EXTRA
                or not node.get("NODE", "").startswith("48:1")):
            continue
        sections[section] = "\n\n".join(
            " ".join("".join(child.itertext()).split()) for child in node
            if child.tag in {"HEAD", "P", "FP", "EXTRACT", "CITA", "EXAMPLE"}
        )
    if set(sections) != EXTRA:
        raise RuntimeError(f"Missing federal text: {EXTRA - sections.keys()}")
    return {"source": source_url, "sha256": digest(raw), "sections": sections}


def collect(scratch, xml, target):
    _, base = source_bundle()
    index, caps = [], {}
    raw = scratch / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    requests = [(industry, limits, page) for industry in INDUSTRIES
                for limits in ((500_000, 19_999_999), (20_000_000, 120_000_000), (120_000_001, 600_000_000))
                for page in (1, 2, 3)]
    with ThreadPoolExecutor(max_workers=10) as pool:
        for audit, rows in pool.map(lambda query: cached_awards(query, raw), requests):
            index.append(audit)
            for row in rows:
                key = row.get("generated_internal_id")
                if key and row.get("Description") and row.get("Award Amount") is not None:
                    caps.setdefault(key, {**row, "source_query": audit["query_id"]})
    for row in base["awards"]:
        caps.setdefault(row["generated_internal_id"], row)
    if len(caps) < 3_000:
        raise RuntimeError(f"Only {len(caps)} usable public award observations were captured")
    laws = law_appendix(xml, base["regulations"]["48"]["url"])
    combined = {"awards": [caps[k] for k in sorted(caps)], "appendix": laws}
    payload = encode(combined)
    packed = gzip.compress(payload, compresslevel=9, mtime=0)
    target.mkdir(parents=True, exist_ok=True)
    write(target / "market-and-law.json.gz", packed)
    save(target / "source-lock.json", {"archive": "market-and-law.json.gz",
         "sha256": digest(packed), "content_sha256": digest(payload), "award_count": len(caps),
         "award_api": AWARD_API, "documentation": AWARD_SOURCE,
         "law": {"url": laws["source"], "sha256": laws["sha256"], "sections": sorted(laws["sections"])},
         "queries": index})
    print({"public_awards": len(caps), "query_successes": sum("sha256" in x for x in index),
           "additional_regulations": len(EXTRA)}, flush=True)


def bundle():
    lock = load(DATA / "source-lock.json")
    supplied = (DATA / lock["archive"]).read_bytes()
    if digest(supplied) != lock["sha256"]:
        raise ValueError("The comparative archive differs from its source lock")
    raw = gzip.decompress(supplied)
    if digest(raw) != lock["content_sha256"]:
        raise ValueError("The comparative data differ from their normalized capture")
    accepted = json.loads(raw)
    if len(accepted["awards"]) != lock["award_count"]:
        raise ValueError("The comparative award count differs")
    return lock, accepted


def main():
    p = ArgumentParser()
    p.add_argument("scratch", type=system_disk)
    p.add_argument("--law-xml", type=system_disk, required=True)
    p.add_argument("--destination", type=system_disk, default=DATA)
    args = p.parse_args()
    collect(args.scratch, args.law_xml, args.destination)


if __name__ == "__main__":
    main()
