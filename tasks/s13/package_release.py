"""Create the private runtime artifact. A caller supplies its path to the offline evaluator."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import tarfile

FILES = (
    "market_vault.sqlite",
    "catalysts.json",
    "event-registry.json",
    "reserves.json",
    "official/3month/response",
    "calibration/calibration.json",
    "native-preflight.json",
    "feasibility.json",
    "feasibility-replay.json.gz",
    "blindness-audit.json",
    "release-gates.json",
    "coverage-final.json",
    "selected-source-records.jsonl.gz",
    "macro-windows.json",
    "macro-component-witness.json",
    "opening-evidence.json",
    "earnings-events.json",
    "chain-evidence.json",
    "data-checks.json",
)


def create(root, dest):
    if dest.exists():
        raise FileExistsError(dest)
    files = FILES + tuple(
        name
        for name in (
            "identity-changes.json",
            "control-ledger-equivalence.json",
            "constituent-check.json",
        )
        if (root / name).is_file()
    )
    for name in files:
        if not (root / name).is_file():
            raise FileNotFoundError(name)
    tmp = dest.with_suffix(".building")
    with tmp.open("xb") as f:
        with (
            gzip.GzipFile(
                filename="", fileobj=f, mode="wb", compresslevel=5, mtime=0
            ) as compressed,
            tarfile.open(fileobj=compressed, mode="w|") as tar,
        ):
            for name in files:
                path = root / name
                info = tarfile.TarInfo(name)
                info.size = path.stat().st_size
                info.mode = (
                    0o444
                    if name in ("market_vault.sqlite", "catalysts.json")
                    else 0o600
                )
                info.mtime = 0
                with path.open("rb") as raw:
                    tar.addfile(info, raw)
    tmp.chmod(0o600)
    tmp.replace(dest)
    with tarfile.open(dest, "r:gz") as tar:
        if tar.getnames() != list(files):
            raise ValueError("Incomplete release archive")
        for name in files:
            with (
                (root / name).open("rb") as original,
                tar.extractfile(name) as recovered,
            ):
                if (
                    hashlib.file_digest(original, "sha256").digest()
                    != hashlib.file_digest(recovered, "sha256").digest()
                ):
                    raise ValueError("Release archive mismatch: " + name)
    with dest.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    return {
        "size": dest.stat().st_size,
        "sha256": digest,
        "vault_sha256": json.loads((root / "release-gates.json").read_text())["sha256"][
            "market_vault.sqlite"
        ],
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("dest", type=Path)
    a = p.parse_args()
    print(json.dumps(create(a.root, a.dest), indent=2))
