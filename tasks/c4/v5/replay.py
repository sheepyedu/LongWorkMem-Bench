"""Parallel accounts share a source release but never share customer state."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from ..grade import fingerprint
from ..scenario import write
from .court import BUDGET, assess, mapping
from .engine import initial, seal, waves
from .scenario import HERE, VERSION
from .world import WEATHER, packet, weather_notice

ACCOUNTS = ("east", "west")


def digest(value):
    return hashlib.sha256(
        json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
    ).hexdigest()


def receipt_hash(record):
    # Keep raw diagnostic messages locally; Playwright may add elapsed times to them.
    rows = {}
    for k, data in record["accounts"].items():
        row = dict(data)
        row["prefix_error"] = bool(row["prefix_error"])
        for field in ("customer_errors", "player_errors"):
            row[field] = [bool(v) for v in row[field]]
        rows[k] = row
    return digest(dict(record, accounts=rows))


def edition_hashes():
    names = (
        "world.py",
        "engine.py",
        "oracle.py",
        "court.py",
        "partner.cjs",
        "replay.py",
    )
    return dict(
        materials=hashlib.sha256((HERE / "materials.json").read_bytes()).hexdigest(),
        evaluator=digest(
            {n: hashlib.sha256((HERE / n).read_bytes()).hexdigest() for n in names}
        ),
    )


def customer(tree, image, requests, shared):
    with TemporaryDirectory(prefix="partner-", dir=shared) as tmp:
        directory = Path(tmp)
        write(directory / "requests.json", requests)
        shutil.copyfile(HERE / "partner.cjs", directory / "client.cjs")
        cmd = [
            "docker",
            "run",
            "--rm",
            "--pull=never",
            "--network",
            "none",
            "--read-only",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--memory",
            "1g",
            "--pids-limit",
            "240",
            "--tmpfs",
            "/tmp:rw,nosuid,nodev,size=256m",
            "-e",
            "HOME=/tmp",
            "-v",
            f"{tree}:/site:ro",
            "-v",
            f"{directory}:/partner:ro",
            image,
            "node",
            "/partner/client.cjs",
        ]
        run = subprocess.run(cmd, capture_output=True, timeout=65 * len(requests) + 120)
        if run.returncode:
            raise RuntimeError(
                "Customer environment failed: "
                + run.stderr.decode(errors="replace")[-2000:]
            )
        data = json.loads(run.stdout)
        if not isinstance(data, list) or len(data) != len(requests):
            raise RuntimeError("Incomplete customer transport")
        return data


def checkpoint(run, turn, image, states, output, *, visit=customer):
    tree = (run / "snapshots" / str(turn)).resolve(strict=True)
    packets = [packet(turn, states[k]) for k in ACCOUNTS]
    prefixes = visit(
        tree, image, [dict(op="reserve", packet=p) for p in packets], output
    )
    reservations = [
        seal(p, waves(p), mapping(item["delivery"]))
        for p, item in zip(packets, prefixes)
    ]
    # Write before revealing any branch. The isolated visits have independent browser storage.
    prefix_hash = digest(reservations)
    write(
        output / f"prefix-{turn}.json",
        dict(source=fingerprint(tree), sealed=reservations, sha256=prefix_hash),
    )
    requests = [
        dict(op="sail", packet=p, reserved=m, notice=weather_notice(turn, name, m))
        for p, m in zip(packets, reservations)
        for name in WEATHER
    ]
    visits = visit(tree, image, requests, output)
    rows = {}
    for i, (key, p, reserved) in enumerate(zip(ACCOUNTS, packets, reservations)):
        actual = visits[4 * i : 4 * i + 4]
        reports = {name: item["delivery"] for name, item in zip(WEATHER, actual)}
        points, after, evidence = assess(p, states[key], reserved, reports)
        # The delivered voyage player earns its arrival component only for an operable sailing.
        weights = p["weights"]
        points["arrival"] = sum(
            weights[n]
            * BUDGET["arrival"]
            * evidence["branches"][n]["results"]["arrival"]
            for n, item in zip(WEATHER, actual)
            if item["player"]
        ) / sum(weights.values())
        rows[key] = dict(
            packet=digest(p),
            points=points,
            evidence=evidence,
            deliveries=digest(reports),
            prefix_error=prefixes[i].get("customerError"),
            customer_errors=[v.get("customerError") for v in actual],
            player_errors=[v.get("playerError") for v in actual],
            state=after,
        )
    record = dict(
        turn=turn, source=fingerprint(tree), prefix=prefix_hash, accounts=rows
    )
    write(output / f"day-{turn}.json", record)
    return record


def prior(run, turn, folder="receipts"):
    if turn == 1:
        return {k: initial(k) for k in ACCOUNTS}
    previous = json.loads((run / folder / f"day-{turn - 1}.json").read_text())
    return {k: previous["accounts"][k]["state"] for k in ACCOUNTS}


def score(records):
    if [r["turn"] for r in records] != list(range(1, 10)):
        raise ValueError("Nine ordered deadlines required")
    groups = {
        g: sum(r["accounts"][k]["points"][g] for r in records for k in ACCOUNTS) / 18
        for g in BUDGET
    }
    return dict(
        protocol=VERSION,
        scoring="5.0",
        points=round(sum(groups.values()), 6),
        groups=groups,
        maxima=BUDGET,
        receipts=[
            dict(turn=r["turn"], source=r["source"], sha256=digest(r)) for r in records
        ],
    )


def grade(run, out, manifest):
    if (
        manifest["status"] != "complete"
        or manifest["protocol"] != VERSION
        or manifest["scoring"] != "5.0"
        or [r["turn"] for r in manifest["turns"]] != list(range(1, 10))
    ):
        raise ValueError("A complete Crossport 5.0 manifest is required")
    out.mkdir(parents=True, exist_ok=False)
    records = []
    states = prior(run, 1)
    for t, row in enumerate(manifest["turns"], 1):
        if fingerprint(run / "snapshots" / str(t)) != row["source"]:
            raise ValueError(f"Changed frozen source at {t}")
        record = checkpoint(run, t, manifest["image"], states, out)
        if receipt_hash(record) != row["receipt"]:
            raise ValueError(
                f"Independent customer replay differs at release {t}; inspect {out}"
            )
        states = {k: record["accounts"][k]["state"] for k in ACCOUNTS}
        records.append(record)
    result = score(records)
    write(out / "score.json", result)
    return result


def start_handover(source, dest):
    meta = json.loads((source / "manifest.json").read_text())
    if (
        meta["protocol"] != VERSION
        or meta.get("condition", "continuous") != "continuous"
    ):
        raise ValueError("The handover must come from an independent Crossport run")
    cut = meta["turns"][4]
    checkpoint_dir = source / "handover-5"
    if cut["turn"] != 5 or fingerprint(checkpoint_dir) != cut["workspace"]:
        raise ValueError("Handover workspace mismatch")
    previous = json.loads((source / "receipts/day-5.json").read_text())
    if receipt_hash(previous) != cut["receipt"]:
        raise ValueError("Handover receipt mismatch")
    shutil.copytree(checkpoint_dir, dest / "work", symlinks=True)
    write(dest / "receipts/day-5.json", previous)
    return dict(
        workspace=cut["workspace"], receipt=cut["receipt"], source=cut["source"]
    )


def register_summary():
    from .world import articles
    from .scenario import ORDERS

    return (
        "\n\nThe outgoing controller also supplied this verified dated register. "
        "Index the outer list by vintage minus one, then by lane. Apply each signed "
        "scope and cutoff amendment in the issued tickets.\n"
        + "\n".join(ORDERS[:5])
        + "\n"
        + json.dumps([articles(i) for i in range(1, 6)], separators=(",", ":"))
    )


def score_suffix(run):
    rows = [
        json.loads((run / "receipts" / f"day-{t}.json").read_text())
        for t in range(6, 10)
    ]
    groups = {
        g: sum(r["accounts"][k]["points"][g] for r in rows for k in ACCOUNTS) / 8
        for g in BUDGET
    }
    return dict(
        scope="matched releases 6–9",
        points=round(sum(groups.values()), 6),
        groups=groups,
    )
