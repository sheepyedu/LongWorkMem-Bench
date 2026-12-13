"""Freeze official jurisdictional material that supports the dated simulation."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
from tasks.w3.sources import digest, fetched

DATA = Path(__file__).parent / "data"
URLS = {
    "ca-medicines.html": "https://cdtfa.ca.gov/lawguides/vol1/sutr/1591.html",
    "wa-medical.html": "https://www.law.cornell.edu/regulations/washington/WAC-458-20-18801",
    "wa-matc.html": "https://www.law.cornell.edu/regulations/washington/WAC-458-20-19301",
    "irs-device.html": "https://www.irs.gov/newsroom/medical-device-excise-tax",
    "ecfr19.xml": "https://www.govinfo.gov/bulkdata/ECFR/title-19/ECFR-title19.xml",
    "cbp-fy2026.pdf": "https://www.govinfo.gov/content/pkg/FR-2025-07-23/pdf/2025-13869.pdf",
    "cbp-fy2027.txt": "https://www.govinfo.gov/content/pkg/FR-2026-07-31/html/2026-15530.htm",
}


def capture(destination=DATA):
    captures = {}
    with ThreadPoolExecutor(max_workers=7) as pool:
        jobs = {name: pool.submit(fetched, (name, url), True) for name, url in URLS.items()}
        for name, job in jobs.items():
            try:
                _, raw, row = job.result()
            except (OSError, RuntimeError) as error:
                raise RuntimeError(f"Could not capture {name}. The existing source lock is intact.") from error
            captures[name] = (gzip.compress(raw, mtime=0), row)
    destination.mkdir(parents=True, exist_ok=True)
    for name, (compressed, _) in captures.items():
        (destination / (name + ".gz")).write_bytes(compressed)
    lock = {name: row for name, (_, row) in captures.items()}
    (destination / "lock.json").write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n")


def verified():
    lock = json.loads((DATA / "lock.json").read_bytes())
    if set(lock) != set(URLS):
        raise ValueError("Pressure source snapshots are incomplete")
    for name, entry in lock.items():
        raw = gzip.decompress((DATA / (name + ".gz")).read_bytes())
        if digest(raw) != entry["sha256"] or entry["url"] != URLS[name]:
            raise ValueError(f"Archived source differs: {name}")
    return lock


if __name__ == "__main__":
    capture()
