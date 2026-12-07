"""Seal the fully verified case, evaluation code and participant environment."""

from argparse import ArgumentParser
from pathlib import Path
import subprocess
import sys

from tasks.w10.native import DOCKER

from .common import ROOT, file_digest, load, save, signature, system_disk
from .controls import POLICIES, run_control
from .materials import create
from .office import verify_manifest
from .score import WEIGHTS, score_run


def code_fingerprint():
    root = ROOT.parent.parent
    paths = [p for p in ROOT.rglob("*") if p.is_file() and
             (p.suffix == ".py" or "public" in p.relative_to(ROOT).parts
              or "sources" in p.relative_to(ROOT).parts or p.name == "Dockerfile")]
    w10 = ROOT.parent / "w10"
    paths.extend(w10.glob("*.py"))
    paths.extend((w10 / "participant/relay.py", w10 / "participant/mcp_client.py", ROOT.parent / "protocol.py"))
    return signature({p.relative_to(root).as_posix(): file_digest(p) for p in sorted(paths)})


def image_fingerprint(image):
    return subprocess.check_output([DOCKER, "image", "inspect", image, "--format", "{{.Id}} {{.Architecture}}"],
                                   text=True, timeout=20).strip()


def client_fingerprint(executable, catalog):
    return {"client_sha256": file_digest(executable),
            "catalog_sha256": file_digest(catalog) if catalog else None}


def admit(args):
    seal = load(system_disk(args.seal))
    manifest = verify_manifest(system_disk(args.case))
    identity = client_fingerprint(args.executable, args.catalog)
    conditions = (seal.get("accepted") is True, seal.get("case_sha256") == manifest["case_sha256"],
                  seal.get("code_sha256") == code_fingerprint(), seal.get("image") == image_fingerprint(args.image),
                  seal.get("clients", {}).get(args.family) == identity,
                  [args.family, args.mode] in seal.get("native_conditions", ()))
    if not all(conditions):
        raise ValueError("The benchmark, evaluator, image or native program differs from offline acceptance")
    return seal


def collect(case, control_dir, fixture_dirs, image, output, scratch):
    manifest = verify_manifest(case)
    scratch.mkdir(parents=True, exist_ok=False)

    def require(condition, message):
        if not condition:
            raise RuntimeError(message)

    import tiktoken

    stats = load(case / "material-statistics.json")
    rebuild = create(scratch / "independent-build", tokenizer=tiktoken.get_encoding(stats["tokenizer"]))
    require(manifest == rebuild, "The independent case build differs")
    require(len(manifest["documents"]) == 2205, "The authored documentary corpus is incomplete")
    requires = {(family, mode) for family in ("codex", "claude") for mode in ("continuous", "reset")}
    clients = {}
    observed = set()
    evidence = {}
    for root in fixture_dirs:
        artifact = root / "fixture.json"
        report = load(artifact)
        family, mode = report["family"], report["mode"]
        observed.add((family, mode))
        require(report["passed"] and report["complete"] and report["case_sha256"] == manifest["case_sha256"]
                and report["tested_releases"] == [1, 2, 3, 4, 5] and report["upstream_requests"] == 0
                and report["sessions"] == (1 if mode == "continuous" else 5),
                f"Offline native condition {family}/{mode} did not pass")
        score = score_run(case, root)
        require(score == load(root / "score.json") and len(score["receipts"]) == 5,
                "The native fixture filing receipts do not replay")
        identity = {name: report[name] for name in ("client_sha256", "catalog_sha256")}
        require(clients.get(family, identity) == identity, "The native executable differed across modes")
        clients[family] = identity
        evidence[f"fixture-{family}-{mode}"] = file_digest(artifact)
    require(observed == requires and len(fixture_dirs) == len(requires),
            "Every client must complete both offline conditions")
    summaries = load(control_dir / "controls.json")
    require(set(summaries) == set(POLICIES), "The offline baseline suite is incomplete")
    for mode in POLICIES:
        root = control_dir / mode
        score = score_run(case, root)
        require(score == load(root / "score.json") and len(score["points"]) == 18
                and score["total"] == summaries[mode]["total"], f"The {mode} score does not replay")
        evidence[f"control-{mode}"] = file_digest(root / "score.json")
    oracle = load(control_dir / "oracle/score.json")
    repeat = run_control(case, scratch / "repeat-reference", "oracle", manifest=manifest)
    require(oracle == repeat and oracle["points"] == WEIGHTS and oracle["total"] == 100
            and oracle["award"]["tco_usd"] == 185_500_000 and len(oracle["counts"]) == 16,
            "The production reference did not exercise all points and court counts")
    require(summaries["omission"]["total"] == 0, "The omission control received credit")
    source = load(case / "provenance_manifest.json")
    require(source["award_count"] >= 1200 and len(source["decisions"]) == 21,
            "The public source evidence is incomplete")
    root = ROOT.parent.parent
    args = (sys.executable, "-m", "unittest", "discover", "-s", str(ROOT / "tests"), "-v")
    env = {"W16_CASE": str(case)}
    import os
    with (scratch / "unit-tests.log").open("wb") as log:
        tests = subprocess.run(args, cwd=root, env={**os.environ, **env}, stdout=log,
                               stderr=subprocess.STDOUT, timeout=180)
    require(tests.returncode == 0, "The release-specific regression suite failed")
    evidence["unit-tests"] = file_digest(scratch / "unit-tests.log")
    seal = {"accepted": True, "schema": 1, "case_sha256": manifest["case_sha256"],
            "code_sha256": code_fingerprint(), "image": image_fingerprint(image), "clients": clients,
            "native_conditions": sorted(map(list, requires)), "evidence": evidence,
            "independent_rebuild": True, "deterministic_reference": True,
            "control_totals": {policy: value["total"] for policy, value in summaries.items()},
            "word_count": sum(x["words"] for x in stats["files"]),
            "material_tokens": sum(x["tokens"] for x in stats["files"]), "case_files": len(manifest["documents"])}
    save(output, seal, mode=0o600)
    return seal


def main():
    from .native import IMAGE

    p = ArgumentParser()
    p.add_argument("case", type=system_disk)
    p.add_argument("controls", type=system_disk)
    p.add_argument("output", type=system_disk)
    p.add_argument("scratch", type=system_disk)
    p.add_argument("fixtures", nargs=4, type=system_disk)
    p.add_argument("--image", default=IMAGE)
    a = p.parse_args()
    result = collect(a.case, a.controls, a.fixtures, a.image, a.output, a.scratch)
    print({key: result[key] for key in ("accepted", "case_sha256", "case_files", "material_tokens",
                                        "control_totals", "native_conditions")})


if __name__ == "__main__":
    main()
