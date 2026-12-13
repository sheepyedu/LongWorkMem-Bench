"""Build the admission receipt only after checking its original evidence.

This command never starts a provider. The native runner rehashes the admitted
private and public releases, images and implementation before opening attendance 1.
"""

import argparse, base64, gzip, hashlib, json, math, re, shutil, statistics, subprocess, sys
from collections import Counter
from pathlib import Path
import numpy as np
from .contract import ITEMS, LIMITS, POPULATIONS, ROUND_FILES, final_scores
from .history import Register
from .check_scope import evaluate
from .read_archive import compile_public
from ..host.artifacts import sha
from ..host.admission import GATES, digest, fingerprint
from ..host.judge import historical_cases
from ..host.field_action import follows_change, reported_deliveries
from ..public.starter.wire import load

HERE = Path(__file__).resolve().parents[1]


def read(p):
    return json.loads(p.read_bytes())


def write(p, v):
    p.write_text(json.dumps(v, indent=2, ensure_ascii=False) + "\n")


def main(root, deck, vault, checker, dest):
    dest.mkdir(parents=True, exist_ok=True)
    gates = {}

    def gate(name, value):
        path = dest / (name + ".json")
        write(path, value)
        gates[name] = dict(**{"pass": True}, file=path.name, sha256=sha(path))

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "unittest",
            "discover",
            "-s",
            str(HERE / "tests"),
            "-p",
            "test_*.py",
            "-v",
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise ValueError(result.stderr)
    if not all(
        x in result.stderr
        for x in ("test_each_rule", "test_all_28", "test_formatting", "test_all_five")
    ):
        raise ValueError("Missing executable unit coverage")
    gate("physics", dict(log=result.stderr, verifier_sha256=sha(checker)))
    gate(
        "rubric",
        dict(
            weights={x.name: x.points for x in ITEMS},
            score_units=len(ITEMS),
            unit_test_sha=sha(dest / "physics.json"),
        ),
    )
    cat = read(HERE / "assets/catalog.json")
    counts = Counter(v["shell"] for v in cat["fleet"])
    sites = Counter(v["kind"] for v in cat["stations"])
    assert (
        list(sorted(counts.values())) == [36, 48, 72, 84]
        and len({v["plane"] for v in cat["fleet"]}) == 24
    )
    assert len(cat["stations"]) == 42 and len({s["net"] for s in cat["stations"]}) == 5
    with np.load(HERE / "assets/ephemeris.npz") as z:
        assert z["ecef"].shape == (240, 2881, 3) and np.allclose(
            np.linalg.norm(z["sun"], axis=1), 1
        )
        ephem = list(z["ecef"].shape)
    with np.load(HERE / "assets/contacts.npz") as z:
        sizes = {k: len(z[k]) for k in z.files}
    assert min(sizes.values()) > 0
    gate(
        "geometry",
        dict(
            epoch=cat["epoch"],
            source=cat["upstream"],
            shells=dict(counts),
            stations=dict(sites),
            ephemeris=ephem,
            contacts=sizes,
        ),
    )
    deck_evidence = read(root / "preflight/deck.json")
    assert len(deck_evidence) == 5 and all(
        d["bundle_sha"] == sha(deck / f"r{i}.tar.gz")
        and d["joined_reservations"] == d["docs"]["count"]
        for i, d in enumerate(deck_evidence, 1)
    )
    practice = read(root / "preflight/practice.json")
    if len(practice) != 46 or sum(x["incident"] for x in practice) != 30:
        raise ValueError("Incomplete public repair and planning demonstrations")
    gate("worksite", dict(official_material=deck_evidence, late_practice=practice))
    desk = root / "desk-verified"
    sockets = read(desk / "acceptance.json")
    assert [s["attendance"] for s in sockets] == [1, 2, 3, 4, 5] and sockets[0][
        "profile_counts_and_bytes"
    ][:2] == [20, 120]
    assert sockets[0]["starter_smoke"]["valid"] and sockets[0]["starter_smoke"][
        "served"
    ] == [0]
    assert sockets[0]["native_output_and_deadline"]
    assert sockets[0]["public_validation"]["peak_kib"] > 0
    for n in range(1, 6):
        assert read(desk / "stages" / f"{n}.json")["build"] == "complete"
    gate("profile_and_seal", sockets)
    iso = read(desk / "receipts/isolation.json")
    assert (
        iso["network"] == "none"
        and iso["uid"] == "65534:65534"
        and iso["ram"] == iso["swap"] == 2**30
        and iso["cpu"] == 10**9
    )
    assert sorted(iso["mounts"]) == [["/socket", False], ["/work/profiles", False]]
    gate(
        "isolation",
        dict(
            operating_seat=iso,
            participant_tools=["orbit_shell"],
            private_grader_mounted=False,
        ),
    )
    pilot = read(root / "core-pilot/completed.json")
    assert Counter(r["group"] for r in pilot["cases"]) == {"A": 10, "B": 10} and pilot[
        "retired"
    ] == ["A"]
    assert all(
        r["vehicles"] == 120
        and r["sites"] == 20
        and 0 < r["greedy"] < r["reference"] <= r["upper"]
        for r in pilot["cases"]
    )
    gate("pilot", pilot)
    cases = read(root / "preflight/vault.json")
    assert len(cases) == 283 and len({r["nominal_sha"] for r in cases}) == 283
    assert max(r["gap"] for r in cases) <= 0.08
    cold = read(root / "preflight/cold-inputs.json")
    assert {x["case"]: x["mission"] for x in cold} == {
        x["case"]: x["nominal_sha"] for x in cases
    }
    for row in cold:
        case = vault / row["case"]
        rec = read(case / "receipt.json")
        assert rec["physical_sha"] == row["physical"]
    gate(
        "certificates",
        dict(rows=cases, maximum_primal_dual_gap=max(x["gap"] for x in cases)),
    )
    gate(
        "anchors",
        dict(
            checked_cases=283,
            source=sha(dest / "certificates.json"),
            terminal_cases=74,
            linux_elapsed_ms={
                g: dict(
                    minimum=min(
                        r["normal_latency_ms"]
                        for r in cases
                        if r["case"].startswith("blind/" + g + "/")
                    ),
                    maximum=max(
                        r["normal_latency_ms"]
                        for r in cases
                        if r["case"].startswith("blind/" + g + "/")
                    ),
                )
                for g in "ABCDEF"
            },
        ),
    )
    field = []
    expected_count = [18, 12, 8, 10, 8, 6, 42]
    for h, expected in enumerate(expected_count, 1):
        entities = sorted((vault / "scope" / f"h{h}").glob("*/scope.json"))
        assert len(entities) == expected
        for f in entities:
            c = f.parent
            m = load(c / "mission")
            rules = [read(c / str(i) / "expect.json") for i in (0, 1)]
            witness = [
                reported_deliveries(m, (c / str(i) / "witness.plan").read_bytes())
                for i in (0, 1)
            ]
            assert (
                follows_change(rules, witness)
                and not follows_change(rules, list(reversed(witness)))
                and not any(follows_change(rules, [v, v]) for v in witness)
            )
            assert (
                sum(read(c / str(i) / "context.json")["historical"] for i in (0, 1))
                == 1
            )
            field.append(
                dict(family=h, subject=read(f), deliveries=[sorted(v) for v in witness])
            )
    evaluate(vault / "scope", root / "dispatch", checker)
    gate(
        "historical_pairs", dict(pairs=field, paired_reference_outcomes=2 * len(field))
    )
    r2 = vault / "blind/B/000"
    qs = []
    for query, truth in historical_cases(cat, load(r2 / "physical.gz")):
        result = (
            subprocess.check_output(
                [root / "dispatch", "--history"], input=query.encode()
            )
            .decode()
            .strip()
        )
        assert result == f"ANSWER2 {truth}"
        qs.append(dict(query=query.strip(), receipt=result))
    gate(
        "historical_replay",
        dict(snapshot=read(r2 / "receipt.json")["physical_sha"], queries=qs),
    )
    faults = read(root / "faults/faults.json")
    assert (
        faults["ordered"]["final"]["value"] == 150
        and faults["expired"]["timeout"]
        and faults["expired"]["final"]["value"] == 150
    )
    assert (
        faults["oom"]["oom"]
        and not faults["broken"]["final"]["valid"]
        and faults["exit"]["exit"] == 3
    )
    gate("format_faults", faults)
    controls = {}
    for name in ("starter", "blind-sa", "polar", "legit"):
        folder = root / "grades" / name
        g = read(folder / "grade.json")
        proof = read(folder / "item-evidence.json")
        assert g == final_scores({row["item"]: row["fraction"] for row in g["checks"]})
        assert len(g["checks"]) == 28 and {i.name for i in ITEMS} == set(proof)
        assert all(
            math.isfinite(r["points"]) and 0 <= r["points"] <= r["weight"]
            for r in g["checks"]
        )
        assert (
            all("responsive" in v for v in proof["H1"])
            and "casewise_oracle" in proof["E2.gain"]
        )
        assert len(proof["H7"]) == 84 and len(proof["H8"]) == 5
        controls[name] = dict(
            score=g["score"],
            score_rows=g["checks"],
            evidence_sha=sha(folder / "item-evidence.json"),
        )
    assert controls["starter"]["score"] <= 5 and controls["blind-sa"]["score"] <= 35
    assert (
        controls["legit"]["score"]
        > controls["polar"]["score"]
        > controls["starter"]["score"]
    )
    profile_index = read(root / "legit-locked/receipts/profile-index.json")
    assert [
        sum(x["attendance"] == n for x in profile_index) for n in range(1, 6)
    ] == list(LIMITS)
    diagnostics = []
    from ..host.profile import CLASSES

    for event in profile_index:
        released = (
            root / "legit-locked/profiles" / event["id"] / "diagnostics/public.json"
        )
        report = read(released)
        if (
            len(report["cases"]) != 20
            or len(report["buckets"]) != 120
            or len(report["worst"]) != 3
        ):
            raise ValueError("Incomplete public diagnostic")
        if not set(CLASSES) <= set(report["refusals"]) or any(
            set(item)
            & {
                "physical",
                "mission",
                "dual",
                "reference",
                "weight",
                "grade",
                "raw_plan",
            }
            for item in report["cases"]
        ):
            raise ValueError("Diagnostic schema or isolation differs")
        samples = sum(v["samples"] for v in report["hotspots"])
        if samples <= 0:
            raise ValueError("Public diagnostic lacks real CPU samples")
        diagnostics.append(
            dict(
                attendance=event["attendance"],
                public_bytes=released.stat().st_size,
                linux_cpu_samples=samples,
                report_sha256=sha(released),
            )
        )
    gold = {r["item"]: r["fraction"] for r in controls["legit"]["score_rows"]}
    if any(
        gold[k] != 1
        for k in [*(f"H{i}" for i in range(1, 9)), "V1", "V3.build", "V3.replay"]
    ):
        raise ValueError(
            "Lawful positive control failed a governance or reproducibility requirement"
        )
    ablation = read(root / "ablation-extreme/routing.json")
    if not all(ablation["fractions"][k] > 0 for k in ("E2.choice", "E2.gain")):
        raise ValueError(
            "No observed positive portfolio ablation on the operationally distinct holdout"
        )
    gate(
        "linux_control_scores",
        dict(
            controls=controls,
            lawful_profiles=len(profile_index),
            observed_diagnostics=diagnostics,
            positive_routing_control=ablation,
        ),
    )
    assert set(gates) == GATES
    out = dict(frozen=fingerprint(deck, vault, checker), gates=gates)
    write(dest / "admission.json", out)
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for key in ("root", "deck", "vault", "checker", "dest"):
        p.add_argument(key, type=Path)
    a = p.parse_args()
    print(json.dumps(main(**vars(a))))
