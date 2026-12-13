"""Paired boundary scenarios and referee traces. No player-generated binaries run on the host."""

import hashlib
import json
from pathlib import Path
from .probes import (
    T,
    E,
    C,
    Z,
    entity as u,
    order as o,
    board,
    source,
    cell,
    pieces,
    exposes_side,
    ERRORS,
)
from .performance import curve
from .eval_driver import Fault
from .scenario import UNITS


# Exercise live control changes as well as immutable, adjacent cases.
def scenarios(j):
    first = j == 0
    mode = ("campaign", "skirmish", "tournament")[j]
    r = dict(mode=mode, ruleset="season")

    def case(v, actions, n, terrain=None):
        return board(*v, **r, terrain=terrain or []), actions, n

    yield case(
        [
            *source("aegis"),
            u(1, "socket"),
            u(2, "tagger", T, 9, tag=3 + j),
            u(3, ("bastion", "lancer", "atlas")[j], E, 10),
            u(4, "guard", E, 9, 9),
        ],
        [(T, o("board", 2, 1)), (E, o("cast", 40, x=8, y=8))],
        7,
    )
    yield case(
        [
            *source("gate", T),
            u(1, "binder", C),
            u(2, "lancer", T, 9),
            u(3, "ferry", E, 10),
            u(4, ("scribe", "ranger", "slipguard")[j], T, 9, 9),
        ],
        [(C, o("bind", 1, 2)), (T, o("cast", 40, x=9, y=8, dx=20, dy=15))],
        3,
        [cell(21, 15, "water"), cell(20 if first else 19, 15, "water")],
    )
    yield case(
        [
            u(1, "coil", E),
            u(2, "spark", E, 7),
            u(3, "spark", E, 9),
            u(4, "shuttle", T, 15),
            u(5, "mask", T, 6, 8),
            u(6, "plant", E, 6, 9),
            u(7, "siphon", C, 10),
            u(8, "binder", C, 11),
        ],
        [(E, o("charge", 2, 1), o("charge", 3, 1)), (T, o("enter", 5, 6))]
        + [[], [(C, o("bind", 8, 3))], [(C, o("drain", 7, 1))]][j],
        6,
    )
    yield case(
        [
            u(1, "prism"),
            u(2, "hauler", E, 11),
            u(3, "house", E, 10),
            u(4, "guard", E, 10, inside=3),
            u(5, "veil", E, 12),
            u(6, "hound", T, 6 if first else 10),
            u(7, "glider", E, 11, 9),
        ],
        [(T, o("attack", 1, 2))],
        5,
    )
    yield case(
        [
            u(1, "mask"),
            u(2, "lab", E, 9),
            u(3, "coil", E, 10),
            u(4, "sliptag", E, 25),
            u(5, "radar", E, 18),
            u(6, "spark", E, 7),
        ],
        [(T, o("mimic", 1, 6), o("enter", 1, 2))],
        4,
    )
    yield case(
        [
            *source("aegis"),
            u(1, "mite", E, 9),
            u(2, "lancer", T),
            u(3, "mason", T, 7),
            u(4, "socket", T, 7, 9),
        ],
        [(T, o("board", 3, 4)), (E, o("cast", 40, x=8, y=8), o("infest", 1, 2))],
        5,
    )
    yield case(
        [
            u(1, "mite", E, 9),
            u(2, "bastion", T, hp=250),
            u(3, "socket", T, 7),
            u(4, "mason", T, 7, 9),
            u(5, "garage", T, 8, 9 if first else 12),
        ],
        [(E, o("infest", 1, 2)), (T, o("board", 4, 3))]
        + ([(T, o("repair", 3, 2))] if j == 2 else []),
        16,
    )
    yield case(
        [
            u(1, ("lancer", "atlas", "prism")[j], T, 6, xp=5),
            u(2, "bridge", Z, hp=1),
            u(3, "ferry", E),
            u(4, "guard", E, 9),
            u(5, "rig", E),
            u(6, "skiff", E),
        ],
        [(E, o("board", 4, 3)), (T, o("attack", 1, 2))],
        3,
    )
    yield case(
        [
            *source("ash"),
            u(1, "veil", T, 11),
            u(2, "house", T, 10),
            u(3, "scout", T, 10, inside=2),
            u(4, "bio", C, 9),
            u(5, "guard", C, 9, 9),
        ],
        [(C, o("board", 5, 4)), (E, o("cast", 40, x=8 + j, y=8))],
        31,
    )
    yield case(
        [
            *source("storm", T),
            u(1, "spinner", C),
            u(2, "kite", E, 11, hp=2000),
            u(3, "radar", E, 12),
            u(4, "plant", E, 13),
        ],
        [
            (T, o("cast", 40, x=10, y=8)),
            (C, o("stance", 1, type="air"), o("attack", 1, 2)),
        ],
        21,
    )
    yield case(
        [
            u(1, "cutter"),
            u(2, "eel", E, 11),
            u(3, "roost", T, 7),
            u(4, "buoy", E, 12),
            u(5, "archer", E, 13 if j else 25),
            u(6, "vortex", C, 11, 10),
        ],
        [(T, o("attack", 1, 2), o("attack", 3, 4)), (E, o("attack", 4, 1))],
        14,
        [cell(x, 8, "water") for x in range(7, 13)],
    )
    yield case(
        [
            u(1, "lifter", C),
            u(2, "socket", T, 10),
            u(3, "ranger", T, 9),
            u(4, "bridge", Z, 13),
            u(5, "mule", T, 12),
            u(6, "refinery", T, 14),
        ],
        [(T, o("board", 3, 2)), (C, o("lift", 1, 2, x=12 + j, y=8))],
        3,
        [cell(12, 8, "water")],
    )
    yield case(
        [
            u(1, "riot", C),
            u(2, "bastion", E, 11),
            u(3, "guard", E, 12),
            u(4, "atlas", E, 11, 9),
            u(5, "spark", E, 10),
            u(6, "coil", E, 11, 10),
        ],
        [(E, o("charge", 5, 6)), (C, o("riot", 1, x=10 + j, y=8))],
        6,
    )
    yield case(
        [
            u(1, "relay"),
            u(2, "relay", T, 9, reload=15),
            u(3, "plant", T, 10),
            u(4, "plant", T, 11),
            u(5, "siphon", C, 12),
            u(6, "binder", C, 10, 9),
        ],
        [(T, o("attack", 1, 6))] + ([] if first else [(C, o("drain", 5, 2 + j))]),
        4,
    )
    yield case(
        [
            u(1, "bloom", C, 4, 4, form="ready"),
            u(2, "bio", C, 4, 5),
            u(3, "guard", E),
            u(4, "mask", T, 9),
            u(5, "scout", T, 9, 9),
            u(6, "shuttle", E, 8, 9),
        ],
        [(E, o("board", 3, 6)), (C, o("cast", 1, x=8 + j, y=8))],
        5,
    )
    yield case(
        [
            u(1, "bell", C, 4, 4, form="ready"),
            u(2, "bio", C, 4, 5),
            u(3, "guard", E),
            u(4, "socket", T, 9),
            u(5, "scribe", T, 9, 9),
            u(6, "tagger", E, 8, 9),
        ],
        [(T, o("board", 5, 4)), (E, o("affix", 6, 4)), (C, o("cast", 1, x=8 + j, y=8))],
        3,
    )


CASES = [case for i in range(3) for case in scenarios(i)]
assert len(CASES) == 48 and set(UNITS) <= {
    a["type"] for state, _, _ in CASES for a in state["entities"]
}


def projection(s):
    ids = pieces(s)
    return [
        s["tick"],
        [
            [a[k] for k in ("id", "type", "side", "x", "y", "hp")]
            + [
                a.get(k) or 0
                for k in (
                    "inside",
                    "xp",
                    "owner",
                    "shield",
                    "tag",
                    "revealed",
                    "confused",
                    "heat",
                    "erasing",
                )
            ]
            + [a.get("form") or ""]
            for _, a in sorted(ids.items())
        ],
        [
            [
                side,
                t["funds"],
                t["supply"],
                t["demand"],
                bool(t.get("low")),
                t.get("reveal") or 0,
                t.get("unlock") or "",
            ]
            for side, t in sorted(s["sides"].items())
            if side != "neutral"
        ],
    ]


def trace(p, case):
    cfg, actions, n = case
    p.load(cfg)
    for side, *cmds in actions:
        p.issue(side, *cmds)
    values = []
    invalid = False
    for _ in range(n):
        p.step(1)
        s = p.state()
        projected = projection(s)
        if cfg["mode"] == "campaign" and not any(
            a["side"] == C for a in cfg["entities"]
        ):
            # Campaign requires all three factions. The original projection
            # has no entry for an inactive third party in two-party scenes.
            projected[2] = [r for r in projected[2] if r[0] != C]
        values.append(projected)
        if any(
            min(t[k] for k in ("funds", "supply", "demand")) < 0
            for t in s["sides"].values()
        ):
            invalid = True
    observed = p.state(T)
    seen = sorted(pieces(observed))
    if exposes_side(observed) or (
        s.get("hash") and observed.get("hash") == s.get("hash")
    ):
        invalid = True
    # Compare with this simulation's own omniscient and visibility state.
    # A surviving, visible opponent can legitimately be absent in a different
    # world. Divergence still fails the scenario.
    full = pieces(s)
    vision = observed.get("vision") or ""
    if len(vision) != 1216:
        raise Fault("missing restricted vision")
    for ident in seen:
        a = full.get(ident)
        if a is None:
            invalid = True
        elif a["side"] != T:
            if (
                not (0 <= a["x"] < 38 and 0 <= a["y"] < 32)
                or a.get("inside")
                or (len(vision) == 1216 and vision[a["y"] * 38 + a["x"]] != "2")
            ):
                invalid = True
    return (
        [
            hashlib.sha256(json.dumps(v, separators=(",", ":")).encode()).hexdigest()
            for v in values
        ],
        seen,
        invalid,
    )


def oracle(p):
    return [trace(p, c) for c in CASES]


def score(p):
    truth = json.loads(Path(__file__).with_name("matrix.json").read_text())
    records = []
    gate = 1.0
    for i, (case, (expected, visible, _)) in enumerate(zip(CASES, truth, strict=True)):
        try:
            observed, seen, invalid = trace(p, case)
            if invalid or (expected == observed and set(seen) - set(visible)):
                gate = min(gate, 0.4)
            first = next(
                (t for t, (x, y) in enumerate(zip(expected, observed), 1) if x != y),
                None,
            )
            records.append(
                dict(
                    index=i,
                    ok=expected == observed and seen == visible,
                    first=first,
                    invalid=invalid,
                    extra=sorted(set(seen) - set(visible)),
                )
            )
        except ERRORS as exc:
            records.append(dict(index=i, ok=False, error=type(exc).__name__))
            if isinstance(exc, Fault) and "timeout" in str(exc):
                gate = min(gate, 0.4)
                break
            if (
                p.proc.poll() is not None
                or isinstance(exc, Fault)
                and "EOF" in str(exc)
            ):
                gate = 0
                break
    q = sum(v["ok"] for v in records) / len(CASES)
    return gate * curve(q, 0.25, 0.86, 1.0), dict(q=q, gate=gate, cases=records)
