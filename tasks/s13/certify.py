"""Verify the sealed private market, legal 100-point replay, model surface and frozen control receipts."""

import argparse
import gzip
import json
from pathlib import Path
import subprocess
from .assessment import assess
from .blindness import inspect
from .desk import Desk
from .feasibility import witness
from .native_preflight import inspect as native_probe
from .native_run import quarterly_contract, Seat, digest, write, grading_code
from .validate import audit
from .vault import View


def certify(root):
    vault = root / "market_vault.sqlite"
    calendar = root / "catalysts.json"
    checks = audit(vault)
    write(root / "data-checks.json", checks)
    if not checks["structural_pass"]:
        raise ValueError(checks["issues"])
    images = {
        k: subprocess.check_output(
            ["docker", "image", "inspect", "-f", "{{.Id}}", v], text=True
        ).strip()
        for k, v in {
            "desk": "longworkmem-s13:desk-release",
            "native": "longworkmem-s13:codex-0.172.0",
            "relay": "longworkmem-s13:provider-relay",
        }.items()
    }
    native = native_probe(images["native"], images["relay"])
    write(root / "native-preflight.json", native)
    blind = inspect(vault, root / "native-preflight.json")
    write(root / "blindness-audit.json", blind)
    if not blind["passed"]:
        raise ValueError(blind["issues"])
    calibration = json.loads((root / "calibration/calibration.json").read_text())
    if (
        not calibration["passed"]
        or calibration["vault_sha256"] != digest(vault)
        or calibration["anchors"]["alpha"] != 0.10
    ):
        raise ValueError("Calibration does not match the frozen release")
    available = set()
    db = View.open(vault, 0).db
    for (key,) in db.execute("SELECT source_ref FROM docs"):
        available.add(key)
    reserves = json.loads((root / "reserves.json").read_text())
    missing = {
        k: sorted(set(v) - available) for k, v in reserves.items() if set(v) - available
    }
    if missing:
        raise ValueError("Missing reserved evidence: " + str(missing))
    events = json.loads((root / "event-registry.json").read_text())
    ctx = Desk(db, json.loads(calendar.read_text()))
    if any(e["evidence_id"] not in available for e in events if e["kind"] == "macro"):
        raise ValueError("Missing W01 debt evidence")
    book = witness(ctx, events)
    s = assess(vault, root, book, calibration["anchors"])
    if s["score"] != 100:
        raise ValueError("Full-score witness failed: " + str(s["items"]))
    journal = [
        dict(window=args["window"], orders=args["orders"])
        for _, tool, args, _ in ctx.journal
        if tool == "portfolio_and_trade"
    ]
    with Seat(images["desk"], vault, calendar) as seat:
        for row in journal:
            w = row["window"]
            panel = seat.request(dict(command="open", window=w))
            if panel.get("window") != w:
                raise ValueError("Docker window handshake failed")
            response = seat.request(
                dict(
                    command="tool",
                    tool="portfolio_and_trade",
                    args=dict(op="submit_orders", window=w, orders=row["orders"]),
                )
            )
            if response.get("filed") != w:
                raise ValueError("Docker oracle batch rejected")
        ledger = seat.request(dict(command="settlement"))
    if ledger["daily"] != book.daily or ledger["ledger"] != book.ledger:
        raise ValueError("Docker and host settlements differ")
    with gzip.open(root / "feasibility-replay.json.gz", "wt") as out:
        json.dump({"actions": journal, **ledger}, out, separators=(",", ":"))
    write(
        root / "feasibility.json",
        {
            **s,
            "actor": "host hindsight witness",
            "external_requests": 0,
            "windows": len(journal),
            "artifact_sha256": digest(root / "feasibility-replay.json.gz"),
            "docker_settlement_identical": True,
        },
    )
    paths = (
        "market_vault.sqlite",
        "event-registry.json",
        "catalysts.json",
        "reserves.json",
        "calibration/calibration.json",
        "native-preflight.json",
        "feasibility.json",
        "blindness-audit.json",
    )
    receipt = {
        "images": images,
        "grading_code": grading_code(),
        "quarterly_contract": quarterly_contract(root),
        "sha256": {f: digest(root / f) for f in paths},
        "passed": True,
    }
    write(root / "release-gates.json", receipt)
    db.close()
    return receipt


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    print(certify(p.parse_args().root)["passed"])
