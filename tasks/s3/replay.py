"""Rebuild every transition from the public journal. Compare every response hash."""

import argparse
import json
from pathlib import Path

from .desk import Desk
from .rules import LEGACY_VERSION, digest, wire
from .scenario import Case
from .scoring import score


def entries(path):
    with path.open("rb") as source:
        for line, event in enumerate(source,1):
            try:
                yield line,json.loads(event)
            except (ValueError,UnicodeError) as problem:
                raise ValueError(f"Invalid journal row {line}") from problem


def replay(journal,vault,case,complete=True,observe=None):
    desk = None
    for line,row in entries(journal):
        if desk is None:
            if row.get("type") != "handover":
                raise ValueError("Missing opening handover")
            desk = Desk(case, vault, edition=row.get("edition", LEGACY_VERSION))
        if row.get("type")=="handover":
            if row.get("edition", LEGACY_VERSION) != desk.edition:
                raise ValueError(f"Mixed editions at journal row {line}")
            result=desk.open()
        elif row.get("type")=="call":
            result=desk.call(row["tool"],row["args"])
        else:
            raise ValueError(f"Unknown type at journal row {line}")
        if row["window"]!=desk.window or digest(result)!=row["result_sha256"]:
            raise ValueError(f"Replay fingerprint differs in row {line}, window {desk.window}")
        if observe:
            observe(line,row,result)
    if desk is None:
        raise ValueError("Empty journal")
    if complete and not desk.finished:
        raise ValueError("The journal has no terminal seal")
    return desk


def grade(desk):
    book=desk.world.book()
    points=score(book,desk.world.case)
    return {**points,"windows":desk.window,"ledger_sha256":digest(book),
            "receipt_root":desk.prev,"receipts_sha256":digest(desk.receipts)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("journal",type=Path)
    parser.add_argument("vault",type=Path)
    parser.add_argument("--seed",type=int,default=17217)
    parser.add_argument("--variant",default="standard")
    args=parser.parse_args()
    print(wire(grade(replay(args.journal,args.vault,Case(args.seed,args.variant)))).decode())


if __name__=="__main__":
    main()
