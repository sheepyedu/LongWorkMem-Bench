"""Freeze the tested task, both native clients, and an independent offline referee."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from .native import DOCKER, system_path
from .native_io import BUILD, ROOT
from .scenario import EDITION, Instance, SEEDS, digest, wire
from .scoring import WEIGHTS
from .sources import sha_file

IMAGES = ("lwmb-s2-seat:1", "lwmb-s2-referee:1")


def image_id(image):
    return subprocess.check_output([DOCKER, "image", "inspect", image, "--format", "{{.Id}}"],
                                   text=True).strip()


def code_hashes():
    files = [*ROOT.glob("*.py"), *ROOT.glob("tests/*.py"), ROOT / "participant/TASK.md", ROOT / "Dockerfile", ROOT / "sources.lock.json"]
    return {str(path.relative_to(ROOT)): sha_file(path) for path in sorted(files)}


def independently_grade(journal, vault, source, anchors, instance=Instance()):
    # Source material and the private ledger cross only the separate referee mount.
    documents = {"calls.jsonl": journal, "fab_vault.sqlite": vault, "source-model.json": source, "anchors.json": anchors}
    with TemporaryDirectory(prefix="s2-replay-", dir="/root/fab-s2-data") as temp:
        stage = Path(temp)
        stage.chmod(0o755)
        for name, path in documents.items():
            file = stage / name
            file.write_bytes(path.read_bytes())
            file.chmod(0o444)
        command = [DOCKER, "run", "--rm", "--network=none", "--read-only", "--user", "65533:65533", "--pids-limit", "64",
                   "--mount", f"type=bind,source={stage},target=/case,readonly", IMAGES[1],
                   *[f"/case/{key}" for key in documents], "--seed", str(instance.seed), "--variant", instance.variant]
        return json.loads(subprocess.check_output(command, timeout=300))


def make_certificate(output, controls, source, preflights, binaries, catalog):
    output = system_path(output)
    controls, source, catalog = map(system_path, (controls, source, catalog))
    lock = json.loads((ROOT / "sources.lock.json").read_bytes())
    if sha_file(source) != lock["compiled_sha256"]:
        raise ValueError("The source model differs from the frozen three-source extract")
    qualification = json.loads((controls / "calibration.json").read_bytes())
    pairs = {(x["instance"]["seed"], x["instance"]["variant"]) for x in qualification}
    if len(qualification) != 20 or pairs != {(seed, kind) for seed in SEEDS for kind in ("A", "flip")}:
        raise ValueError("Need all ten base and ten flipped deterministic calibrations")
    for item in qualification:
        instance = Instance(**item["instance"])
        gate = item["controls"]["reference"]
        if gate["score"] != 100 or gate["subscores"] != WEIGHTS:
            raise ValueError(f"Reference fails to reach every point on {instance}")
        if item["controls"]["idle"]["score"] != 0 or gate["physical"]["delivery"] < .98:
            raise ValueError(f"Idle or delivery admission failed on {instance}")
        if gate["physical"]["qtime_wafer_fraction"] >= .005 or gate["physical"]["failures"] != 0:
            raise ValueError(f"Queue or maintenance admission failed on {instance}")
        if len(gate["physical"]["causal_evidence"]) != 4 or gate["physical"]["doe_wafers"] != 16:
            raise ValueError(f"Matched experiment admission failed on {instance}")
    test_cmd = ["python", "-m", "unittest", "discover", "-s", "tasks/s2/tests", "-t", "."]
    import os
    results = subprocess.run(test_cmd, cwd=ROOT.parent.parent, capture_output=True, text=True,
                             env={**os.environ, "FAB_TEST_SOURCE": str(source)}, check=True, timeout=300)
    if "skipped" in results.stderr:
        raise ValueError("The official suite must load the real-source corpus")
    binary_meta = {}
    receipt_hashes = set()
    for family, path in preflights.items():
        preflight = json.loads(path.read_bytes())
        if not (preflight["passed"] and preflight["fixture"] and preflight["windows"] == 4 and preflight["family"] == family):
            raise ValueError(f"{family} isolated preflight did not pass")
        receipt_hashes.add(preflight["receipts_sha256"])
        binary = system_path(binaries[family])
        binary_meta[family] = {"name": family, "sha256": sha_file(binary), "fixture_sha256": sha_file(path)}
    if len(receipt_hashes) != 1:
        raise ValueError("The two isolated native clients did not reproduce the same fixture commitments")
    case = controls / f"{SEEDS[0]}-A"
    offline = independently_grade(case / "reference.jsonl", case / "fab_vault.sqlite", source, case / "anchors.json")
    expected = next(item["controls"]["reference"] for item in qualification if item["instance"] == vars(Instance()))
    for key in ("score", "subscores", "ledger_sha256", "receipt_root"):
        if offline[key] != expected[key]:
            raise ValueError(f"Independent referee mismatch on {key}")
    by_strategy = defaultdict(list)
    for item in qualification:
        for tag, control in item["controls"].items():
            by_strategy[tag].append(control["score"])
    filename = controls / "calibration.json"
    manifest = {"edition": EDITION, "instance": vars(Instance()), "source": str(source),
                "source_sha256": sha_file(source), "vault": str(case / "fab_vault.sqlite"),
                "vault_sha256": sha_file(case / "fab_vault.sqlite"), "anchors": str(case / "anchors.json"),
                "anchors_sha256": sha_file(case / "anchors.json"), "calibration": str(filename),
                "calibration_sha256": sha_file(filename), "binary": binary_meta, "code": code_hashes(),
                "catalog_sha256": sha_file(catalog), "tokenizer_sha256": sha_file(BUILD / "snapshots/tokenizer.gz"),
                "images": {image: image_id(image) for image in IMAGES},
                "range_by_strategy": {tag: [min(points), max(points)] for tag, points in by_strategy.items()},
                "independent_replay": offline, "tests": results.stderr.strip()}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as file:
        file.write(wire({**manifest, "certificate_sha256": digest(manifest)}) + b"\n")
    return manifest


def verify(path, family, binary, catalog):
    data = json.loads(system_path(path).read_bytes())
    fingerprint = data.pop("certificate_sha256")
    if data["edition"] != EDITION or digest(data) != fingerprint or data["code"] != code_hashes():
        raise ValueError("The S2 admission certificate does not match current files")
    for label in ("source", "vault", "anchors", "calibration"):
        if sha_file(system_path(data[label])) != data[label + "_sha256"]:
            raise ValueError(f"Frozen {label} fingerprint changed")
    if sha_file(system_path(binary)) != data["binary"][family]["sha256"]:
        raise ValueError("The native executable differs from the tested client")
    if family == "codex" and sha_file(system_path(catalog)) != data["catalog_sha256"]:
        raise ValueError("The Codex catalogue differs from the gated fixture")
    if data["images"] != {image: image_id(image) for image in IMAGES}:
        raise ValueError("A role image differs from the tested container")
    if sha_file(BUILD / "snapshots/tokenizer.gz") != data["tokenizer_sha256"]:
        raise ValueError("The local context estimator changed")
    return {**data, "certificate_sha256": fingerprint}


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    for name in ("output", "controls", "source", "codex-preflight", "claude-preflight", "codex", "claude", "catalog"):
        arg.add_argument(name, type=Path)
    args = vars(arg.parse_args())
    preflight = {family: args[family + "-preflight"] for family in ("codex", "claude")}
    binaries = {family: args[family] for family in ("codex", "claude")}
    result = make_certificate(args["output"], args["controls"], args["source"], preflight, binaries, args["catalog"])
    print(wire({"certified": True, "range_by_strategy": result["range_by_strategy"],
                "score": result["independent_replay"]["score"]}).decode())


if __name__ == "__main__":
    main()
