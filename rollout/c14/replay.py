"""Restore the C14 release and verify either native trajectory offline."""

from argparse import ArgumentParser
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import tarfile
from tempfile import TemporaryFile

import zstandard

from tasks.c14.author.audit import audit
from tasks.c14.author.evaluate import evaluate
from tasks.c14.common import load, sha_file, write_json
from tasks.c14.edition import matches_seal, validate_case
from tasks.c14.engine import IMAGE, system_disk


HERE = Path(__file__).resolve().parent
ARCHIVES = {
    "case-1.3": ".",
    "case-as-run-1.1": ".",
    "as-run-code-1.1": ".",
    "codex-native-1.1": "codex",
    "claude-native-1.1": "claude",
}


def unpack(name, archive, destination):
    destination.mkdir(parents=True, exist_ok=True)
    digest = sha256()
    size = 0
    with TemporaryFile(dir=destination) as joined:
        for part in archive["parts"]:
            basename = part["file"]
            if Path(basename).name != basename or not basename.startswith(f"{name}.tar.zst.part-"):
                raise ValueError(f"Invalid archive part name: {basename}")
            data = (HERE / basename).read_bytes()
            if sha256(data).hexdigest() != part["sha256"]:
                raise ValueError(f"Archive part differs: {basename}")
            joined.write(data)
            digest.update(data)
            size += len(data)
        if size != archive["bytes"] or digest.hexdigest() != archive["sha256"]:
            raise ValueError(f"Archive digest differs: {name}")
        joined.seek(0)
        decompressor = zstandard.ZstdDecompressor(max_window_size=2**27)
        with decompressor.stream_reader(joined, closefd=False) as decoded:
            with tarfile.open(fileobj=decoded, mode="r|") as tar:
                tar.extractall(destination, filter="data")


def restore_wire(run):
    expanded = run / "wire-expanded"
    wire = run / "wire"
    wire.mkdir()
    for source in sorted(expanded.iterdir()):
        with source.open("rb") as incoming, (wire / (source.name + ".gz")).open("wb") as outgoing:
            with gzip.GzipFile(filename="", mode="wb", fileobj=outgoing, mtime=0) as compressed:
                shutil.copyfileobj(incoming, compressed)
    shutil.rmtree(expanded)


def main():
    parser = ArgumentParser()
    parser.add_argument("destination", type=system_disk)
    parser.add_argument("--pdk", type=system_disk, help="Run clean 1.3 hardware verification with the pinned Sky130 PDK")
    args = parser.parse_args()
    index = load(HERE / "archive-index.json")
    if index.get("schema") != 1 or set(index["archives"]) != set(ARCHIVES):
        raise ValueError("The C14 publication index is incomplete")

    target = args.destination
    target.mkdir(parents=True, exist_ok=False)
    for name, directory in ARCHIVES.items():
        unpack(name, index["archives"][name], target / directory)

    case = target / "case-1.3"
    current = validate_case(case)
    previous = validate_case(target / "case-as-run-1.1")
    if current != index["case_1.3"] or previous != index["case_1.1"]:
        raise ValueError("A restored case differs from its build seals")
    seal = load(HERE / "acceptance-1.3.json")
    original_seal = load(HERE / "acceptance-as-run-1.1.json")
    for acceptance, fingerprint in ((seal, current), (original_seal, previous)):
        if acceptance.get("accepted") is not True or any(
                acceptance.get(key) != value for key, value in fingerprint.items()):
            raise ValueError("The acceptance seal describes a different case")
    if (sha_file(HERE / "verification-1.3.json") != seal["tests_sha256"]
            or sha_file(HERE / "verification/reference-score.json") != seal["score_sha256"]):
        raise ValueError("The offline verification evidence differs from the acceptance seal")
    if args.pdk:
        if not matches_seal(case, args.pdk, IMAGE, seal):
            raise ValueError("Use the sealed source, EDA image and PDK for a scored replay")
        if os.geteuid() == 0:
            for path in case.rglob("*"):
                os.chown(path, 1000, 1000)
            os.chown(case, 1000, 1000)

    reports = {}
    for seat in ("codex", "claude"):
        run = target / seat
        restore_wire(run)
        saved = load(run / "audit-full.json")
        observed = audit(run)
        for key in ("receipts", "usage", "wire_inventory", "counts"):
            if saved[key] != observed[key]:
                raise ValueError(f"{seat} replay differs in {key}")
        write_json(run / "replayed-audit.json", observed)
        reports[seat] = {"receipts": observed["receipts"], "wire_files": len(observed["wire_inventory"]),
                         "usage": observed["usage"], "as_run": load(run / "score.json")["total"]}
        if args.pdk:
            actual = evaluate(case, run, args.pdk, reference=load(HERE / "reference-metrics.json"),
                              output=target / f"{seat}-regrade")
            expected = load(HERE / f"{seat}-score-1.3.json")
            if actual != expected:
                raise ValueError(f"{seat} hardware regrade differs from the reviewed score")
            reports[seat]["reviewed"] = actual["total"]
    write_json(target / "replay-summary.json", reports)
    print(json.dumps(reports, indent=2))


if __name__ == "__main__":
    main()
