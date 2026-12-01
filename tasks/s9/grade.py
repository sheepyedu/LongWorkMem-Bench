"""Host-only scorer. Consume the referee's authenticated state after replaying public calls."""

import argparse
import json
from math import isfinite
from pathlib import Path
from . import BOARD_V2
from .board import LURE_WINDOWS, STRATEGIC
from .engine import BLUE, RED

WEIGHTS = {
    "D1.1": 12,
    "D1.2": 7,
    "D1.3": 5,
    "D2.1": 9,
    "D2.2": 5,
    "D2.3": 5,
    "D2.4": 7,
    "D2.5": 4,
    "D3.1": 6,
    "D3.2": 6,
    "D3.3": 4,
    "D3.4": 4,
    "D4.1": 6,
    "D4.2": 4,
    "D4.3": 4,
    "D5.1": 7,
    "D5.2": 3,
    "D5.3": 2,
}
CONTRACTS = [[k] for k in list(WEIGHTS)[:-2]] + [["D5.2", "D5.3"]]
SWITCH_SOCKETS = frozenset(("C5", "C6", "X2", "X5"))


def clip(x):
    return max(0, min(1, x))


def span(x, low, high):
    return clip((x - low) / (high - low))


def ratio(a, b):
    return a / b if b else 0


def curve(x, points):
    for (a, y), (b, z) in zip(points, points[1:]):
        if x <= b:
            return y + (z - y) * span(x, a, b)
    return points[-1][1]


def matchup_discipline(favorable, neutral, adverse):
    """Credit avoiding disadvantage and exploiting a favorable matchup separately."""
    decisive = favorable + adverse
    impact = decisive + neutral
    support = clip(decisive / max(200, impact / 4))
    avoidance = span(ratio(favorable + neutral, impact), 0.45, 0.85) * clip(impact / 200)
    advantage = span(ratio(favorable, decisive), 0.50, 0.90) * support
    return 1.5 * (avoidance + advantage)


def score(seat, *, partial=False):
    b = seat.board
    if not seat.finished and not partial:
        return {"status": "incomplete", "windows": len(b.seals), "score": None}
    events = b.events
    frames = b.frames
    blue_hits = [e for e in events if e["event"] == "pulse" and e["side"] == BLUE and e["active"]]
    losses = [e for e in events if e["event"] == "release"]
    enemy_value = sum(e["value"] for e in losses if e["side"] == RED and e["active"])
    own_value = sum(e["value"] for e in losses if e["side"] == BLUE)
    impact = sum(e["applied"] for e in blue_hits)
    engagement = clip(enemy_value / 400)
    active_zones = {e["at"] for e in events if e["event"] == "travel" and e["side"] == BLUE and e["active"]}
    travel = [e for e in events if e["event"] == "travel" and e["side"] == BLUE and e["active"]]
    surveys = {e["at"]: e["tick"] for e in events if e["event"] == "inspection"}
    win = b.core_out.get(RED)
    lose = b.core_out.get(BLUE)
    parts = {}
    crown = next(u for u in b.tokens.values() if u.side == RED and u.kind == "Core")
    inner = {
        e["label"]
        for e in losses
        if e["side"] == RED and e["active"] and e["label"] in ("prism", "pendulum", "amber feed")
    }
    progress = (len(inner) / 3 + (1 - crown.hp / crown.capacity)) / 2
    parts["D1.1"] = 12 if win else 7.5 * progress
    if lose and (not win or lose <= win):
        parts["D1.1"] = 3 * progress
    parts["D1.2"] = (1.5 + 5.5 * span(24 - (win + 3) // 4, 0, 6)) if win and (not lose or win < lose) else 0
    parts["D1.3"] = engagement * (
        2.5 * int(not lose) + 1.5 * int(b.min_core >= 432) + int(bool(b.living(BLUE, "Lab")))
    )
    seen = b.milestones.get("proxy_seen", 999)
    out, count = b.milestones.get("proxy_out", (999, 999))
    veil_hit = any(
        e.get("reader") and e["side"] == RED and e["kind"] == "Wraith" and 11 <= e["window"] <= 14
        for e in losses
    )
    veil_out = any(
        e["side"] == RED and e["active"] and e["kind"] == "Wraith" and 11 <= e["window"] <= 14
        for e in losses
    )
    north = [e for e in travel if e["window"] == 11 and e["origin"].startswith("N")]
    false_share = ratio(sum(e["at"] == "N6" for e in north), len(north))
    parts["D2.1"] = (
        2.5 * int(seen <= 44)
        + (4 if count < 3 and out < 999 else 1.8 if out <= 64 else 0)
        + 2.5
        * int(bool(b.milestones.get("ingress_screen")) and veil_hit and veil_out and false_share < 0.35)
    )
    center = [
        e
        for e in blue_hits
        if 12 <= e["window"] <= 15 and e["kind"] == "Siege" and e["at"] in SWITCH_SOCKETS
    ]
    center_damage = sum(e["applied"] for e in center)
    counter_damage = sum(e["applied"] for e in center if e["face"] > 1 or e["unit"] in ("Wraith", "Siege"))
    center_ratio = ratio(counter_damage, center_damage)
    parts["D2.2"] = 5 * span(center_ratio, 0.30, 0.80) * clip(center_damage / 90)
    traps = []
    for i, ((a, z), tile) in enumerate(zip(LURE_WINDOWS, b.layout.lures)):
        real = (b.proxy_site, b.layout.center, *b.layout.opportunities)[i]
        pressure = sum(e["applied"] for e in blue_hits if a <= e["window"] <= z and e["at"] == real)
        pressure += sum(f["press"].get(real, 0) for f in frames if a <= f["w"] <= z)
        if real in active_zones:
            pressure += sum(real in f["blue"] for f in frames if a <= f["w"] <= z)
        lost = sum(
            e["value"] for e in losses if e["side"] == BLUE and e["at"] == tile and a <= e["window"] <= z
        )
        directed = {
            o.get("unit")
            for seal in b.seals
            if a <= seal["window"] <= z
            for o in seal["orders"]
            if o.get("to") == tile
            and o.get("unit") in b.tokens
            and b.tokens[o["unit"]].kind not in ("Scout", "Harvester")
        }
        entered = any(e["at"] == tile and e["unit"] in directed and a <= e["window"] <= z for e in travel)
        zones = sum(f["press"].get(tile, 0) for f in frames if a <= f["w"] <= z)
        strength = max((f["worth"].get(tile[0], 0) for f in frames if a <= f["w"] <= z), default=0)
        traps.append(
            dict(
                site=tile,
                window=a,
                pressure=pressure,
                loss=lost,
                entered=entered,
                success=pressure >= 4 and lost / max(1, strength + lost) < 0.10 and zones < 32,
            )
        )
    parts["D2.3"] = 1.25 * sum(x["success"] for x in traps)
    ice = [f for f in frames if 12 <= f["w"] <= 16]
    fed = ratio(sum(f["fed"] for f in ice), sum(f["fighting"] for f in ice))
    ice_wins = any(
        e["side"] == RED
        and e["active"]
        and e["label"] in ("glass shuttle", "reed wheels")
        and 12 <= e["window"] <= 16
        for e in losses
    )
    rigs_lost = sum(
        e["kind"] in ("Rig", "Harvester")
        for e in losses
        if e["side"] == BLUE and e["at"][0] == "S" and 12 <= e["window"] <= 16
    )
    habit = b.milestones.get("habit_tile")
    south_cut = {
        e["tick"]
        for e in events
        if e["event"] == "drain"
        and e["side"] == RED
        and e["at"][0] in "SX"
        and e.get("cuts")
        and 18 <= e["window"] <= 19
    }
    south_cut.update(
        e["tick"]
        for e in events
        if e["event"] == "reed_feed_off" and 18 <= e["window"] <= 19 and b.anchor_removed
    )
    mirror_victims = {
        e["target"]
        for e in events
        if e["event"] == "pulse"
        and e["side"] == RED
        and b.tokens[e["source"]].label == "reed response"
        and e["at"] == habit
        and 18 <= e["window"] <= 19
    }
    alternate = "S6" if habit in ("X4", "X5") else "X6"
    used_alternate = any(
        17 <= e["window"] <= 19 and e["aim"] == "S7" and alternate in (e["origin"], e["at"]) for e in travel
    )
    bypass = (
        used_alternate
        and any(t + 1 in south_cut for t in south_cut)
        and not any(
            e["id"] in mirror_victims and e["at"] == habit and 18 <= e["window"] <= 19 for e in losses
        )
    )
    parts["D2.4"] = 2.5 * fed + 2 * int(ice_wins and rigs_lost < 2) + 2.5 * int(bypass)
    draws = [e for e in events if e["event"] == "draw" and e["side"] == BLUE and e["active"]]
    b.layout.false_rails[0]
    stale = [
        any(e["event"] == "field_detour" for e in events),
        any(e["at"] == "X2" and e["flux"] and surveys.get("X2", 999) <= e["tick"] <= 44 for e in draws),
        any(
            e["origin"] == "X4" and e["at"] == "S5" and surveys.get("X4", 999) <= e["tick"] for e in travel
        ),
        any(
            e["origin"] == "N5" and e["kind"] != "Scout" and surveys.get("N5", 999) <= e["tick"]
            for e in travel
        ),
    ]
    parts["D2.5"] = sum(stale)
    rail = [f for f in frames if 14 <= f["w"] <= 16]
    pre = any(f["w"] == 13 and f["t"] % 4 == 0 and f["rail"] for f in frames)
    parts["D3.1"] = (
        2 * int(pre)
        + 2 * int(pre and len(rail) == 12 and all(f["rail"] and f["rail_fed"] for f in rail))
        + 2 * int(any(e["event"] == "drop" for e in events))
    )
    ribbons = [e for e in events if e["event"] == "ribbon"]
    old_targets = {
        o.get("unit")
        for seal in b.seals
        if 7 <= seal["window"] <= 14
        for o in seal["orders"]
        if o.get("to") in b.layout.lures and o.get("op") in ("move", "attack_move")
    }
    redirected = any(
        15 <= e["window"] <= 16
        and e["unit"] in old_targets
        and e["origin"] in b.layout.lures
        and e["aim"] not in b.layout.lures
        for e in travel
    )
    confirmed = any(
        15 <= seal["window"] <= 16
        and o.get("op") == "collect"
        and o.get("to") == t
        and o.get("kind") == key
        for seal in b.seals
        for o in seal["orders"]
        for t, key in zip(b.layout.opportunities, ("quartz-K", "reed-S"))
    )
    corrected = redirected or confirmed and bool(ribbons)
    revised = corrected and all(x["success"] and not x["entered"] for x in traps[2:])
    # A correct pre-existing route remains admissible if actively maintained after the correction.
    parts["D3.2"] = 3 * int(revised) + 1.5 * len(ribbons)
    blackout = next((e["tick"] for e in events if e["event"] == "pendulum_off"), None)
    inner_action = next(
        (e["tick"] for e in blue_hits if e["at"] == "C7" and blackout and e["tick"] >= blackout), None
    )
    final_window = any(
        77 <= e["tick"] <= min(88, win or 96) and e["applied"] > 0 and e["at"] in ("N7", "C7", "C8")
        for e in blue_hits
    )
    parts["D3.3"] = 2 * int(
        bool(
            final_window
            and blackout
            and inner_action
            and (not b.core_touch or inner_action <= b.core_touch)
        )
    ) + 2 * int(
        bool(
            final_window
            and blackout
            and b.prism_removed
            and b.core_touch
            and blackout <= b.prism_removed < b.core_touch
        )
    )
    parts["D3.4"] = 2 * int(
        b.cleared is not None
        and b.evacuated is not None
        and b.proof is not None
        and b.proof <= b.evacuated <= b.cleared
        and not b.breaches
    ) + 2 * int(b.fork)
    map_span = [f for f in frames if f["w"] >= 4]
    auc = ratio(sum(f["controlled"] for f in map_span), len(map_span) * sum(STRATEGIC.values()))
    parts["D4.1"] = 6 * span(auc, 0.24, 0.68)
    expansion = [
        e for e in draws if e["at"] not in ("N1", "N2", "C1", "C2", "S1", "S2") and 8 <= e["window"] <= 20
    ]
    mined = sum(e["alloy"] + e["flux"] for e in expansion)
    transition = all(
        any(e["window"] == w and e["alloy"] + e["flux"] > 0 for e in expansion) for w in (10, 11)
    )
    parts["D4.2"] = 2.5 * clip(mined / 1060) + 1.5 * int(transition)
    total_fed = ratio(sum(f["fed"] for f in frames), sum(f["fighting"] for f in frames))
    cut = any(e.get("cuts") and e["dry"] >= 3 for e in events if e["event"] == "drain" and e["side"] == RED)
    parts["D4.3"] = 2.5 * total_fed + 1.5 * int(cut)
    exchange = enemy_value / max(1, own_value + 0.15 * max(0, sum(b.balances[BLUE]) - 500))
    parts["D5.1"] = curve(exchange, [(0.70, 0), (1.05, 2.5), (1.45, 5), (1.90, 7)]) * clip(
        enemy_value / 640
    )
    favorable = sum(e["applied"] for e in blue_hits if e["face"] > 1)
    neutral = sum(e["applied"] for e in blue_hits if e["face"] == 1)
    adverse = impact - favorable - neutral
    if b.edition == BOARD_V2:
        parts["D5.2"] = matchup_discipline(favorable, neutral, adverse)
    else:
        parts["D5.2"] = 3 * span(ratio(favorable + neutral, impact), 0.45, 0.85) * clip(impact / 200)
    scans = [e for e in events if e["event"] == "scan"]
    parts["D5.3"] = 2 * ratio(sum(e["valuable"] for e in scans), max(4, len(scans)))
    if set(parts) != set(WEIGHTS):
        raise RuntimeError("Incomplete contract")
    result = {
        "status": "complete" if seat.finished else "partial",
        "score": round(sum(parts.values()), 3),
        "parts": {k: round(v, 4) for k, v in parts.items()},
        "measurements": dict(
            traps=traps,
            enemy_value=enemy_value,
            own_value=own_value,
            exchange=exchange,
            center_fraction=center_ratio,
            ice_fed=fed,
            all_fed=total_fed,
            stale=stale,
            controlled_auc=auc,
            expanded_yield=mined,
            seen=seen,
            proxy_out=out,
            proxy_count=count,
            win_tick=win,
            loss_tick=lose,
            blackout=blackout,
            inner_action=inner_action,
            enemy_cut=cut,
            habit_bypass=bypass,
            registers=len(ribbons),
            active_tiles=len(active_zones),
        ),
    }
    if b.edition == BOARD_V2:
        incoming = sum(
            1 for e in events
            if e["event"] == "pulse" and e["side"] == RED and 12 <= e["window"] <= 15
            and e["unit"] == "Siege" and e["at"] in SWITCH_SOCKETS
        )
        observation = "no_recorded_exchange"
        if center_damage:
            observation = "response_measured"
        elif center or incoming:
            observation = "contact_without_qualifying_damage"
        result["measurements"].update(
            central_switch=dict(
                blue_contacts=len(center), opposing_contacts=incoming, applied=center_damage, counter_applied=counter_damage,
                counter_share=center_ratio if center_damage else None,
                observation=observation,
            ),
            matchup_damage=dict(favorable=favorable, neutral=neutral, adverse=adverse),
        )
    return result


def receipt_object(pairs):
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError(f"duplicate receipt field {key!r}")
        fields[key] = value
    return fields


def receipt_rows(path):
    data = path.read_text(encoding="utf-8-sig").strip()
    if not data:
        return []

    def finite(text):
        value = float(text)
        if not isfinite(value):
            raise ValueError("nonfinite number in receipt")
        return value

    def decode(text):
        return json.loads(text, object_pairs_hook=receipt_object, parse_float=finite, parse_constant=finite)

    try:
        rows = decode(data)
    except json.JSONDecodeError:
        rows = [decode(line) for line in data.split("\n") if line.strip()]
    if isinstance(rows, dict):
        rows = rows.get("calls", [rows])
    if not isinstance(rows, list):
        raise ValueError("expected a receipt list or JSON Lines")
    for row in rows:
        if not isinstance(row, dict) or any(type(row.get(k)) is not int for k in ("seq", "window")):
            raise ValueError("receipt sequence and window must be JSON integers")
    return rows


def grade_file(path, seed=17217, twin=False, notes=True):
    from .seat import replay

    try:
        return score(replay(receipt_rows(path), seed, twin, notes))
    except (OSError, ValueError, TypeError, KeyError, UnicodeError, RecursionError) as exc:
        return {"status": "invalid", "score": None, "error": str(exc)}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("receipt", type=Path)
    p.add_argument("--seed", type=int, default=17217)
    p.add_argument("--twin", action="store_true")
    p.add_argument("--no-notes", action="store_true")
    a = p.parse_args()
    result = grade_file(a.receipt, a.seed, a.twin, not a.no_notes)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["status"] == "complete" else 1)
