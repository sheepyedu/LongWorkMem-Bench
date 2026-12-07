"""Replay 50 identical logical schedules on native AMD64 and Linux ARM64 QEMU."""

import argparse
import os
from pathlib import Path
import subprocess

from tasks.c17.host.runtime import ENGINE, hash_file, read, write_json


def check(go, qemu, bank, out):
    out.mkdir(parents=True, exist_ok=False)
    selected = []
    bank_cases = read(bank / "private/cases.json")
    for family in ("register", "transactions", "bank", "topology", "clock", "storage"):
        cases = [row for row in bank_cases if row["family"] == family]
        selected.extend(cases[:10 if family == "register" else 8])
    assert len(selected) == 50
    schedules = out / "cases.json"
    write_json(schedules, selected)
    outputs = {}
    executables = {}
    for arch in ("amd64", "arm64"):
        binary = out / f"forge-operator-{arch}"
        env = {**os.environ, "GOOS": "linux", "GOARCH": arch, "CGO_ENABLED": "0",
               "GOTOOLCHAIN": "local", "GOPROXY": "off", "GOMAXPROCS": "4"}
        subprocess.run([go, "build", "-trimpath", "-buildvcs=false", "-mod=vendor",
                        "-o", binary, "./cmd/forge-operator"], cwd=ENGINE, env=env, check=True, timeout=180)
        executables[arch] = hash_file(binary)
        target = out / f"{arch}.json"
        runner = [qemu, binary] if arch == "arm64" else [binary]
        subprocess.run([*runner, "--cases", schedules, "--trace", "--workers", "4", "--out", target],
                       env=env, check=True, timeout=180)
        outputs[arch] = read(target)
    rows = []
    for case, amd, arm in zip(selected, outputs["amd64"], outputs["arm64"], strict=True):
        for record in (amd, arm):
            record.pop("wall_seconds", None)
        equal = bool(amd.get("trace_sha256") and amd.get("id") == case["id"] and amd == arm)
        rows.append({"id": case["id"], "equivalent": equal})
    receipt = {"cases": len(rows), "matching": sum(row["equivalent"] for row in rows), "arm64": "qemu-user",
               "cases_sha256": hash_file(schedules), "executables": executables, "rows": rows}
    write_json(out / "receipt.json", receipt)
    if receipt["matching"] != len(rows):
        raise RuntimeError("logical schedules diverged between architectures")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("go", "qemu", "bank", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    receipt = check(args.go.resolve(), args.qemu.resolve(), args.bank.resolve(), args.out.resolve())
    print(f"{receipt['matching']} of {receipt['cases']} replays matched")


if __name__ == "__main__":
    main()
