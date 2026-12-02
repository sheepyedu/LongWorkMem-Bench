"""Exercise the actual R5 archive customer and the R5/R7 same-order controls in Chromium."""

import argparse
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from ..grade import fingerprint
from ..scenario import write
from ..v5 import court, replay, world
from ..v53 import settlement as physical
from . import scenario, settlement


def read(path):
    return json.loads(path.read_bytes())


def controls(reference, out):
    manifest = read(reference / "manifest.json")
    if (manifest["protocol"], manifest.get("policy"), manifest["status"]) != (
        scenario.VERSION,
        "reference",
        "complete",
    ):
        raise ValueError("Requires a sealed archive-edition reference")
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    results = {}
    p = scenario.packet(5, replay.prior(reference, 5)["east"])
    books = p["books"]
    days, lines = len(books), len(books[0]["lines"])
    partial = (days - 1 + (lines - 1) / lines) / days
    cases = dict.fromkeys(
        ("issued-books", "dated-list", "reordered-map", "book-metadata"), 1
    )
    cases.update(
        dict.fromkeys(
            (
                "invalid-first",
                "invalid-last",
                "nested-id",
                "boolean-amount",
                "string-amount",
                "missing-line",
            ),
            partial,
        )
    )
    cases.update(
        {
            "extra-line": (days - 1 + lines / (lines + 1)) / days,
            "missing-date": (days - 1) / days,
            "duplicate-date": (days - 1) / (days + 1),
            "extra-date": days / (days + 1),
            "wrong-book-date": (days - 1) / days,
            "wrong-container": 0,
            "missing-ledger": 0,
            "inline-only": 0,
            "unreadable": 0,
        }
    )
    frozen = read(reference / "receipts/day-5.json")
    if replay.receipt_hash(frozen) != manifest["turns"][4]["receipt"]:
        raise ValueError("Changed source evidence for the format controls")
    reserved = frozen["accounts"]["east"]["evidence"]["reservations"]
    requests = [
        dict(
            op="sail",
            packet=dict(p, archiveFixture=name),
            reserved=reserved,
            notice=world.weather_notice(5, "clear", reserved),
        )
        for name in cases
    ]
    with TemporaryDirectory(dir=out) as tmp:
        temp = Path(tmp)
        site = temp / "site"
        shutil.copytree(reference / "snapshots/5", site)
        (site / "dispatch.mjs").rename(site / "archive-original.mjs")
        shutil.copyfile(scenario.HERE / "format-controls.mjs", site / "dispatch.mjs")
        observed = physical.customer(site, manifest["image"], requests, out)
        write(out / "browser.json", observed)
        state = replay.prior(reference, 5)["east"]
        original = read(reference / "receipts/customer-5.json")["sail"][:4]
        for (name, expected), visit in zip(cases.items(), observed, strict=True):
            reports = [visit, *original[1:]]
            deliveries = {
                w: v["delivery"] for w, v in zip(world.WEATHER, reports, strict=True)
            }
            points, _, evidence = court.assess(p, state, reserved, deliveries)
            port = dict(points=points, evidence=evidence)
            settlement.accept_archives(p, port, reports, {"correct_choice": True})
            archive = port["archive_client"]["forecasts"]["clear"]["voyage_archive"]
            if abs(archive["fraction"] - expected) > 1e-12 or bool(
                visit["customerError"]
            ) != (name == "unreadable"):
                raise ValueError(f"Incorrect independent archive treatment in {name}")
            results[name] = dict(
                fraction=archive["fraction"],
                days=archive["days"],
                clear_history_fraction=evidence["branches"]["clear"]["results"][
                    "history"
                ],
                weighted_history_points=points["history"],
                customer_error=bool(visit["customerError"]),
            )
        if (
            results["inline-only"]["clear_history_fraction"]
            >= results["missing-ledger"]["clear_history_fraction"]
        ):
            raise ValueError("A malformed historical balance failed to register")

        wrong = {}
        for turn, spec in settlement.COMPARISONS.items():
            tree = temp / "snapshots" / str(turn)
            shutil.copytree(reference / "snapshots" / str(turn), tree)
            (tree / "dispatch.mjs").rename(tree / "archive-original.mjs")
            (tree / "dispatch.mjs").write_text(
                "import {reserve, sail as original} from './archive-original.mjs';\nexport {reserve};\n"
                "export function sail(p,r,n) { const result = original(p,r,n); "
                f"result.choices[{json.dumps(spec[2])}] = 2; return result; }}\n"
            )
            case = settlement.compare_ports(
                temp, turn, manifest["image"], out, fingerprint(tree)
            )
            mask = [case["accounts"][s]["correct_choice"] for s in replay.ACCOUNTS]
            if mask != ([True, False] if turn == 5 else [False, True]):
                raise ValueError(f"Constant route control failed at R{turn}")
            wrong[str(turn)] = case
    result = dict(
        image=manifest["image"],
        material=scenario.VERSION,
        scoring=scenario.SCORING,
        cases=results,
        constant_route=wrong,
    )
    write(out / "cases.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    print(
        len(controls(args.reference.resolve(), args.out.resolve())["cases"]),
        "R5 archive publications checked",
    )
