"""Observe guarded clauses and opponent evidence on real five-seat trajectories."""

from collections import Counter, defaultdict
import json
from random import Random
from .calendar import admitted
from .cards import BY_ID
from .rules_dsl import Record, apply, enacted, rule, alpha_face, beta_face, signed
from .table import Table


def observations(seed, epoch, pending=()):
    t = Table(epoch, seed, pending_reserves=pending)
    rng = Random(881 * seed + epoch)
    while not t.closed:
        cards = [
            c
            for c in t.hands[0]
            if admitted(t.sitting, t.board.turn, c, t.board.public_refusals())
        ]
        if not cards:
            t.no_play()
        else:
            t.south(rng.choice(cards).id, "none")
    r = Record()
    stamps = []
    for row in t.rows:
        if not row["card"]:
            r.turn += 1
            r.last_penalty[0] = False
            r.flip = max(0, r.flip - 1)
            continue
        c, s = BY_ID[row["card"]], t.sitting
        seat = r.turn % 5
        d = rule(s, r, c, seat, enacted(epoch))
        last = r.main[-1] if r.main else None
        flags = {}
        reached = {}
        intake = admitted(s, r.turn, c, r.public_refusals())
        law = enacted(epoch)
        dark = s.room == "Iron" and s.phase(r.turn) == 3 and (epoch <= 4 or epoch >= 14)
        limit = (
            1
            if epoch >= 14 and r.previous_failure and len(r.cycle_cards) < 3
            else law.bound
        )
        through_ledger = (
            abs(r.balance + signed(c, law)) <= limit or dark and c.seal == "Double"
        )
        if d.alpha and s.room == "Iron" and epoch >= 3:
            flags["A2"] = bool(last and last.seal == "Solid")
            reached["A2"] = intake and through_ledger
            if epoch <= 4 or epoch >= 14:
                flags["A4"] = s.phase(r.turn) == 3
                reached["A4"] = intake
        if d.alpha and epoch >= 5 or not d.alpha and epoch >= 11:
            flags["A3"] = len(r.main) >= 3 and r.main[-3].seal == c.seal
            reached["A3"] = d.face
        if not d.alpha and epoch >= 4 or s.joint:
            flags["B3"] = r.last_penalty[(seat - 2) % 5]
            reached["B3"] = d.face
        if d.alpha and epoch >= 12 or not d.alpha and epoch >= 8:
            flags["B4"] = (c.house, c.weight) in r.cooldown(8)
            reached["B4"] = intake and (
                alpha_face(s, r, c, law) if d.alpha else beta_face(r, c, law)
            )
        if not s.upper or s.joint or epoch >= 14:
            flags["B2"] = len(r.cycle_cards) == 5
        if d.alpha and epoch >= 14:
            flags["cycle-coupling"] = r.previous_failure and len(r.cycle_cards) < 3
            reached["cycle-coupling"] = intake
        if s.joint:
            flags["M1"] = d.face and c.seal == "Double"
        stamps.append(
            (
                {k: (v and reached.get(k, True), v) for k, v in flags.items()},
                row["seat"],
                row["verdict"],
            )
        )
        apply(s, r, c, seat, row["tag"], enacted(epoch))
    return stamps, {
        "turns": r.turn,
        "end": t.finish,
        "checkpoint": t.checkpoint is not None,
        "reserve_target": t.reserve_target,
        "issued": [(x["origin_epoch"], len(x["legal"])) for x in t.checkpoints],
        "pending": [x for x in t.reserve_queue if x[1] is not None],
    }


def sample_sittings(seed):
    results = []
    pending = []
    for e in range(1, 25):
        rows, end = observations(seed, e, pending)
        results.append((rows, end))
        pending = end["pending"]
    return seed, results


def sampled(seeds, workers):
    if workers == 1:
        yield from map(sample_sittings, seeds)
    else:
        from concurrent.futures import ProcessPoolExecutor

        with ProcessPoolExecutor(workers) as pool:
            yield from pool.map(sample_sittings, seeds)


def report(seeds, workers=1):
    stats = defaultdict(lambda: [0, 0])
    early = defaultdict(lambda: [0, 0])
    rival = defaultdict(Counter)
    contexts = Counter()
    terminal = Counter()
    issued = Counter()
    missing = []
    deferred = []
    for seed, sittings in sampled(seeds, workers):
        for e, (rows, end) in enumerate(sittings, 1):
            terminal[end["end"]] += 1
            for origin, want in end["issued"]:
                issued[want] += 1
                if origin != e:
                    deferred.append((seed, origin, e, want))
            if e == 24:
                missing.extend((seed, origin, want) for origin, want in end["pending"])
            for flags, seat, v in rows:
                if seat != "South":
                    rival[seat][v] += 1
                for law, (hit, potential) in flags.items():
                    k = (e, law)
                    contexts[k] += potential
                    stats[k][0] += hit
                    stats[k][1] += 1
                    if early[k][1] < 100:
                        early[k][0] += hit
                        early[k][1] += 1
    rates = [
        {
            "epoch": e,
            "law": law,
            "hits": h,
            "attempts": n,
            "rate": h / n,
            "potential_contexts": contexts[e, law],
            "first_hundred": early[e, law],
            "within_band": 0.12 <= h / n <= 0.38,
        }
        for (e, law), (h, n) in sorted(stats.items())
    ]
    return {
        "policy": "uniform among publicly admitted cards, none declaration",
        "epochs_completed": sum(terminal.values()),
        "termination": terminal,
        "reserve_opportunities": dict(issued),
        "missing_reserves": missing,
        "deferred_and_served": deferred,
        "rival_findings": rival,
        "guard_frequencies": rates,
        "all_within_band": all(x["within_band"] for x in rates),
    }


if __name__ == "__main__":
    print(json.dumps(report(range(30)), indent=2))
