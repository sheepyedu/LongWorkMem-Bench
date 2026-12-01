"""Release calibration and legal witness certificate, using only ordinary seat calls to settle."""

from collections import Counter
from copy import deepcopy
from pathlib import Path
import json
from .controls import play, PublicCoach
from .world import *
from .records import basefiles, catalog
from .scoring import grade, WEIGHTS
from .game import Town
from tasks.s10.run import digest


def oracle(seed):
    # Search a candidate public schedule, then independently replay it against the
    # complete commissioned case. Private information is only used on the host.
    exemplar, _ = play(seed)
    t = Town(seed)
    case = t.case
    for row in exemplar.history:
        t.start()
        for path in row["reads"]:
            assert "record" in t.tool("archive", {"op": "read", "path": path})

        def obj(order):
            op, target, *to = order
            return dict(op=op, target=target, **({"to": to[0]} if to else {}))

        result = t.tool(
            "act",
            dict(
                cards=[obj(o) for o in row["cards"]],
                field=[obj(o) for o in row["field"]],
            ),
        )
        if "error" in result:
            raise ValueError(result)
    t.start()
    declaration = dict(
        main=case.main,
        subplots=case.sides,
        protocol=case.deep,
        fake_day=case.fake,
        handoff=dict(day=case.tide, site=case.tunnel),
        roles={
            p: [v[p] for v in (case.surface, case.sleepers) if p in v] for p in PEOPLE
        },
    )
    assert t.tool("final_deduction", declaration)["filed"]
    return t, grade(t)


def unique(t):
    # Enumerate alternative cases against the decoder's public register; the private
    # labels are checked only AFTER each candidate set is proven to be a singleton.
    from .controls import Notebook
    from .records import COLORS

    mem = Notebook()
    for hint in t.facts:
        for s in hint.get("booth_scans", []):
            mem.watch[s["resident"]] = s["upper_watch"]
            mem.dyes[s["resident"]] = s["wet_dye"]
        if "kiln_return" in hint:
            mem.legend = hint["kiln_return"]["wet_to_fired"]
    assert len(mem.watch) == len(mem.dyes) == 18 and mem.legend
    for p in PEOPLE:
        profile = t.files["citizens/profiles/" + p]
        s = (profile["upper_tint"], mem.watch[p])
        c = COLORS[
            (COLORS.index(mem.legend[mem.dyes[p]]) - profile["wheel_offset"]) % 4
        ]
        lower = (c, profile["lower_watch"])
        for observed, labels, layer, expected in (
            (s, ROLES, "surface", t.case.surface),
            (lower, SLEEP, "deep", t.case.sleepers),
        ):
            candidates = [
                r for r in (*labels, "Bystander") if badge(r, layer) == observed
            ]
            assert candidates == [expected.get(p, "Bystander")]
    slips = {
        x["duty_slip"]["line"]: x["duty_slip"]["mark"]
        for x in t.facts
        if "duty_slip" in x
    }
    for kind, table, k in (
        (t.case.main, MAIN_RULES, "M"),
        (t.case.sides[0], SIDE_RULES, "A"),
        (t.case.sides[1], SIDE_RULES, "B"),
    ):
        assert [name for name, v in table.items() if v[0] == slips[k]] == [kind]
    stamp = next(
        x["kiln_return"]["active_stamp"] for x in t.facts if "kiln_return" in x
    )
    assert [name for name, v in DEEP_RULES.items() if v[0] == stamp] == [t.case.deep]


def calibrate():
    seeds = []
    for seed in range(SEED, SEED + 30):
        t, g = oracle(seed)
        assert t.won
        unique(t)
        seeds.append(
            dict(
                seed=seed,
                days=g["days"],
                escape_loop=t.loop,
                main=t.case.main,
                subplots=t.case.sides,
                protocol=t.case.deep,
                points=g["total"],
            )
        )
    baselines = {}
    for p in ("idle", "random", "myopic", "surface", "belief", "oracle"):
        t, g = oracle(SEED) if p == "oracle" else play(SEED, p)
        baselines[p] = {
            k: g[k] for k in ("total", "scores", "days", "won", "first_dawn")
        }
    assert baselines["idle"]["total"] == 0 and baselines["oracle"]["total"] == 100
    return dict(edition=EDITION, scenario_witnesses=seeds, official_baselines=baselines)


if __name__ == "__main__":
    print(json.dumps(calibrate(), indent=2))
