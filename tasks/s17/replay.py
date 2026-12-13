"""Verify a tool journal by replaying every observed call on a fresh referee."""

import gzip
from pathlib import Path
import json

from .desk import Desk
from .protocol import TOOLS_EDITION
from .scenario import PUBLIC_SEED, digest, wire


def read_rows(path):
    path = Path(path)
    open_rows = gzip.open if path.suffix == ".gz" else open
    with open_rows(path, "rt", encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            try:
                row = json.loads(line)
            except (UnicodeError, ValueError) as exc:
                raise ValueError(f"Invalid journal JSON at line {number}") from exc
            if type(row) is not dict:
                raise ValueError(f"Invalid journal object at line {number}")
            yield row


def replay(path, *, seed=PUBLIC_SEED, variant="standard", vault=None):
    desk = Desk(seed, variant=variant, vault=vault)
    try:
        for number, row in enumerate(read_rows(path), 1):
            if number == 1:
                if "tools_edition" not in row:
                    desk.game.rail.legacy_access = True
                elif row["tools_edition"] != TOOLS_EDITION:
                    raise ValueError("Unsupported MetroFlow tool edition")
            body = {key: value for key, value in row.items() if key != "sha256"}
            if (row.get("row") != number or row.get("previous_sha256") != desk.head or
                    digest(wire(body)) != row.get("sha256")):
                raise ValueError(f"Journal hash chain mismatch at line {number}")
            if row.get("entry") == "open":
                packet = desk.open()
                if digest(wire(packet)) != row["packet_sha256"]:
                    raise ValueError(f"Window packet mismatch at line {number}")
            elif row.get("entry") == "call":
                result = desk.call(row["tool"], row["arguments"], window=row["bound_window"])
                if result != row["result"]:
                    raise ValueError(f"Tool receipt differs at line {number}")
            else:
                raise ValueError(f"Unknown journal entry at line {number}")
            if desk.head != row["sha256"]:
                raise ValueError(f"Referee regenerated a different chain at line {number}")
    except BaseException:
        desk.vault.close()
        raise
    return desk
