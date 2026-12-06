"""Capture independently versioned public sources and compile an offline reference shelf."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import argparse
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler
import xml.etree.ElementTree as ET

ROOT = Path(__file__).parent
DATA = ROOT / "data"
BRANDS = {
    "keytruda": "KEYTRUDA", "qlex": "KEYTRUDA QLEX", "opdivo": "OPDIVO",
    "qvantig": "OPDIVO QVANTIG", "opdualag": "OPDUALAG", "ogivri": "OGIVRI",
    "herzuma": "HERZUMA", "imfinzi": "IMFINZI", "tecentriq": "TECENTRIQ",
    "mvasi": "MVASI", "perjeta": "PERJETA", "xgeva": "XGEVA",
}
DAILYMED = {"herceptin": "492dbdb2-077e-4064-bff3-372d6af0a7a2",
            "hylecta": "ebf30894-41cf-480c-8bc3-56f592a13813",
            "kanjinti": "9a94f5b2-b84e-4987-8ea1-c4346db5a5fa"}
RX = {"pembrolizumab": "1547545", "nivolumab": "1597876", "trastuzumab": "224905"}
TITLE = "https://www.govinfo.gov/bulkdata/ECFR/title-42/ECFR-title42.xml"
PURPLE = "https://www.accessdata.fda.gov/drugsatfda_docs/PurpleBook/2026/purplebook-search-October-data-download.csv"
CMS = "https://www.hhs.gov/guidance/sites/default/files/hhs-guidance-documents/CMS/"
OPM = "https://www.opm.gov/policy-data-oversight/pay-leave/federal-holidays/"
SOURCE_URLS = {
    "ecfr42.xml": TITLE,
    "purple.csv": PURPLE,
    "opm-holidays.html": OPM,
    **{f"spl-{name}.xml": f"https://dailymed.nlm.nih.gov/dailymed/services/v2/spls/{set_id}.xml"
       for name, set_id in DAILYMED.items()},
    "cms-2025-july.pdf": CMS + "r13258cp.pdf",
    "cms-2026-april.pdf": CMS + "r13704cp.pdf",
    "rx-version.json": "https://rxnav.nlm.nih.gov/REST/version.json",
    **{f"rx-{name}.json": f"https://rxnav.nlm.nih.gov/REST/rxcui/{cui}/properties.json"
       for name, cui in RX.items()},
    **{f"fda-{slug}.json": "https://api.fda.gov/drug/label.json?" + urlencode(
        {"search": f'openfda.brand_name.exact:"{brand}"', "sort": "effective_time:desc", "limit": 4})
       for slug, brand in BRANDS.items()},
}
SECTIONS = ("414.900", "414.902", "414.904", "414.906", "414.908",
            "424.30", "424.32", "424.33", "424.34", "424.36", "424.44")
MAX_BYTES = 64 * 1024 * 1024


def wire(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def fetched(item, direct):
    name, url = item
    opener = build_opener(ProxyHandler({})) if direct else build_opener()
    for attempt in range(3):
        try:
            with opener.open(Request(url, headers={"User-Agent": "W3-Benchmark/1",
                                                   "Accept": "*/*"}), timeout=30) as response:
                body = response.read(MAX_BYTES + 1)
                if len(body) > MAX_BYTES:
                    raise ValueError(f"Response exceeds capture size for {name}")
                headers = {k: response.headers[k] for k in ("Date", "Last-Modified", "ETag")
                           if k in response.headers}
                entry = {"url": url, "final_url": response.geturl(), "bytes": len(body),
                         "sha256": digest(body), "http_headers": headers,
                         "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            validate(name, body)
            return name, body, entry
        except HTTPError as error:
            if error.code not in (408, 429, 500, 502, 503, 504) or attempt == 2:
                raise RuntimeError(f"{name}: HTTP {error.code}") from error
        except (URLError, TimeoutError) as error:
            if attempt == 2:
                raise RuntimeError(f"{name}: {error}") from error
        time.sleep(2 ** attempt)


def validate(name, body):
    if name.startswith("fda-"):
        brand = BRANDS[name[4:-5]]
        labels = json.loads(body)["results"]
        if not labels or not any(brand in record["openfda"]["brand_name"] for record in labels):
            raise ValueError(f"Exact FDA brand is missing in {name}")
    elif name.startswith("rx-") and name != "rx-version.json":
        ingredient = name[3:-5]
        metadata = json.loads(body)["properties"]
        if (metadata["name"], metadata["rxcui"], metadata["tty"]) != (ingredient, RX[ingredient], "IN"):
            raise ValueError(f"Unexpected RxNorm ingredient in {name}: {metadata}")
    elif name.endswith(".pdf") and not body.startswith(b"%PDF"):
        raise ValueError(f"Expected PDF in {name}")
    elif name == "ecfr42.xml" and not all(f'N="§ {n}"'.encode() in body for n in ("414.904", "424.44")):
        raise ValueError("Title 42 is missing required sections")
    elif name.startswith("spl-"):
        root = ET.fromstring(body)
        set_id = root.find("{urn:hl7-org:v3}setId").attrib["root"]
        if set_id != DAILYMED[name[4:-4]]:
            raise ValueError(f"DailyMed SPL id differs: {name}")
    elif name == "opm-holidays.html" and (b"2026 Holiday Schedule" not in body or b"December 25" not in body):
        raise ValueError("OPM holiday schedule marker missing")
    elif name == "purple.csv" and b"761073" not in body:
        raise ValueError("Purple Book snapshot is missing the Kanjinti BLA")


def capture(directory, direct=False):
    directory.mkdir(parents=True, exist_ok=True)
    lock = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {name: pool.submit(fetched, (name, url), direct)
                   for name, url in SOURCE_URLS.items()}
        failures = []
        for name, future in futures.items():
            try:
                _, raw, entry = future.result()
                (directory / (name + ".gz")).write_bytes(gzip.compress(raw, mtime=0))
                lock[name] = entry
                print(f"{name}: {len(raw):,} bytes", flush=True)
            except (OSError, ValueError, KeyError, RuntimeError) as error:
                failures.append(f"{name}: {error}")
        if failures:
            raise RuntimeError("Source capture failed\n" + "\n".join(failures))
    (directory / "source-lock.json").write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n")


def read_capture(directory=DATA):
    lock = json.loads((directory / "source-lock.json").read_bytes())
    if set(lock) != set(SOURCE_URLS):
        raise ValueError("Frozen sources differ from the registered source set")
    blobs = {}
    for name, entry in lock.items():
        raw = gzip.decompress((directory / (name + ".gz")).read_bytes())
        if entry["url"] != SOURCE_URLS[name] or entry["sha256"] != digest(raw) or entry["bytes"] != len(raw):
            raise ValueError(f"Pinned source differs: {name}")
        validate(name, raw)
        blobs[name] = raw
    return lock, blobs


def sections(raw):
    root = ET.fromstring(raw)
    found = {elem.attrib["N"].removeprefix("§ "): elem for elem in root.iter()
             if elem.attrib.get("TYPE") == "SECTION"
             and elem.attrib.get("N", "").removeprefix("§ ") in SECTIONS}
    if "424.44" not in found or "414.904" not in found:
        raise ValueError("Title 42 section extraction failed")
    return {name: "\n\n".join(" ".join("".join(child.itertext()).split()) for child in elem).strip()
            for name, elem in found.items()}


def shelf(directory=DATA):
    lock, raw = read_capture(directory)
    docs = {}
    rows = []
    for name, brand in BRANDS.items():
        source = f"fda-{name}.json"
        labels = json.loads(raw[source])["results"]
        for idx, label in enumerate(labels, start=1):
            ext = label["openfda"]
            fields = {key: value for key, value in label.items() if key not in {
                "openfda", "spl_patient_package_insert", "spl_medguide", "spl_unclassified_section"}}
            fields["openfda"] = ext
            path = f"FDA/{name}-{idx}.json"
            docs[path] = json.dumps(fields, ensure_ascii=False, indent=2) + "\n"
            rows.append([brand, label["effective_time"], label["set_id"], label["version"], path,
                         lock[source]["url"]])
    buffer = io.StringIO()
    table = csv.writer(buffer, lineterminator="\n")
    table.writerow(["brand", "spl_effective_time", "spl_set_id", "spl_version", "file", "source_url"])
    table.writerows(rows)
    docs["FDA/label-index.csv"] = buffer.getvalue()
    for name in (*RX, "version"):
        docs[f"RxNorm/{name}.json"] = raw[f"rx-{name}.json"].decode() + "\n"
    for name in DAILYMED:
        docs[f"FDA/{name}-spl.xml"] = raw[f"spl-{name}.xml"]
    docs["FDA/purple-book-2026-10.csv"] = raw["purple.csv"].decode("utf-8-sig")
    for name in ("cms-2025-july.pdf", "cms-2026-april.pdf"):
        docs["CMS/" + name] = raw[name]
        docs["CMS/" + name.replace(".pdf", "-excerpt.txt")] = (directory / name.replace(".pdf", "-excerpt.txt")).read_text()
    for section, text in sections(raw["ecfr42.xml"]).items():
        docs[f"CFR/{section}.txt"] = f"42 CFR § {section}\nSnapshot source: {TITLE}\n\n{text}\n"
    return docs


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("capture", "verify"))
    parser.add_argument("--directory", type=Path, default=DATA)
    parser.add_argument("--direct", action="store_true", help="Use the host route without proxy environment variables")
    options = parser.parse_args()
    if options.mode == "capture":
        capture(options.directory, options.direct)
    else:
        index, _ = read_capture(options.directory)
        print(f"Verified {len(index)} original public responses")
