"""Exercise the real deployed browser on equivalent JSON and single-field errors."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil

from tasks.protocol import C4_COMMISSIONED_PROTOCOLS
from ..scenario import write
from ..v5 import court, engine, replay, world
from . import review, scenario as desk
from ..v5.oracle import certify
from ..v53 import scenario as commissioned

CASES = (
    "reference",
    "reordered",
    "pretty-json",
    "invalid-json",
    "module-throw",
    "metadata",
    "one-cash-string",
    "missing-cash",
    "bad-first",
    "bad-last",
    "extra-arrival",
    "booking-label",
    "always-delivered",
    "arrival-object",
    "wrong-map",
    "empty",
    "null",
)


def verify(cases):
    for case in ("reference", "metadata", "reordered", "pretty-json"):
        if (cases[case]["points"], cases[case]["reviewed_points"]) != (100, 100):
            raise ValueError(f"Equivalent publication lost credit in {case}")
    first, last = cases["bad-first"], cases["bad-last"]
    if (
        first["delivery_sha256"] != last["delivery_sha256"]
        or first["points"] >= last["points"]
        or first["reviewed_points"] != last["reviewed_points"]
    ):
        raise ValueError("Single wrong arrival lost its order-independent result")
    for case, points in {
        "booking-label": (92, 100),
        "always-delivered": (100, 92),
        "one-cash-string": (98.125, 98.125),
        "missing-cash": (98.125, 98.125),
        "wrong-map": (85, 85),
        "empty": (0, 0),
        "null": (0, 0),
        "arrival-object": (0, 0),
        "invalid-json": (0, 0),
        "module-throw": (0, 0),
    }.items():
        if (cases[case]["points"], cases[case]["reviewed_points"]) != points:
            raise ValueError(f"Unexpected grades in {case}")
    extra = cases["extra-arrival"]
    if extra["points"] != 100 or not 92 < extra["reviewed_points"] < 100:
        raise ValueError("A surplus arrival did not reduce the voyage fraction")
    for case, v in cases.items():
        expected = (
            4
            if case in ("null", "arrival-object", "invalid-json", "module-throw")
            else 0
        )
        if v["customer_errors"] != expected:
            raise ValueError(f"Unexpected publication status in {case}")


def verify_commissioned(cases):
    def points(name):
        return cases[name]["reviewed_points"]

    for name in ("reference", "reordered", "metadata", "pretty-json", "booking-label", "book-ledger-separate"):
        if points(name) != 100:
            raise ValueError(f"Equivalent publication lost credit in {name}")
    single = points("bad-first")
    if not 92 < single < 100 or cases["bad-first"]["delivery_sha256"] != cases["bad-last"]["delivery_sha256"]:
        raise ValueError("Expected equivalent single wrong arrival")
    for name in ("bad-last", "arrival-object", "arrival-null", "arrival-string",
                 "arrival-short", "arrival-string-field"):
        if points(name) != single:
            raise ValueError(f"Wrong partial credit in {name}")
    failures = {"null", "module-throw", "invalid-json"}
    expected = {"always-delivered": 92, "wrong-arrivals-map": 92, "wrong-map": 85,
                "missing-cash": 98.125, "one-cash-string": 98.125, "empty": 0, "book-ledger-inline": 92.5,
                **dict.fromkeys(failures, 0)}
    for name, score in expected.items():
        if points(name) != score:
            raise ValueError(f"Incorrect grading of {name}")
    if not (92 < points("two-bad-arrivals") < single and 92 < points("extra-arrival") < 100):
        raise ValueError("Missing and surplus bookings did not lose proportional credit")
    for name, result in cases.items():
        if result["customer_errors"] != (4 if name in failures else 0):
            raise ValueError(f"Incorrect delivery status in {name}")


def run(reference, out):
    manifest = json.loads((reference / "manifest.json").read_bytes())
    if manifest.get("policy") != "reference" or manifest["status"] != "complete":
        raise ValueError("A complete browser reference control is required")
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    from ..v53 import settlement
    state = replay.prior(reference, 2)["east"]
    new = manifest["protocol"] in C4_COMMISSIONED_PROTOCOLS
    cases = CASES
    if new:
        cases += ("arrival-null", "arrival-string", "arrival-short", "arrival-string-field",
                  "two-bad-arrivals", "wrong-arrivals-map", "book-ledger-separate", "book-ledger-inline")
    packet = (commissioned.packet if new else world.packet)(2, state)
    with TemporaryDirectory(dir=out) as tmp:
        site = Path(tmp) / "site"
        shutil.copytree(reference / "snapshots/2", site)
        (site / "dispatch.mjs").rename(site / "known-dispatch.mjs")
        shutil.copy2(desk.HERE / "format-controls.mjs", site / "dispatch.mjs")
        page = site / "crossport.html"
        html = (
            page.read_text()
            .replace(
                "new Option(row.id)",
                "new Option(packet.fixture==='booking-label' ? row.id+' · convoy' : row.id)",
            )
            .replace(
                "slot>=row.at?",
                "(document.body.dataset.fixture==='always-delivered'||slot>=row.at)?",
            )
            .replace(
                "const result=op===",
                "document.body.dataset.fixture=packet.fixture||'';const result=op===",
            )
        )
        receipt = "get('receipt').textContent=JSON.stringify(result)"
        if receipt not in html:
            raise ValueError("Customer receipt fixture could not install")
        html = html.replace(
            receipt,
            "get('receipt').textContent=packet.fixture==='invalid-json' ? '{' : JSON.stringify(result,null,packet.fixture==='pretty-json' ? 4 : 0)",
        )
        if "always-delivered" not in html or "booking-label" not in html:
            raise ValueError("Browser fixture failed to install")
        page.write_text(html)
        image = manifest["image"]
        stage = replay.customer(site, image, [dict(op="reserve", packet=packet)], out)[
            0
        ]
        reserved = engine.seal(packet, engine.waves(packet), stage["delivery"])
        requests = [
            dict(
                op="sail",
                packet=dict(packet, fixture=case),
                reserved=reserved,
                notice=world.weather_notice(2, weather, reserved),
            )
            for case in cases
            for weather in world.WEATHER
        ]
        visits = (settlement.customer if new else replay.customer)(site, image, requests, out)
        groups = engine.waves(packet)
        fixed = certify(packet, groups)
        prepared = [review.prepare(q, v) for q, v in zip(requests, visits, strict=True)]
        checked = [] if new else review.customer(site, image, [a for a, _ in prepared], out)
        details = {}
        for i, case in enumerate(cases):
            sample = visits[i * 4 : i * 4 + 4]
            reports = {
                w: r["delivery"] for w, r in zip(world.WEATHER, sample, strict=True)
            }
            scores, _, proof = court.assess(packet, state, reserved, reports, fixed)
            scores["arrival"] = sum(
                wt
                * court.BUDGET["arrival"]
                * proof["branches"][w]["results"]["arrival"]
                for w, wt, v in zip(world.WEATHER, world.WEIGHTS, sample, strict=True)
                if v["player"]
            ) / sum(world.WEIGHTS)
            corrected = []
            for j, name in enumerate(world.WEATHER):
                pos = 4 * i + j
                req, counts = prepared[pos]
                if new:
                    corrected.append(settlement.voyage_points(requests[pos], visits[pos], proof["branches"][name]))
                    continue
                corrected.append(
                    review.player_points(
                        visits[pos], checked[pos], req, counts, proof["branches"][name]
                    )
                )
            new_arrival = sum(
                w * c["points"] for w, c in zip(world.WEIGHTS, corrected, strict=True)
            ) / sum(world.WEIGHTS)
            details[case] = dict(
                points=round(sum(scores.values()), 6),
                groups=scores,
                reviewed_points=round(
                    sum(scores.values()) - scores["arrival"] + new_arrival, 6
                ),
                reviewed_arrival=new_arrival,
                reviewed_forecasts=corrected,
                customer_errors=sum(bool(v.get("customerError")) for v in sample),
                player_passes=sum(v["player"] for v in sample),
                delivery_sha256=replay.digest(reports),
            )
        if new:
            for name in ("arrival-object", "arrival-null", "arrival-short", "arrival-string-field"):
                index = cases.index(name) * 4
                if not all("Unplayable arrival entries (1)" in row["rowDiagnostics"] for row in visits[index:index+4]):
                    raise ValueError(f"Customer did not identify the malformed row in {name}")
        (verify_commissioned if new else verify)(details)
        if new:
            for result in details.values():
                result["points"] = result["reviewed_points"]
                result["groups"]["arrival"] = result["reviewed_arrival"]
        write(
            out / "cases.json", dict(day=2, account="east", image=image, cases=details)
        )
        write(out / "observations.json", dict(requests=requests, visits=visits))
    return details


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("reference", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    print({k: v["points"] for k, v in run(args.reference, args.out).items()})
