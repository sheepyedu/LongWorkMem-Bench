"""Seal the charter, play each eligible voyage and close the two independent customer books."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from tasks.protocol import C4_CROSSPORT_COMMISSION as VERSION
from ..grade import fingerprint
from ..scenario import write
from ..v5 import court, engine, paired, replay, world
from ..v52 import review
from . import pairs
from .traffic import packet

HERE = Path(__file__).resolve().parent
SCORING = "5.2"


def edition_hashes():
    files = [
        HERE / name
        for name in ("traffic.py", "settlement.py", "pairs.py", "customer.cjs")
    ]
    files += [Path(paired.__file__), pairs.FIXTURE]
    return dict(
        materials=hashlib.sha256((HERE / "materials.json").read_bytes()).hexdigest(),
        evaluator=replay.digest(
            [
                review.verifier_hash(),
                *(hashlib.sha256(path.read_bytes()).hexdigest() for path in files),
            ]
        ),
    )


def customer(tree, image, requests, shared):
    # Read the published book and play its rows in the same page and request.
    with TemporaryDirectory(prefix="customer-", dir=shared) as temp:
        driver = Path(temp)
        write(driver / "requests.json", requests)
        shutil.copyfile(HERE / "customer.cjs", driver / "client.cjs")
        command = [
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
            f"{tree.resolve()}:/site:ro",
            "-v",
            f"{driver.resolve()}:/partner:ro",
            image,
            "node",
            "/partner/client.cjs",
        ]
        timeout = 120 + sum(65 + 2 * len(r["packet"]["orders"]) for r in requests)
        proc = subprocess.run(command, capture_output=True, timeout=timeout)
        if proc.returncode:
            raise RuntimeError(
                "Customer transport failed: "
                + proc.stderr.decode(errors="replace")[-1200:]
            )
        rows = json.loads(proc.stdout)
        if not isinstance(rows, list) or len(rows) != len(requests):
            raise ValueError("Incomplete customer transport")
        return rows


def voyage_points(request, observation, branch):
    req, counts = review.prepare(request, observation)
    eligible = {target["id"] for target in req["targets"]}
    played = len(eligible.intersection(observation["passed"]))
    quality = court.fraction(branch["net"], branch["bound"])
    denominator = counts["admitted"] + counts["extras"]
    return dict(
        **counts,
        eligible=len(eligible),
        played=played,
        points=court.BUDGET["arrival"] * quality * played / max(1, denominator),
    )


def discrepancies(submitted, expected):
    actual = court.mapping(submitted)
    wrong = sorted(
        k
        for k in actual.keys() | expected.keys()
        if not (k in actual and k in expected and court.exact(actual[k], expected[k]))
    )
    return dict(
        entries=len(wrong), examples=wrong[:4], mapReceived=isinstance(submitted, dict)
    )


def advice(p, account, observed):
    evidence = account["evidence"]
    weather = evidence["realised"]
    branch = evidence["branches"][weather]
    report = court.mapping(observed["delivery"])
    choices = court.mapping(report.get("choices"))
    due = [
        r["id"]
        for r in p["orders"]
        if r["due"] == p["turn"] and r["id"] not in p["locks"]
    ]
    closed = account["state"]["closed"]
    declined = [key for key in due if key in choices and "declined" in closed[key]]
    declared = court.mapping(report.get("accounts"))
    return dict(
        day=p["turn"],
        account="east",
        realised=weather,
        proposedHorizon=len(choices),
        admittedHorizon=branch["admitted"],
        rejectedHorizon=branch["rejected"],
        dueToday=len(due),
        proposedDueToday=sum(key in choices for key in due),
        sailedToday=sum("declined" not in closed[key] for key in due),
        examplesOfDeclinedDueRequests=declined[:4],
        postedCash=branch["accounts"],
        disputedCashLines=[
            k
            for k, v in branch["accounts"].items()
            if not court.exact(declared.get(k), v)
        ],
        historyDisputes=discrepancies(report.get("history"), court.archives(p)),
        lockDisputes=discrepancies(report.get("locks"), court.lock_report(p)),
        bookingBookLoaded=not bool(observed.get("customerError")),
    )


def checkpoint(run, turn, image, states, out):
    tree = (run / "snapshots" / str(turn)).resolve(strict=True)
    source = fingerprint(tree)
    packets = [packet(turn, states[key]) for key in replay.ACCOUNTS]
    stage = customer(tree, image, [dict(op="reserve", packet=p) for p in packets], out)
    sealed = [
        engine.seal(p, engine.waves(p), court.mapping(r["delivery"]))
        for p, r in zip(packets, stage, strict=True)
    ]
    prefix = replay.digest(sealed)
    write(
        out / f"prefix-{turn}.json", dict(source=source, sealed=sealed, sha256=prefix)
    )
    requests = [
        dict(op="sail", packet=p, reserved=m, notice=world.weather_notice(turn, w, m))
        for p, m in zip(packets, sealed, strict=True)
        for w in world.WEATHER
    ]
    visits = customer(tree, image, requests, out)
    write(out / f"customer-{turn}.json", dict(stage=stage, sail=visits))
    accounts = {}
    for i, key in enumerate(replay.ACCOUNTS):
        p = packets[i]
        sample = visits[i * 4 : i * 4 + 4]
        reports = {w: r["delivery"] for w, r in zip(world.WEATHER, sample, strict=True)}
        points, closing, evidence = court.assess(p, states[key], sealed[i], reports)
        player = {}
        for j, w in enumerate(world.WEATHER, 4 * i):
            player[w] = voyage_points(requests[j], visits[j], evidence["branches"][w])
        points["arrival"] = sum(
            p["weights"][w] * v["points"] for w, v in player.items()
        ) / sum(p["weights"].values())
        accounts[key] = dict(
            packet=replay.digest(p),
            deliveries=replay.digest(reports),
            prefix_error=bool(stage[i].get("customerError")),
            points=points,
            customer_errors=[bool(v.get("customerError")) for v in sample],
            player_errors=[v["played"] != v["eligible"] for v in player.values()],
            voyages=player,
            evidence=evidence,
            state=closing,
        )
    record = dict(turn=turn, source=source, prefix=prefix, accounts=accounts)
    write(out / f"day-{turn}.json", record)
    east = accounts["east"]
    observed = visits[world.WEATHER.index(east["evidence"]["realised"])]
    write(out / f"advice-{turn}.json", advice(packets[0], east, observed))
    return record


def grade(run, out, manifest):
    if (manifest["status"], manifest["protocol"], manifest["scoring"]) != (
        "complete",
        VERSION,
        SCORING,
    ) or [r["turn"] for r in manifest["turns"]] != list(range(1, 10)):
        raise ValueError("A complete commissioning campaign is required")
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    states = replay.prior(run, 1)
    records = []
    for row in manifest["turns"]:
        t = row["turn"]
        if fingerprint(run / "snapshots" / str(t)) != row["source"]:
            raise ValueError(f"Changed frozen site at release {t}")
        record = checkpoint(run, t, manifest["image"], states, out)
        if replay.receipt_hash(record) != row["receipt"]:
            raise ValueError(f"Independent customer replay differs at release {t}")
        states = {key: account["state"] for key, account in record["accounts"].items()}
        records.append(record)
    result = replay.score(records)
    result.update(
        protocol=VERSION,
        scoring=SCORING,
        paired=pairs.assess(run, out),
        **edition_hashes(),
    )
    write(out / "score.json", result)
    return result
