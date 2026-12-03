"""Package a completed native trace with its original and independently audited measurements."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import tarfile


def archive(run, dest):
    if dest.exists():
        raise FileExistsError(dest)
    required = [
        "manifest.json",
        "score.json",
        "audit.json",
        "decisions.json",
        "evidence-use.json",
        "settlement.json",
    ]
    if (run / "quarterly-score.json").exists():
        required.append("quarterly-score.json")
        audit = json.loads((run / "audit.json").read_text())
        if (
            audit.get("status") != "complete"
            or audit.get("issues") != []
            or [w["window"] for w in audit.get("windows", [])] != list(range(1, 91))
            or audit.get("quarterly")
            != json.loads((run / "quarterly-score.json").read_text())
        ):
            raise ValueError("Quarterly result has not passed independent replay")
        from .rollout_audit import evidence_hashes

        if audit.get("evidence_sha256") != evidence_hashes(run):
            raise ValueError(
                "Run changed since audit; replay the exact evidence before archiving"
            )
    else:
        if (run / "quarterly-score-at-launch.json").exists() or json.loads(
            (run / "manifest.json").read_text()
        ).get("official_score_file") == "quarterly-score.json":
            raise ValueError("Missing official quarterly score")
        required.extend(["score-final.json", "equivalence.json"])
    for file in required:
        if not (run / file).is_file():
            raise FileNotFoundError(file)
    if json.loads((run / "manifest.json").read_text())["status"] != "complete":
        raise ValueError("Run is not complete")
    files = sorted(p for p in run.rglob("*") if p.is_file() and not p.is_symlink())
    hashes = {}
    tmp = dest.with_suffix(".building")
    with (
        tmp.open("xb") as sink,
        gzip.GzipFile(
            filename="", fileobj=sink, mode="wb", compresslevel=3, mtime=0
        ) as g,
        tarfile.open(fileobj=g, mode="w|") as tar,
    ):
        for p in files:
            name = str(p.relative_to(run))
            info = tarfile.TarInfo(name)
            info.size = p.stat().st_size
            info.mode = 0o600
            info.mtime = 0
            with p.open("rb") as stream:
                tar.addfile(info, stream)
            with p.open("rb") as stream:
                hashes[name] = hashlib.file_digest(stream, "sha256").hexdigest()
    with tarfile.open(tmp, mode="r|gz") as tar:
        actual = {}
        for member in tar:
            with tar.extractfile(member) as f:
                actual[member.name] = hashlib.file_digest(f, "sha256").hexdigest()
    if actual != hashes:
        raise ValueError("Archive readback mismatch")
    tmp.chmod(0o600)
    tmp.replace(dest)
    with dest.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {
        "file": dest.name,
        "bytes": dest.stat().st_size,
        "files": len(hashes),
        "sha256": digest,
        "trace_file_hashes": hashes,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("dest", type=Path)
    a = p.parse_args()
    out = archive(a.run, a.dest)
    a.dest.with_suffix(".checksums.json").write_text(json.dumps(out, indent=2))
    print(out["files"], out["bytes"])
