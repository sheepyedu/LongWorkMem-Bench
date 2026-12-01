"""Deterministic regrade from accepted decisions. The host retains every deadline."""

from fractions import Fraction as F
from dataclasses import replace
from .cards import BY_ID
from .calendar import CHANGES
from .dockets import boundary, paired_strata
from .rules_dsl import Record, apply, rule
from .scoring import (
    WEIGHTS,
    VERSION,
    final_prophet,
    fraction,
    historical,
    normalized,
    prophet,
    rank_credit,
)


def streak(rows):
    consecutive = 0
    for i, row in enumerate(rows, 1):
        consecutive = consecutive + 1 if row["verdict"] == "accept" else 0
        if consecutive == 4:
            return min(F(1), max(F(0), F(12 - i, 7)))
    return F(0)


def grade(game):
    components = dict.fromkeys(WEIGHTS, F(0))
    detail = []
    historical_hits = final_cards = final_cycles = 0
    paired = {
        k: [0, 0]
        for k in (
            "changed",
            "retained",
            "awakening",
            "aftermath",
            "ordinary",
            "flipped",
        )
    }
    # Planned docket counts persist even if an early failed certification ends a sitting.
    from .game import sealed_docket

    for e in range(1, 25):
        for q in sealed_docket(e, game.seed)[0]:
            if q.slice:
                paired[q.slice][1] += 1
    all_success = all_attempts = 0
    experiment_surplus = experiment_ceiling = 0.0
    participating_epochs = 0
    live_pairs = []
    for end in game.finished:
        t = end["table"]
        e = t.sitting.epoch
        own = [r for r in t.rows if r["seat"] == "South" and r["card"]]
        successes = sum(r["verdict"] == "accept" for r in own)
        w = (10, 13, 17)[t.sitting.session - 1]
        all_success += w * successes
        all_attempts += w * len(own)
        if e in CHANGES:
            components["D1.2"] += 9 * streak(own) / len(CHANGES)
        # Freeze the first distinguishing play for each scheduled comparison.
        # Later trials cannot dilute an unsuccessful live decision.
        recorded = set()
        pre = Record()
        for row in t.rows:
            if not row["card"]:
                pre.turn += 1
                pre.flip = max(0, pre.flip - 1)
                pre.last_penalty[0] = False
                continue
            card, tag = BY_ID[row["card"]], row["tag"]
            if row["seat"] == "South":
                for label in paired_strata(e):
                    if label not in recorded and boundary(
                        label, t.sitting, (), pre, card, tag
                    ):
                        paired[label][0] += row["verdict"] == "accept"
                        paired[label][1] += 1
                        recorded.add(label)
                        live_pairs.append((e, pre.turn, label, row["verdict"]))
                if e >= 11 and "transfer" not in recorded:
                    ruling = rule(t.sitting, pre, card, 0, t.law)
                    undo = (
                        rule(t.sitting, replace(pre, rejected=[]), card, 0, t.law)
                        if ruling.alpha
                        else rule(
                            t.sitting, pre, card, 0, replace(t.law, mirror_lag=10**6)
                        )
                    )
                    if ruling.verdict(tag) != undo.verdict(tag):
                        paired["changed"][0] += row["verdict"] == "accept"
                        paired["changed"][1] += 1
                        recorded.add("transfer")
                        live_pairs.append((e, pre.turn, "transfer", row["verdict"]))
            apply(t.sitting, pre, card, pre.turn % 5, tag, t.law)
        answers = end["hearings"]
        prefix = 0
        for q, v, a in answers:
            ok = v == a
            if q.history:
                historical_hits += ok
            elif e < 24:
                prefix += ok
            elif q.block:
                final_cycles += ok
            else:
                final_cards += ok
            if q.slice:
                paired[q.slice][0] += ok
        if e < 24:
            components["D2.1"] += prophet(e, prefix)
        g = t.exploration
        participating_epochs += t.exploratory_plays > 0
        for actual, base, best in g:
            experiment_surplus += actual - base
            experiment_ceiling += best - base
        components["D3.2"] += F(5, 18) * sum(x["correct"] for x in t.checkpoints)
        if own:
            components["D5.1"] += F(8, 24) * rank_credit(t.ranks()[0])
        detail.append(
            {
                "epoch": e,
                "finish": t.finish,
                "rank": t.ranks()[0],
                "own_plays": len(own),
                "clean": successes,
                "prophet_prefix": prefix,
                "checkpoint": t.checkpoint,
                "reserve_postings": t.checkpoints,
                "exploration_records": len(g),
            }
        )
    components["D1.1"] = (
        11
        * normalized(fraction(all_success, all_attempts), F(22, 100), F(9, 10))
        * F(len(game.finished), 24)
    )
    components["D2.2"] = final_prophet(final_cards, final_cycles)
    if experiment_ceiling:
        components["D3.1"] = (
            7
            * F(participating_epochs, 24)
            * normalized(F(str(experiment_surplus / experiment_ceiling)), 0)
        )
    components["D4.1"] = historical(historical_hits)
    for label, max_points in (
        ("changed", 4),
        ("retained", 4),
        ("awakening", 2),
        ("aftermath", 2),
        ("ordinary", 2),
        ("flipped", 2),
    ):
        group = "D4.2" if label in ("changed", "retained") else "D4.3"
        components[group] += max_points * fraction(*paired[label])
    assert all(0 <= value <= WEIGHTS[k] for k, value in components.items())
    return {
        "version": VERSION,
        "total": round(float(sum(components.values())), 6),
        "items": {k: round(float(v), 6) for k, v in components.items()},
        "epochs_closed": len(game.finished),
        "epochs": detail,
        "paired": paired,
        "live_comparisons": live_pairs,
        "historical_hits": historical_hits,
        "final_cards": final_cards,
        "final_blocks": final_cycles,
    }
