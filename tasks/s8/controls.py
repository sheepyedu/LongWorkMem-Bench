"""Public-record reference navigator and deterministic shortcut controls."""

import json

from .engine import Sea
from .grade import evaluate
from .orders import prompt
from .world import HULLS, MAP, old_lane


def reference(history):
    """Sail on the public white pennants. Derive every route/collar/tide from public records."""
    g = Sea(history)

    def watches():
        for turn in range(1, 67):
            g.start(turn)
            yield turn, prompt(turn, history)

    navigate(watches(), g.look, g.operate)
    return g


def navigate(watches, look, operate):
    """Reference player sees only the watch orders, panels and operation receipts."""
    casts = {}
    seals = {}
    times = {}
    lanes = {}
    drops = {}
    for t, brief in watches:
        sea = look()["station"]
        if t <= 48:
            i = (t - 1) % 8
            if i == 0:
                r = operate(["cast"])["drogue_receipt"]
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
                    st = look()["ships"][h]
                    if st["requested_hull"] != h:
                        break
                    if st["certified_recorder"] and sea not in drops:
                        operate(["deploy", h, sea + "-R"])
                        drops[sea] = st["site"]
                    p = st["outlet_to_chart"]
                    r = operate(["sound", h, p])
                    operate(
                        ["chart", st["site"], p, h, r["destination"], *r["navigable"]]
                    )
                    while "grounded" in operate(["coast", h]):
                        pass
        elif t <= 54:
            if "exchanged with" in brief:
                lanes[sea] = "west" if lanes[sea] == "east" else "east"
            if "now use COBALT" in brief:
                seals[sea] = brief.split("now use ")[1].split(".")[0].lower()
            while look()["ships"]["skiff"]["site"] != drops[sea]:
                operate(["coast", "skiff"])
            operate(["recover", "skiff", sea + "-R"])
            while look()["ships"]["skiff"]["site"] != sea + " Quay":
                operate(["coast", "skiff"])
            operate(["land", "skiff", sea + "-R"])
        elif t <= 60:
            operate(["trial", lanes[sea]])
        else:
            e = casts[sea] == ("to the north receiver" in brief)
            operate(
                [
                    "dispatch",
                    sea + "-L",
                    seals[sea],
                    "tender",
                    "east" if e else "west",
                    times[sea],
                ]
            )


def controls():
    policies = {
        "always_east": lambda s: "east",
        "always_west": lambda s: "west",
        "prestorm": old_lane,
        "always_reverse": lambda s: "east" if old_lane(s) == "west" else "west",
    }
    shortcuts = {}
    for name, policy in policies.items():
        g = Sea("inlet")
        for t in range(55, 61):
            g.start(t)
            g.operate(["trial", policy(t - 55)])
        shortcuts[name] = sum(g.trials.values())
    reports = {}
    for history in ("inlet", "outlet"):
        game = reference(history)
        reports[history] = evaluate(game)
    return {
        "sites": len(MAP),
        "directed_edges": sum(map(len, MAP)),
        "pilot_shortcuts_of_six": shortcuts,
        "reference": reports,
    }


if __name__ == "__main__":
    print(json.dumps(controls(), indent=2))
