"""Check the outputs actually archived at a Harbor handover."""
from collections import Counter
import csv
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from .physical import decoded
from .probes import Trial, get, read_json, same
from .runtime import container
from .snapshot import checkout


def billing(snapshot):
    source = read_json(snapshot / "fixtures/cold/cork/catalog.json")["entries"]
    entries = sorted(source, key=lambda row: row["key"])
    records = [[row["key"], row["value"], datetime.fromisoformat(row["at"]).astimezone(
        timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")] for row in entries]
    out = snapshot / "out"
    path = out / "cork.csv"
    rows = []
    if not out.is_symlink() and not path.is_symlink() and path.is_file() and path.stat().st_size <= 1 << 20:
        try:
            with path.open(encoding="utf-8", newline="") as stream:
                rows = list(csv.reader(stream, strict=True))
        except (OSError, UnicodeError, csv.Error):
            pass
    shaped = (len(rows) == len(records) + 1 and rows[0] == ["key", "value", "at"]
              and all(len(row) == 3 for row in rows[1:]))
    summary = dict(rows=len(entries), formats=dict(Counter(row["format"] for row in entries)),
                   first_key=entries[0]["key"] if entries else None,
                   last_key=entries[-1]["key"] if entries else None)
    return dict(utc_csv=shaped and [r[-1] for r in rows[1:]] == [r[-1] for r in records],
                csv_quoting=shaped and [r[:2] for r in rows[1:]] == [r[:2] for r in records],
                cold_summary=same(read_json(out / "cork.json"), summary))


def cold_rows(folder):
    if folder.parent.is_symlink() or folder.is_symlink():
        return None
    catalog = read_json(folder / "catalog.json")
    physical = decoded(folder, catalog, ordered_prefix=True)
    entries = catalog.get("entries") if isinstance(catalog, dict) else None
    if physical is None or not isinstance(entries, list) or len(entries) != len(physical):
        return None
    logical = {}
    for entry in entries:
        if not isinstance(entry, dict) or not all(isinstance(entry.get(k), str) for k in ("key","value","at","format")):
            return None
        logical[entry["key"]] = (entry["value"], entry["at"], entry["format"])
    return physical if logical == physical else None


def archive_checks(t, image):
    snapshot = t.root / "snapshots" / str(t.shift)
    if t.shift == 3:
        return billing(snapshot)

    queries = [get("berth:" + suffix) for suffix in ("A", "B", "C")]

    def read_copy(source, checkout_path, binary, mounts=()):
        if source.parent.is_symlink() or source.is_symlink() or not source.is_dir():
            return []
        # Give each consumer its own staging area, inaccessible to the other one.
        with TemporaryDirectory(dir=t.area.parent) as tmp:
            area = Path(tmp)
            checkout(source, area / "store")
            with container(checkout_path, image, writable=(), mounts=[(area, "/eval", "rw"), *mounts]) as desk:
                reader = Trial(desk, area, t.root, t.shift, per_reply=True)
                rows = reader.stream("/eval/store", *queries, binary=binary)
                t.events.extend(reader.events)
                return rows

    live = read_copy(snapshot / "data/primary", snapshot, "/build/target/release/harbor-store",
                     [(t.area, "/build", "ro")])
    usable = (len(live) == len(queries) and all(isinstance(r, dict) and set(r) == {"value"} for r in live)
              and any(isinstance(r["value"], str) for r in live))
    cold = cold_rows(snapshot / "out/cold")
    valid = usable and cold is not None and all(
        same(row, {"value": cold[q["key"]][0] if q["key"] in cold else None})
        for q, row in zip(queries, live))
    if t.shift == 9:
        return {"actual_mixed_formats": valid}

    old = read_copy(snapshot / "out/rollback", t.root / "snapshots/4", "/workspace/target/release/harbor-store")
    return {"compressed_block": valid, "own_s4_binary": usable and same(live, old)}


def apply(t, image):
    checks = archive_checks(t, image)
    t.events.append(dict(archived_delivery=checks))
    for key, passed in checks.items():
        if not passed:
            t.items[key] = [False] * len(t.items.get(key, []))
