"""Verify the archived native runs and score their accepted actions on Harbor 2.1."""

import argparse
import gzip
from hashlib import file_digest as hash_file, sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SNAPSHOT_FIELDS = (
    "claims", "audits", "routes", "outcomes", "reservations", "checkpoints",
    "checkpoint_truth", "tax_receipts", "tax_reviews", "shift", "final",
)


def file_digest(path):
    with path.open("rb") as stream:
        return hash_file(stream, "sha256").hexdigest()


def business_materials(book):
    files = dict(book.reference_files)
    files.pop("Reference/Finance/operating-handbook.md")
    for shift in book.shifts:
        files.update(shift.files)
    return {path: sha256(contents.encode() if isinstance(contents, str) else contents).hexdigest()
            for path, contents in files.items()}


def dump_json(path, value):
    path.write_text(json.dumps(value, sort_keys=True, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")


def unpack(archive, destination, mode):
    with tarfile.open(fileobj=archive, mode=mode) as tar:
        for member in tar:
            if not member.isdir() and not member.isfile():
                raise ValueError(f"Unexpected archive entry {member.name}")
            tar.extract(member, path=destination, filter="data")


def verify_files():
    files = []
    for line in (HERE / "SHA256SUMS").read_text(encoding="ascii").splitlines():
        expected, name = line.split("  ", 1)
        path = HERE / name
        if path.name != name or file_digest(path) != expected:
            raise ValueError(f"Published bytes differ for {name}")
        files.append(name)
    return files


def unpack_run(family, names, output):
    import zstandard

    parts = sorted(HERE / name for name in names if name.startswith(f"{family}.tar.zst.part-"))
    if not parts:
        raise ValueError(f"Missing archive parts for {family}")
    run = output / family
    run.mkdir()
    combined = output / f"{family}.tar.zst"
    with combined.open("wb") as compressed:
        for part in parts:
            with part.open("rb") as source:
                shutil.copyfileobj(source, compressed)
    with combined.open("rb") as compressed:
        reader = zstandard.ZstdDecompressor(max_window_size=128 * 1024 * 1024).stream_reader(compressed)
        with reader:
            unpack(reader, run, "r|")
    combined.unlink()

    # Provider archives store the original decompressed bodies so the outer
    # compression can deduplicate repeated context across requests.
    wire_bytes = run / "wire-bytes"
    wire = run / "wire"
    wire.mkdir()
    for path in sorted(wire_bytes.iterdir()):
        with path.open("rb") as original, gzip.open(wire / (path.name + ".gz"), "wb", compresslevel=1) as restored:
            shutil.copyfileobj(original, restored)
        path.unlink()
    wire_bytes.rmdir()
    return run


def read_as_run(evaluator, run):
    sys.path.insert(0, str(evaluator))
    from tasks.w3.audit import summarize
    from tasks.w3.pressure.run import edition

    frozen = edition()
    report = summarize(run, run.parent / (run.name + "-audit"), edition=frozen)
    book = frozen.book()
    desk = frozen.replay(book, run / "desk-events.jsonl")
    state = {name: getattr(desk, name) for name in SNAPSHOT_FIELDS}
    state["events"] = [row for row in desk.events if row["event"] == "cutoff"]
    evidence = {key: report[key] for key in ("score", "model", "desk_sha256", "wire_index_sha256")}
    dump_json(run / "replayed-state.json", {"materials": business_materials(book), "desk": state, **evidence})


def replay_suite(output):
    from tasks.w3.native import system_path
    from tasks.w3.pressure.book import make
    from tasks.w3.pressure.score import grade

    names = verify_files()
    output = system_path(output)
    output.mkdir(parents=True, exist_ok=False)
    evaluator = output / "as-run"
    evaluator.mkdir()
    with (HERE / "as-run-code.tar.xz").open("rb") as source:
        unpack(source, evaluator, "r|xz")
    for name in ("tasks/w3/data", "tasks/w3/pressure/data"):
        shutil.copytree(ROOT / name, evaluator / name)

    freeze = HERE / "as-run-freeze.json"
    as_run = json.loads(freeze.read_bytes())
    for name, expected in as_run["inputs"]["files"].items():
        if file_digest(evaluator / "tasks/w3" / name) != expected:
            raise ValueError(f"The frozen evaluator file differs at {name}")
    seal = file_digest(freeze)
    original = json.loads((ROOT / "tasks/w3/verification/pressure-results.json").read_bytes())["rollouts"]
    book = make()
    materials = business_materials(book)
    summary = {}
    for family in ("codex", "claude"):
        run = unpack_run(family, names, output)
        settings = json.loads((run / "run.json").read_bytes())["settings"]
        if settings["freeze"] != seal or settings["family"] != family or settings["fixture"]:
            raise ValueError(f"{family} does not match the native freeze")
        subprocess.run([sys.executable, "-I", __file__, "--read-as-run", str(evaluator), str(run)],
                       check=True)
        archived = json.loads((run / "replayed-state.json").read_bytes())
        if any(archived[key] != original[family][key]
               for key in ("score", "model", "desk_sha256", "wire_index_sha256")):
            raise ValueError(f"{family} archive differs from the original audited traces")
        if materials != archived["materials"]:
            raise ValueError("The repaired scorer must use the same business files as the archived run")
        for name in ("checkpoints", "checkpoint_truth"):
            archived["desk"][name] = {int(key): value for key, value in archived["desk"][name].items()}
        corrected = grade(book, SimpleNamespace(**archived["desk"]))
        if not corrected["end_to_end_finished"] or corrected["cutoffs"] != 24:
            raise ValueError(f"{family} archive is incomplete")
        dump_json(run / "score-2.1.json", corrected)
        summary[family] = {"model": archived["model"], "cutoffs": corrected["cutoffs"],
                           "as_run": archived["score"], "reviewed": corrected["score"],
                           "groups": {name: {key: value for key, value in item.items() if key != "checks"}
                                      for name, item in corrected["groups"].items()}}
    dump_json(output / "replay-summary.json", summary)
    return summary


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--read-as-run":
        read_as_run(*map(Path, sys.argv[2:]))
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("output", type=Path)
        summary = replay_suite(parser.parse_args().output)
        for family, run in summary.items():
            print(f"{family} {run['cutoffs']}/24 shifts · {run['as_run']:.6f} → {run['reviewed']:.6f}")
