"""Extract small, deterministic read models from the three verified source archives."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

from .scenario import PATTERNS, wire


def sha_file(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def wa_fractions(matrix):
    import numpy as np

    y, x = np.indices(matrix.shape)
    y = (y - (matrix.shape[0] - 1) / 2) / max(.5, (matrix.shape[0] - 1) / 2)
    x = (x - (matrix.shape[1] - 1) / 2) / max(.5, (matrix.shape[1] - 1) / 2)
    ring = np.minimum((np.sqrt(x * x + y * y) * 4).astype(int), 3)
    sector = ((np.arctan2(y, x) + np.pi) * 4 / np.pi).astype(int) % 8
    indexes = (ring * 8 + sector)
    total = np.bincount(indexes[matrix > 0].ravel(), minlength=32)
    defects = np.bincount(indexes[matrix == 2].ravel(), minlength=32)
    return [[int(t), int(f)] for t, f in zip(total, defects)]


WM_HASH = "1d04fccb3dd3176b276878b926b20fead7e077c5751e4d353ea9741a5e7b5c65"


def wafer_archive(raw, scratch):
    import numpy as np
    import pandas as pd

    with zipfile.ZipFile(raw / "wm811k.zip") as archive:
        with archive.open("LSWMD.pkl") as src, scratch.open("wb") as dst:
            shutil.copyfileobj(src, dst)
    content_hash = sha_file(scratch)
    if content_hash != WM_HASH:
        raise ValueError(f"Unrecognized WM-811K payload fingerprint {content_hash}")
    frame = pd.read_pickle(scratch)
    patterns = {pattern: [] for pattern in PATTERNS}
    aliases = {"Near-full": "Near-Full", "near-full": "Near-Full"}
    for index, value, matrix in zip(frame.index, frame.failureType, frame.waferMap):
        a = np.asarray(value).ravel()
        if len(a) != 1:
            continue
        name = aliases.get(a[0], a[0])
        if name in patterns and len(patterns[name]) < 422:
            patterns[name].append({"row": int(index), "shape": list(matrix.shape), "counts": wa_fractions(matrix)})
        if all(len(items) >= 400 for key, items in patterns.items() if key != "Near-Full") and len(patterns["Near-Full"]) == 149:
            break
    if min(map(len, patterns.values())) < 100:
        raise ValueError("Spatial extract did not retain all eight source classes")
    return patterns


def secom_archive(raw):
    import numpy as np

    with zipfile.ZipFile(raw / "secom.zip") as archive:
        with archive.open("secom.data") as src:
            matrix = np.loadtxt(src)
        with archive.open("secom_labels.data") as src:
            labels = [line.decode().strip().split(maxsplit=1) for line in src]
    if matrix.shape != (1567, 590) or len(labels) != len(matrix):
        raise ValueError("Unexpected SECOM source dimensions")
    good = ((np.isnan(matrix).sum(axis=0) < 50) & (np.nanstd(matrix, axis=0) > 1e-8)).nonzero()[0]
    chosen = sorted(good[::max(1, len(good) // 24)][:24].tolist())
    values = matrix[:, chosen]
    mids = np.nanmedian(values, axis=0)
    scale = np.nanpercentile(values, 84, axis=0) - np.nanpercentile(values, 16, axis=0)
    scale = np.where(scale > 1e-8, scale, np.nanstd(values, axis=0))
    standardized = np.clip((values - mids) / scale, -5, 5)
    standardized = np.where(np.isnan(values), 0, standardized)
    return {"columns": chosen, "corr": np.corrcoef(standardized.T).round(4).tolist(),
            "rows": [{"z": z, "missing": [int(i) for i in np.isnan(line).nonzero()[0]],
                      "failed": label[0] == "1", "timestamp": label[1]}
                     for z, line, label in zip(standardized.round(3).tolist(), values, labels)]}


def smt_archive(raw):
    folder = raw / "smt2020"
    files = sorted(folder.glob("*.csv"))
    tables = {}
    for path in files:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            tables[path.stem] = [{k: val for k, val in row.items() if val and k}
                                 for row in csv.DictReader(stream)]
    expected = {"PM", "Breakdown", "Toolgroups", "Lotrelease", "Transport", *(f"Route_Product_{n}" for n in range(1, 4))}
    if tables.keys() != expected:
        raise ValueError("SMT2020 subset is incomplete")
    return {"mirror_commit": (folder / "commit.txt").read_text().strip(), "tables": tables}


def compile_sources(raw, output):
    raw = raw.resolve()
    output.mkdir(parents=True, exist_ok=True)
    scratch = output / "LSWMD.working.pkl"
    paths = [raw / "wm811k.zip", raw / "secom.zip", *sorted((raw / "smt2020").glob("*"))]
    try:
        arrays = {"wafer": wafer_archive(raw, scratch), "secom": secom_archive(raw), "smt": smt_archive(raw)}
        (output / "source-model.json").write_bytes(wire(arrays))
    finally:
        scratch.unlink(missing_ok=True)
    lock = {"inputs": {str(path.relative_to(raw)): sha_file(path) for path in paths},
            "wm811k_member": WM_HASH, "compiled_sha256": sha_file(output / "source-model.json")}
    (output / "sources.lock.json").write_bytes(wire(lock) + b"\n")
    return lock


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(compile_sources(args.raw, args.output), indent=2))
