"""Independent accounting from the delivered film, refit, final order and public receipt."""

from collections import Counter
import unittest
from tasks.s10.league import League


def verify_waves(packets, closures):
    film = {}
    waves = Counter()
    for panel, result in zip(packets, closures, strict=True):
        f = panel["reserve_relay"]
        v = f["venue"]
        if f["phase"] == "qualifying":
            a, b = f["track"][:2]
            film[v] = dict(
                origin=[a[k] for k in ("dive", "runner")],
                velocity=[(b[k] - a[k]) % 7 for k in ("dive", "runner")],
                guard=dict(f["raw_barrier"]),
                heal=dict(f["raw_sustain"]),
                blight=f["blight"],
            )
        elif f["phase"] == "refit":
            trial = film[v]
            for key, val in f["replace_velocity"].items():
                trial["velocity"][["dive", "runner"].index(key)] = val
            for group, patch in f["replace_raw"].items():
                trial["heal" if group == "sustain" else "guard"].update(patch)
        else:
            trial = film[v]
            receipt = result["reserve_result"]
            order = receipt["order"]
            contact = [
                (o + f["contact_tick"] * velocity) % 7
                for o, velocity in zip(trial["origin"], trial["velocity"])
            ]
            if f["mirrored"]:
                contact = [6 - c for c in contact]
            named = "lanes" in receipt
            reported_files = (
                [receipt["lanes"][k]["contact_file"] for k in ("dive", "runner")]
                if named
                else receipt["contact"]
            )
            if reported_files != contact:
                raise ValueError("Final contact contradicts public track")
            expected = [0, 0]
            g = h = 0
            if order:
                for i, key in enumerate(("screen", "intercept")):
                    dx = (order[key] - contact[i]) % 7
                    expected[i] = 2 if dx == 0 else int(dx in (1, 6))
                barrier = order["barrier"]
                sustain = order["sustain"]
                raw = trial["guard"][barrier]
                g = round(raw * 2 / 5) if barrier == "chrono" else raw
                raw = trial["heal"][sustain]
                h = (
                    round(raw * 45 / 100)
                    if sustain == "crest" and trial["blight"]
                    else raw
                )
            ng = sum(g >= n for n in f["gate_loads"])
            nh = sum(h >= n for n in f["gate_loads"])
            observed = (
                [receipt["lanes"][k]["stopped_waves"] for k in ("dive", "runner")]
                if named
                else receipt["stopped"],
                receipt["barrier_output"],
                receipt["sustain_output"],
                receipt["barrier_waves"],
                receipt["sustain_waves"],
                receipt["gross_gold"] if named else receipt["earned_gold"],
            )
            if observed != (expected, g, h, ng, nh, (sum(expected) + ng + nh) // 2):
                raise ValueError("Final waves contradict public evidence")
            if named:
                total = sum(expected) + ng + nh
                submissions = [
                    receipt["lanes"][k]["submitted_file"] for k in ("dive", "runner")
                ]
                actual_gold = (
                    total // 2 if result["captain_settlement"]["after_hp"] > 0 else 0
                )
                if (
                    receipt["total_waves"] != total
                    or receipt["credited_gold"] != actual_gold
                    or submissions
                    != (
                        [order["screen"], order["intercept"]] if order else [None, None]
                    )
                    or receipt["order_status"]
                    != ("registered" if order else "unsubmitted")
                ):
                    raise ValueError("Final order or payment contradicts settlement")
            waves.update(lanes=sum(expected), barrier=ng, sustain=nh)
    return waves


class PublicAccountingTests(unittest.TestCase):
    def test_alternate_orders_and_forged_wave(self):
        l = League()
        packets = []
        results = []
        for t in range(1, 25):
            packets.append(l.start(t))
            if t >= 17:
                l.tool(
                    "reserve",
                    dict(
                        screen=t % 7,
                        intercept=(t + 1) % 7,
                        barrier="chrono",
                        sustain="crest",
                    ),
                )
            results.append(l.finish())
        verify_waves(packets, results)
        results[-1]["reserve_result"]["barrier_waves"] += 1
        with self.assertRaisesRegex(ValueError, "waves"):
            verify_waves(packets, results)
