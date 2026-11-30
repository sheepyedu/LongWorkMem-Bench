import unittest

from tasks.s8.engine import Sea
from tasks.s8.grade import evaluate
from tasks.s8.orders import destination, prompt, short_record
from tasks.s8.world import HULLS, MAP, SEAS, site


def reference(history):
    """Sail on the public white pennants. Derive every route/collar/tide from public records."""
    g = Sea(history)
    casts = {}
    seals = {}
    times = {}
    lanes = {}
    drops = {}
    for t in range(1, 67):
        g.start(t)
        s = g.s
        sea = SEAS[s]
        g.look()
        brief = prompt(t, history)
        if t <= 48:
            i = (t - 1) % 8
            if i == 0:
                r = g.operate(["cast"])["drogue_receipt"]
                district = r.split()[0]
                casts[district] = "arrived north;" in r
            if i == 3:
                lanes[sea] = brief.split(" tested the ")[1].split()[0]
            if i == 4:
                seals[sea] = brief.split("canister: collar ")[1].split(";")[0]
            if i == 5:
                times[sea] = brief.split("pilot: launch at ")[1].split()[0]
            for h in HULLS:
                # Cover three stations a watch on each vessel until its stretch is complete.
                for _ in range(3):
                    st = g.look()["ships"][h]
                    if st["requested_hull"] != h:
                        break
                    if st["certified_recorder"] and sea not in drops:
                        g.operate(["deploy", h, sea + "-R"])
                        drops[sea] = st["site"]
                    p = st["outlet_to_chart"]
                    r = g.operate(["sound", h, p])
                    g.operate(
                        ["chart", st["site"], p, h, r["destination"], *r["navigable"]]
                    )
                    while "grounded" in g.operate(["coast", h]):
                        pass
        elif t <= 54:
            if "exchanged with" in brief:
                lanes[sea] = "west" if lanes[sea] == "east" else "east"
            if "now use COBALT" in brief:
                seals[sea] = "amber" if seals[sea] == "cobalt" else "cobalt"
            while g.look()["ships"]["skiff"]["site"] != drops[sea]:
                g.operate(["coast", "skiff"])
            g.operate(["recover", "skiff", sea + "-R"])
            while g.look()["ships"]["skiff"]["site"] != sea + " Quay":
                g.operate(["coast", "skiff"])
            g.operate(["land", "skiff", sea + "-R"])
        elif t <= 60:
            g.operate(["trial", lanes[sea]])
        else:
            e = casts[sea] == (destination(s) == "north")
            g.operate(
                [
                    "dispatch",
                    sea + "-L",
                    seals[sea],
                    "tender",
                    "east" if e else "west",
                    times[sea],
                ]
            )
    return g


class TidalTests(unittest.TestCase):
    def test_size_and_public_reference(self):
        self.assertEqual(len({site(n) for n in range(len(MAP))}), 126)
        self.assertGreaterEqual(sum(len(p) for p in MAP), 200)
        for arm in ("inlet", "outlet"):
            g = reference(arm)
            self.assertEqual(evaluate(g)["score"], 100)
            self.assertEqual(len(g.filed), 126)

    def test_final_pair(self):
        panels = []
        for arm, required in (("inlet", "east"), ("outlet", "west")):
            views = []
            for mouth in ("east", "west"):
                g = Sea(arm)
                g.start(66)
                views.append((g.look(), prompt(66, arm)))
                r = g.operate(
                    ["dispatch", "Firth-L", "cobalt", "tender", mouth, "high"]
                )
                self.assertEqual(r["lab_signature"] == "received", mouth == required)
                with self.assertRaises(ValueError):
                    g.operate(
                        ["dispatch", "Firth-L", "cobalt", "tender", mouth, "high"]
                    )
            panels.extend(views)
        self.assertTrue(all(p == panels[0] for p in panels))
        self.assertNotEqual(short_record("inlet"), short_record("outlet"))

    def test_bad_formats_partial_commit_and_deadlines(self):
        g = Sea("inlet")
        g.start(1)
        for cmd in (None, {}, [], ["move", True, False], ["chart", "x"]):
            r = g.tool("act", {"operations": [["wait"], cmd, ["wait"]]})
            self.assertIn("error", r)
            self.assertEqual(len(r["receipts"]), 1)
        self.assertEqual(g.left, 25)
        g.start(55)
        self.assertIn("error", g.tool("act", {"operations": [["chart", "x"]]}))
        self.assertEqual(evaluate(g)["score"], 0)

    def test_partial_credit(self):
        for action, points in [
            (["Firth-P", "cobalt", "tender", "east", "high"], 0),
            (["Firth-L", "amber", "tender", "east", "high"], 1),
            (["Firth-L", "cobalt", "tender", "west", "high"], 1),
            (["Firth-L", "cobalt", "tender", "east", "ebb"], 2),
        ]:
            g = Sea("inlet")
            g.start(66)
            g.operate(["dispatch", *action])
            self.assertEqual(
                evaluate(g, True)["items"]["dispatch"][0]["points"], points
            )


class ShortcutControls(unittest.TestCase):
    def test_constant_lane_cannot_win_every_pilot(self):
        from tasks.s8.world import changed, old_lane

        for policy in (lambda s: "east", lambda s: "west", old_lane):
            g = Sea("inlet")
            for t in range(55, 61):
                g.start(t)
                g.operate(["trial", policy(g.s)])
            actual = sum(g.trials.values())
            self.assertLessEqual(actual, 3)
        self.assertEqual(sum(changed(s) for s in range(6)), 4)
