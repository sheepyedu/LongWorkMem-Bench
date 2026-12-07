"""Restore the released case and verify both signed native histories offline."""

from argparse import ArgumentParser
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory, TemporaryFile

import zstandard

from tasks.w16.acceptance import code_fingerprint
from tasks.w16.common import encode, file_digest, load, system_disk
from tasks.w16.long.domain import RFP
from tasks.w16.long.native import audit
from tasks.w16.long.office import dynamic_files, verify_manifest
from tasks.w16.long.state import apply, initial, project


HERE = Path(__file__).resolve().parent
PACKAGES = ("case-2.2", "case-as-run-2.1-overlay", "as-run-code-2.1",
            "codex-continuous", "claude-continuous")


def unpack(name, descriptor, output):
    digest = sha256()
    with TemporaryFile(dir=output) as joined:
        for part in descriptor["parts"]:
            filename = part["file"]
            relative = Path(filename)
            if relative.parent != Path("archives") or not relative.name.startswith(name + ".tar.zst.part-"):
                raise ValueError(f"Invalid archive part {filename}")
            payload = (HERE / filename).read_bytes()
            if len(payload) != part["bytes"] or sha256(payload).hexdigest() != part["sha256"]:
                raise ValueError(f"Archive part differs at {filename}")
            digest.update(payload)
            joined.write(payload)
        if joined.tell() != descriptor["bytes"] or digest.hexdigest() != descriptor["sha256"]:
            raise ValueError(f"Archive identity differs for {name}")
        joined.seek(0)
        with zstandard.ZstdDecompressor(max_window_size=2**27).stream_reader(joined, closefd=False) as decoded:
            with tarfile.open(fileobj=decoded, mode="r|") as tar:
                tar.extractall(output, filter="data")


def restore_original(latest, overlay, original):
    manifest = load(overlay / "manifest.json")
    original.mkdir()
    for name in ("manifest.json", *manifest["files"]):
        relative = Path(name)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("The historical case contains an invalid path")
        source = overlay / relative
        if not source.is_file():
            source = latest / relative
        target = original / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    return verify_manifest(original)


def restore_observations(case, seat):
    for path in sorted((case / "rounds").rglob("*")):
        if path.is_file():
            destination = seat / "archive" / path.relative_to(case / "rounds")
            if not destination.exists():
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, destination)
    wire = seat / "wire"
    wire.mkdir()
    for source in sorted((seat / "wire-expanded").iterdir()):
        with (wire / (source.name + ".gz")).open("wb") as stream:
            with source.open("rb") as incoming, gzip.GzipFile(filename="", fileobj=stream, mode="wb", mtime=0) as out:
                shutil.copyfileobj(incoming, out)


def verify_filing_history(manifest, seat, expected):
    state = initial(manifest["case_sha256"], manifest["variant"], edition=manifest["edition"])
    receipts, documents = 0, 0
    with TemporaryDirectory(dir=seat) as scratch, (seat / "journal.jsonl").open("rb") as log:
        for line in log:
            event = json.loads(line)
            apply(state, event)
            label = f"R{state['round']}"
            archive = seat / "archive" / label
            if event["action"] == "release":
                sortie = Path(scratch) / label
                for folder in ("bidder_proposals", "comms_pressure_discussions"):
                    (sortie / folder).mkdir(parents=True)
                dynamic_files(state, sortie)
                for document in sortie.rglob("*"):
                    if document.is_file():
                        observed = archive / document.relative_to(sortie)
                        if file_digest(document) != file_digest(observed):
                            raise ValueError(f"A historical exhibit differs in {seat.name}/{label}")
                        documents += 1
            if event["action"] == "filing":
                if (load(archive / "submitted_decision.json") != event["data"] or
                        load(archive / "filing_receipt.json") != state["receipts"][label] or
                        load(archive / "procurement_panel.json") != {"rfp": RFP, **project(state)}):
                    raise ValueError(f"A signed filing or filing-time panel differs in {seat.name}/{label}")
                receipts += 1
    if (receipts, documents) != (expected["filed_windows"], expected["dynamic_documents"]):
        raise ValueError(f"The historical release sequence is incomplete in {seat.name}")
    return receipts, documents


def original_replay(case, seat, source):
    program = ("import json, sys\n"
               "from pathlib import Path\n"
               "from tasks.w16.acceptance import code_fingerprint\n"
               "from tasks.w16.long.score import score_run\n"
               "print(json.dumps([code_fingerprint(), score_run(Path(sys.argv[1]), Path(sys.argv[2]))]))")
    env = {**os.environ, "PYTHONPATH": str(source)}
    record = subprocess.check_output([sys.executable, "-c", program, str(case), str(seat)],
                                     cwd=source, env=env, text=True, timeout=120)
    return json.loads(record)


def main():
    parser = ArgumentParser()
    parser.add_argument("destination", type=system_disk)
    args = parser.parse_args()
    index = load(HERE / "archive-index.json")
    if index["schema"] != 1 or set(index["archives"]) != set(PACKAGES):
        raise ValueError("The W16 release index is incomplete")
    root = args.destination
    root.mkdir(parents=True, exist_ok=False)
    for name in PACKAGES:
        unpack(name, index["archives"][name], root)

    latest, original = root / "case-2.2", root / "case-as-run-2.1"
    actual = restore_original(latest, root / "case-as-run-2.1-overlay", original)
    accepted = load(HERE / "acceptance-2.2.json")
    original_acceptance = load(HERE / "acceptance-as-run-2.1.json")
    reviewed = load(HERE / "review-2.7.json")
    if (verify_manifest(latest)["case_sha256"] != index["latest_case_sha256"] or
            index["latest_case_sha256"] != accepted["case_sha256"] or code_fingerprint() != accepted["code_sha256"]):
        raise ValueError("The restored final case does not match the release")
    if (actual["case_sha256"] != index["as_run_case_sha256"] or
            index["as_run_case_sha256"] != original_acceptance["case_sha256"]):
        raise ValueError("The restored model-facing case differs from the sealed run")

    result = {}
    for name in ("codex-continuous", "claude-continuous"):
        seat = root / name
        restore_observations(original, seat)
        expected = index["seats"][name]
        if file_digest(seat / "journal.jsonl") != expected["journal_sha256"]:
            raise ValueError(f"Signed journal differs for {name}")
        windows, documents = verify_filing_history(actual, seat, reviewed[name])
        original_code, original_result = original_replay(original, seat, root / "as-run-code-2.1")
        sealed = load(seat / "score.json")
        revised = load(seat / "audit-review-2.7.json")
        audience = audit(original, seat)
        if original_code != original_acceptance["code_sha256"] or sealed != original_result:
            raise ValueError(f"The original evaluator or score differs for {name}")
        if encode(audience) != encode(revised) or audience["replayed_score"]["total"] != reviewed[name]["score_reviewed"]:
            raise ValueError(f"Recorded or reviewed replay differs for {name}")
        lines = sum(record["lines"] for record in audience["source_files"].values())
        if (audience["source_files"] != load(seat / "audit.json")["source_files"] or
                lines != reviewed[name]["checked_lines"] or audience["usage"] != reviewed[name]["usage"]):
            raise ValueError(f"Restored native and provider line inventory differs for {name}")
        result[name] = {"windows": windows, "dynamic_documents": documents, "checked_lines": lines,
                        "original": sealed["total"], "reviewed": audience["replayed_score"]["total"],
                        "usage": audience["usage"]["total"]}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
