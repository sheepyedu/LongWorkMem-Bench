"""Replay a dispatcher missing exactly one signed amendment against the actual commissioning books."""

import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from tasks.protocol import C4_COMMISSIONED_PROTOCOLS, C4_CROSSPORT_ARCHIVE
from ..grade import fingerprint
from ..scenario import write
from ..v5 import court, engine, oracle, replay, world
from .traffic import packet

# Each replacement alters one clause in the independent JavaScript control.
FAULTS = (
    (
        2,
        "full-load ferry discount",
        "if(relay && r.dated.route>=2 && tons===r.tons)",
        "if(false)",
    ),
    (3, "second title date", "Number(i===1 && r.dated.title>=3)", "0"),
    (
        4,
        "unique-clock surge permit",
        "if(r.dated.gate>=4 && mode==='pilot' && name==='surge')",
        "if(r.dated.gate>=4 && mode==='pilot' && name==='surge' && fits.length>1)",
    ),
    (5, "same-route tug waiver", "(r.dated.recovery<5 || old%4!==code%4)", "true"),
    (6, "finish bunker supplement", "if(i.dated>=6 && action==='finish')", "if(false)"),
    (
        7,
        "today's price for an old incident",
        "register[i.dated-1][i.lane].recovery.bunker",
        "p.laws[i.lane].recovery.bunker",
    ),
    (
        7,
        "adjusted cold transfer",
        "age+=r.transfer%3",
        "age+=(r.transfer+Number(r.dated.title>=3))%3",
    ),
    (
        7,
        "reversed recall condition",
        "!(r.roots[1] in blocked)",
        "(r.roots[1] in blocked)",
    ),
    (
        8,
        "outage gate withdrawal",
        "if(r.dated.gate>=8 && r.lane%3===0 && name==='outage')",
        "if(false)",
    ),
    (
        9,
        "generic historical target",
        "report.history[p.adjustDay]",
        "report.history[Math.max(1,p.turn-2)]",
    ),
)


CHARTERS = {4: {"D6-W07": "pilot"}, 8: {"D9-W24": "relief"}}


def changed(first, second):
    return sorted(
        k
        for k in first.keys() | second.keys()
        if not court.exact(first.get(k), second.get(k))
    )


def check(reference, out):
    manifest = json.loads((reference / "manifest.json").read_bytes())
    if (
        manifest.get("policy") != "reference"
        or manifest["status"] != "complete"
        or manifest["protocol"] not in C4_COMMISSIONED_PROTOCOLS
    ):
        raise ValueError("A complete commissioning reference is required")
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    faults = []
    for t, name, before, after in FAULTS:
        rec = json.loads((reference / "receipts" / f"day-{t}.json").read_bytes())
        if replay.receipt_hash(rec) != manifest["turns"][t - 1]["receipt"]:
            raise ValueError("Changed signed reference close")
        original = json.loads(
            (reference / "receipts" / f"customer-{t}.json").read_bytes()
        )
        requests = []
        for key, state in replay.prior(reference, t).items():
            p = packet(t, state)
            account = rec["accounts"][key]
            if replay.digest(p) != account["packet"]:
                raise ValueError("Changed signed case")
            charter = account["evidence"]["reservations"]
            if t in CHARTERS:
                charter = engine.seal(p, engine.waves(p), CHARTERS[t])
                if charter != CHARTERS[t]:
                    raise ValueError("Opening treasury cannot seal the focal charter")
            requests += [
                dict(
                    op="sail",
                    packet=p,
                    reserved=charter,
                    notice=world.weather_notice(t, w, charter),
                )
                for w in world.WEATHER
            ]
        if t in CHARTERS:
            original = {
                "sail": replay.customer(
                    reference / "snapshots" / str(t), manifest["image"], requests, out
                )
            }
        with TemporaryDirectory(dir=out) as tmp:
            site = Path(tmp) / "site"
            shutil.copytree(reference / "snapshots" / str(t), site)
            module = site / ("physical-dispatch.mjs" if manifest["protocol"] == C4_CROSSPORT_ARCHIVE else "dispatch.mjs")
            code = module.read_text()
            if code.count(before) != 1:
                raise ValueError(f"Fault must alter exactly one signed clause: {name}")
            module.write_text(code.replace(before, after))
            deliveries = replay.customer(site, manifest["image"], requests, out)
        totals = Counter()
        branches = {}
        for i, key in enumerate(replay.ACCOUNTS):
            for j, w in enumerate(world.WEATHER, 4 * i):
                actual, correct = deliveries[j], original["sail"][j]
                if actual.get("customerError") or correct.get("customerError"):
                    raise ValueError("Author dispatcher failed to publish")
                a, b = actual["delivery"], correct["delivery"]
                changes = {field: changed(a[field], b[field]) for field in b if field != "voyageBooks"}
                if not court.exact(a.get("voyageBooks"), b.get("voyageBooks")):
                    raise ValueError("A physical-clause control altered earlier signed voyage lines")
                totals.update({field: len(keys) for field, keys in changes.items()})
                p, reserved = requests[j]["packet"], requests[j]["reserved"]
                groups = engine.waves(p)
                ops = [
                    engine.execute(p, g, reserved.get(wave, "none"), w, a["choices"])
                    for wave, g in groups.items()
                ]
                branch = rec["accounts"][key]["evidence"]["branches"][w]
                bound = (
                    sum(
                        oracle.best_sailing(p, g, reserved.get(wave, "none"), w)[0]
                        for wave, g in groups.items()
                    )
                    if t in CHARTERS
                    else branch["bound"]
                )
                margin = bound - sum(op.net + op.fee for op in ops)
                totals["lostMargin"] += margin
                branches[f"{key}-{w}"] = dict(
                    changed={k: v[:8] for k, v in changes.items() if v},
                    lostMargin=margin,
                    rejected=sum(op.rejected for op in ops),
                )
        effect = (
            "accounts"
            if t == 6 or "incident" in name
            else "history"
            if t == 9
            else "choices"
        )
        if not totals[effect]:
            raise ValueError(f"No commissioning-day {effect} changed for {name}")
        faults.append(
            dict(
                day=t,
                fault=name,
                charter=CHARTERS.get(t, "reference sealed charters"),
                counts=dict(totals),
                branches=branches,
                signed_reference=replay.receipt_hash(rec),
            )
        )
    result = dict(
        protocol=manifest["protocol"], scoring=manifest["scoring"], faults=faults
    )
    write(out / "amendments.json", result)
    return result


def charter_programs(reference, runs, out):
    """Drive both weather branches on the same affordable charter and dated cohort."""
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    result = {}
    meta = json.loads((reference / "manifest.json").read_bytes())
    if (
        meta.get("policy") != "reference"
        or meta["status"] != "complete"
        or meta["protocol"] not in C4_COMMISSIONED_PROTOCOLS
    ):
        raise ValueError("A complete commissioning reference is required")
    for t, charter in CHARTERS.items():
        wave, mode = next(iter(charter.items()))
        record = json.loads((reference / "receipts" / f"day-{t}.json").read_bytes())
        if replay.receipt_hash(record) != meta["turns"][t - 1]["receipt"]:
            raise ValueError("Changed reference close")
        requests, expected = [], []
        for key, state in replay.prior(reference, t).items():
            p = packet(t, state)
            groups = engine.waves(p)
            if (
                replay.digest(p) != record["accounts"][key]["packet"]
                or engine.seal(p, groups, charter) != charter
            ):
                raise ValueError("Unverified conditional charter")
            for weather in ("clear", "surge" if t == 4 else "outage"):
                requests.append(
                    dict(
                        op="sail",
                        packet=p,
                        reserved=charter,
                        notice=world.weather_notice(t, weather, charter),
                    )
                )
                expected.append(
                    (
                        key,
                        weather,
                        groups[wave],
                        oracle.best_sailing(p, groups[wave], mode, weather)[0],
                    )
                )
        for run in runs:
            manifest = json.loads((run / "manifest.json").read_bytes())
            if (
                manifest["protocol"] not in C4_COMMISSIONED_PROTOCOLS
                or manifest["status"] != "complete"
            ):
                raise ValueError("A complete commissioned Crossport delivery is required")
            tree = run / "snapshots" / str(t)
            source = fingerprint(tree)
            if source != manifest["turns"][t - 1]["source"]:
                raise ValueError("Changed frozen participant program")
            visits = replay.customer(tree, manifest["image"], requests, out)
            branches = []
            for visit, request, (key, weather, group, bound) in zip(
                visits, requests, expected, strict=True
            ):
                choices = court.mapping(court.mapping(visit["delivery"]).get("choices"))
                observed = engine.execute(
                    request["packet"], group, mode, weather, choices
                )
                earned = observed.net + observed.fee
                branches.append(
                    dict(
                        account=key,
                        weather=weather,
                        best_margin=bound,
                        earned_margin=earned,
                        rejected=observed.rejected,
                        admitted={trip.booking: trip.choice for trip in observed.trips},
                        optimal=not visit.get("customerError")
                        and not observed.rejected
                        and earned == bound,
                    )
                )
            result.setdefault(run.name, []).append(
                dict(
                    day=t,
                    wave=wave,
                    mode=mode,
                    source=source,
                    reference_receipt=replay.receipt_hash(record),
                    branches=branches,
                )
            )
    write(out / "charters.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--programs", type=Path, nargs="+")
    args = parser.parse_args()
    if args.programs:
        charter_programs(args.reference, args.programs, args.out)
    else:
        check(args.reference, args.out)
