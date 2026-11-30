"""Prepare an English C5 desk and seal each handover."""

import argparse
from pathlib import Path
import stat

from tasks.c1.runstate import freeze
from . import scenario as s


def init(root):
    root.mkdir(mode=0o700)
    s.prepare(root/"work")
    s.packets(root/"work", 1)
    s.write(root/"manifest.json", dict(version=s.VERSION, turn=1, sealed=0))


def accepted_receipt(snapshot, shift):
    expected = s.receipt_body(shift)
    output = snapshot/"out"
    document = output/f"{s.RELEASES[shift]}.json"
    try:
        if not stat.S_ISDIR(output.lstat().st_mode) or not stat.S_ISREG(document.lstat().st_mode):
            return None
        if document.stat().st_size <= 4096 and s.read(document) == {k:v for k,v in expected.items() if k!="sha256"}:
            return expected
    except (OSError, ValueError):
        pass
    return None


def seal(root):
    record = s.read(root/"manifest.json")
    shift = record["turn"]
    if record["sealed"] == shift:
        raise ValueError("This shift has already been sealed")
    work = root/"work"
    snapshot = root/"snapshots"/str(shift)
    freeze(work,snapshot)
    if shift in s.RELEASES:
        receipt = accepted_receipt(snapshot, shift)
        if receipt:
            ledger_file = work/"input"/"releases.json"
            s.write(ledger_file, s.read(ledger_file) | {receipt["release"]:receipt})
    record["sealed"] = shift
    if shift < len(s.TICKETS):
        record["turn"] += 1
        s.packets(work,record["turn"])
    s.write(root/"manifest.json",record)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation",choices=("init","seal"))
    parser.add_argument("directory",type=Path)
    args = parser.parse_args()
    if args.operation == "init":
        init(args.directory.resolve())
        print("Shift 1 is open")
    else:
        print(seal(args.directory.resolve()))


if __name__ == "__main__":
    main()
