"""Acquire the publisher's raw experimental members on the system disk."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest
import json
import os
from pathlib import Path
import re
import shutil
from urllib.request import urlopen
from zipfile import ZipFile

from .ranges import RemoteZipBytes
from .runtime import bind, save

WARWICK = (
    "https://data.mendeley.com/public-files/datasets/bf6fksxpp2/files/"
    "7e956baf-2380-4ffa-a06f-dd22466f0f29/file_downloaded?version=2",
    2_330_010_323,
    "973ccb4fc2ba171f57d71090c8b9de942fba9274cb88abb8115786e4601c0844",
)
HG2 = ("https://data.mendeley.com/public-api/zip/cp3473x7xv/download/3", 261_419_653)
ROOT_URL = "https://zenodo.org/api/records/"
DOW = ("https://www.magnumsolvent.com/productdata/Product%20Literature/Heat%20Transfer%20Fluids/"
       "Engineering%20%26%20Operating%20Guide%20-%20DOWTHERM%20SR-1.pdf")


def hashfile(path, method="sha256"):
    with path.open("rb") as source:
        return file_digest(source, method).hexdigest()


def acquire_warwick(out, workers):
    import py7zr

    url, size, expected = WARWICK
    archive = out / "warwick.7z"
    part = archive.with_suffix(".partial")
    marks = out / "warwick-blocks"
    step = 4 * 1024 * 1024
    if not archive.is_file():
        marks.mkdir(exist_ok=True)
        fd = os.open(part, os.O_CREAT | os.O_RDWR, mode=0o600)
        try:
            os.ftruncate(fd, size)

            def chunk(start):
                marker = marks / str(start)
                if marker.exists():
                    return
                source = RemoteZipBytes(url, size)
                raw = source.download(start, min(start + step, size))
                if os.pwrite(fd, raw, start) != len(raw):
                    raise OSError("Incomplete disk write")
                marker.touch()

            with ThreadPoolExecutor(max_workers=workers) as pool:
                list(pool.map(chunk, range(0, size, step)))
        finally:
            os.close(fd)
        if hashfile(part) != expected:
            raise ValueError("Warwick archive does not match its published digest")
        part.rename(archive)
    if hashfile(archive) != expected:
        raise ValueError("Warwick archive does not match its published digest")
    member = "CoreTemperature_AgeingStudy/LoadProfileTesting/LoadProfile_dataTable.mat"
    target = out / "selected" / "LoadProfile_dataTable.mat"
    if not target.is_file():
        extraction = out / "warwick-source"
        with py7zr.SevenZipFile(archive) as source:
            source.extract(extraction, targets=[member])
        shutil.move(extraction / member, target)
    return {"doi": "10.17632/bf6fksxpp2.2", "url": url, "member": member,
            "file": target.name, "sha256": hashfile(target)}


def zenodo(number, filename):
    with urlopen(ROOT_URL + str(number), timeout=45) as src:
        metadata = json.load(src)
    record = next(x for x in metadata["files"] if x["key"] == filename)
    return record["links"]["self"], record["size"]


def zip_members(out, workers):
    aging = zenodo(10637534, "Expt 4 - Drive Cycle Aging (Control).zip")
    cooling = zenodo(6421061, "M50.zip")
    sources = {"hg2": HG2, "aging": aging, "basecooled": cooling}

    def included(corpus, name):
        if corpus == "hg2":
            return (bool(re.search(r"/(?:n10|0|10|25|40)degC/\d+_(?:US06|LA92|UDDS)\.csv$", name)))
        if corpus == "basecooled":
            return name.endswith(".mat")
        return (("Summary Data/Performance Summary" in name and name.endswith(".csv"))
                or ("Hybrid CC-Pulse Voltage Curves" in name and re.search(r" - RPT[19] - ", name)
                    and name.endswith("discharge data.csv")) or name.endswith("Expt_4_DriveCycle.txt"))

    targets = []
    for corpus, (url, size) in sources.items():
        with ZipFile(RemoteZipBytes(url, size, block=640 * 1024)) as z:
            for entry in z.infolist():
                if not included(corpus, entry.filename):
                    continue
                prefix = Path(entry.filename).parent.name + "_" if corpus == "hg2" else ""
                filename = corpus + "_" + prefix + Path(entry.filename).name
                targets.append((url, size, entry.filename, f"{entry.CRC:08x}", filename))

    def extract(item):
        url, size, name, crc, filename = item
        path = out / "selected" / filename
        if not path.exists():
            with ZipFile(RemoteZipBytes(url, size, block=640 * 1024)) as z:
                raw = z.read(name)
            temp = path.with_suffix(".partial")
            temp.write_bytes(raw)
            temp.replace(path)
        return {"url": url, "member": name, "file": filename, "crc32": crc, "sha256": hashfile(path)}

    with ThreadPoolExecutor(max_workers=min(8, workers)) as pool:
        return list(pool.map(extract, targets))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=16)
    args = parser.parse_args()
    bind(args.out, "/sources")
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "selected").mkdir(exist_ok=True)
    args.workers = max(1, min(32, args.workers))
    warwick = acquire_warwick(args.out, args.workers)
    entries = zip_members(args.out, args.workers)
    guide = args.out / "thermal-property-pdf.raw"
    if not guide.exists():
        with urlopen(DOW, timeout=45) as response:
            guide.write_bytes(response.read())
    save(args.out / "raw-members-lock.json", [warwick, *entries,
         {"url": DOW, "file": guide.name, "sha256": hashfile(guide)}])


if __name__ == "__main__":
    main()
