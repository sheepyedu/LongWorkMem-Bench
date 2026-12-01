"""Review each physical voyage on the submitted player from the sealed customer history."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from ..grade import fingerprint
from ..scenario import write
from ..v5 import court, engine, replay, world

HERE = Path(__file__).resolve().parent
VERSION = "5.1"


def verifier_hash():
    files = [HERE / "players.cjs", HERE / "review.py"]
    return replay.digest(
        [
            replay.edition_hashes()["evaluator"],
            *(hashlib.sha256(f.read_bytes()).hexdigest() for f in files),
        ]
    )


def customer(tree, image, requests, shared):
    with TemporaryDirectory(prefix="voyages-", dir=shared) as tmp:
        driver = Path(tmp)
        write(driver / "requests.json", requests)
        shutil.copy2(HERE / "players.cjs", driver / "client.cjs")
        proc = subprocess.run(
            [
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
            ],
            capture_output=True,
            timeout=180 + sum(65 + 2 * len(r["targets"]) for r in requests),
        )
        if proc.returncode:
            raise RuntimeError(
                "Player review transport failed: "
                + proc.stderr.decode(errors="replace")[-1000:]
            )
        rows = json.loads(proc.stdout)
        if not isinstance(rows, list) or len(rows) != len(requests):
            raise ValueError("Incomplete player review")
        return rows


def prepare(payload, observed):
    p = payload["packet"]
    actual = court.mapping(observed["delivery"])
    reported = court.mapping(actual.get("arrivals"))
    choices = court.mapping(actual.get("choices"))
    admitted = {}
    targets = []
    for wave, group in engine.waves(p).items():
        outcome = engine.execute(
            p,
            group,
            payload["reserved"].get(wave, "none"),
            payload["notice"]["weather"],
            choices,
        )
        for trip in outcome.trips:
            fields = [trip.arrival + group[0]["base"], trip.tons, trip.fuel]
            admitted[trip.booking] = fields
            if court.exact(reported.get(trip.booking), fields):
                targets.append(dict(id=trip.booking, at=fields[0], port=group[0]["to"]))
    targets.sort(key=lambda target: target["id"])
    return dict(payload=payload, targets=targets), dict(
        admitted=len(admitted),
        misstated=len(admitted) - len(targets),
        extras=len(reported.keys() - admitted.keys()),
    )


def player_points(observed, checked, request, counts, branch):
    if bool(observed.get("customerError")) != checked["customerError"] or replay.digest(
        observed["delivery"]
    ) != replay.digest(checked["delivery"]):
        raise ValueError("Customer publication changed in independent player review")
    passed = set(checked["passed"])
    if len(passed) != len(checked["passed"]) or not passed <= {
        t["id"] for t in request["targets"]
    }:
        raise ValueError("Unexpected voyage in player's customer record")
    quality = court.fraction(branch["net"], branch["bound"])
    denominator = counts["admitted"] + counts["extras"]
    points = court.BUDGET["arrival"] * quality * len(passed) / max(1, denominator)
    return dict(
        **counts, eligible=len(request["targets"]), played=len(passed), points=points
    )


def grade(run, out, manifest):
    if (
        manifest["status"] != "complete"
        or manifest["scoring"] != "5.0"
        or [r["turn"] for r in manifest["turns"]] != list(range(1, 10))
    ):
        raise ValueError(
            "Review 5.1 requires a complete nine-cutoff 5.0 campaign with customer returns"
        )
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    totals = dict.fromkeys(court.BUDGET, 0.0)
    days = []
    for row in manifest["turns"]:
        t = row["turn"]
        tree = run / "snapshots" / str(t)
        record = json.loads((run / "receipts" / f"day-{t}.json").read_bytes())
        if (
            fingerprint(tree) != row["source"]
            or replay.receipt_hash(record) != row["receipt"]
        ):
            raise ValueError(f"Unverified original release {t}")
        raw = json.loads((run / "receipts" / f"customer-{t}.json").read_bytes())
        states = replay.prior(run, t)
        requests, counts, proofs = [], [], []
        for i, key in enumerate(replay.ACCOUNTS):
            data = record["accounts"][key]
            p = world.packet(t, states[key])
            m = engine.seal(
                p, engine.waves(p), court.mapping(raw["stage"][i]["delivery"])
            )
            if (
                replay.digest(p) != data["packet"]
                or m != data["evidence"]["reservations"]
            ):
                raise ValueError(f"Changed starting conditions at {t}/{key}")
            deliveries = {}
            for j, weather in enumerate(world.WEATHER):
                observation = raw["sail"][i * 4 + j]
                deliveries[weather] = observation["delivery"]
                payload = dict(
                    op="sail",
                    packet=p,
                    reserved=m,
                    notice=world.weather_notice(t, weather, m),
                )
                req, count = prepare(payload, observation)
                requests.append(req)
                counts.append(count)
                proofs.append(data["evidence"]["branches"][weather])
            if replay.digest(deliveries) != data["deliveries"]:
                raise ValueError(f"Changed original customer returns at {t}/{key}")
        checked = customer(tree, manifest["image"], requests, out)
        reviews = [
            player_points(*args)
            for args in zip(raw["sail"], checked, requests, counts, proofs, strict=True)
        ]
        scores = {}
        for i, key in enumerate(replay.ACCOUNTS):
            points = record["accounts"][key]["points"].copy()
            points["arrival"] = sum(
                world.WEIGHTS[j] * reviews[4 * i + j]["points"] for j in range(4)
            ) / sum(world.WEIGHTS)
            for g, v in points.items():
                totals[g] += v / 18
            scores[key] = dict(
                points=points,
                forecasts=dict(
                    zip(world.WEATHER, reviews[i * 4 : i * 4 + 4], strict=True)
                ),
            )
        closed = dict(
            turn=t,
            source=row["source"],
            original_receipt=row["receipt"],
            accounts=scores,
        )
        write(out / f"day-{t}.json", closed)
        days.append(dict(turn=t, sha256=replay.digest(closed), source=row["source"]))
    result = dict(
        protocol=manifest["protocol"],
        scoring=VERSION,
        original_scoring="5.0",
        points=round(sum(totals.values()), 6),
        groups=totals,
        maxima=court.BUDGET,
        evaluator=verifier_hash(),
        receipts=days,
    )
    write(out / "score.json", result)
    return result
