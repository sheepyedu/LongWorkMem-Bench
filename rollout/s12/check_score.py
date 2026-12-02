"""Cross-check the official score arithmetic, docket binding and malformed filings."""

import json
import tarfile
from collections import Counter, defaultdict
from dataclasses import replace

from tasks.s12.calendar import CHANGES
from tasks.s12.cards import BY_ID
from tasks.s12.dockets import boundary, paired_strata
from tasks.s12.game import Game
from tasks.s12.grade import grade
from tasks.s12.rules_dsl import Record, apply, rule

from .check_decisions import BUNDLE, ORACLE


def scale(x, floor, ceiling=1):
    return max(0, min(1, (x - floor) / (ceiling - floor)))


def check(g):
    pts = Counter()
    paired = defaultdict(list)
    clean, attempts, progress, potential = 0, 0, 0, 0
    active = 0
    history, cards, blocks, reserves = [], [], [], []
    for e, end in enumerate(g.finished, 1):
        t = end["table"]
        assert t.sitting.epoch == e
        own = [
            r["verdict"] == "accept"
            for r in t.rows
            if r["seat"] == "South" and r["card"]
        ]
        w = (1, 1.3, 1.7)[(e - 1) // 8]
        clean += w * sum(own)
        attempts += w * len(own)
        if e in CHANGES:
            first = next((i for i in range(4, len(own) + 1) if all(own[i - 4 : i])), 12)
            pts["D1.2"] += 9 / len(CHANGES) * scale(12 - first, 0, 7)
        regular = [(q, v) for q, v, _ in end["hearings"] if not q.history]
        appeals = [(q, v) for q, v, _ in end["hearings"] if q.history]
        assert [q for q, v in regular] == list(end["regular"][: len(regular)])
        assert [q for q, v in appeals] == list(end["appeals"])
        matches = []
        for i, q in enumerate(end["regular"]):
            correct = i < len(regular) and regular[i][1] == q.answer(t.law)
            if i < len(regular):
                matches.append(correct)
            if q.slice:
                paired[q.slice].append(correct)
            if e == 24:
                (blocks if q.block else cards).append(correct)
        if e < 24:
            assert all(matches[:-1])
            weight = (0.75, 0.95, 1.2)[(e - 1) // 8]
            pts["D2.1"] += weight * (
                1 if sum(matches) == 9 else max(0, sum(matches) / 18 - 0.15)
            )
        for q, v in appeals:
            original = g.finished[q.sitting.epoch - 1]["table"].law
            history.append(q.answer(original) == v)
        active += t.exploratory_plays > 0
        for actual, mean, best in t.exploration:
            assert 0 <= actual <= best <= 1 and 0 <= mean <= best + 1e-12
            progress += actual - mean
            potential += best - mean
        for x in t.checkpoints:
            assert x["origin_epoch"] not in [origin for origin, _ in reserves]
            if x["decision"] == "play":
                row = next(r for r in t.rows if r["turn"] == x["turn"])
                hit = row["card"] in x["legal"]
            else:
                hit = x["decision"] == "declare_no_play" and not x["legal"]
            assert bool(hit) == x["correct"]
            reserves.append((x["origin_epoch"], hit))
        records = list(zip(map(len, t.hands), t.penalties))
        rank = sum(r < records[0] for r in records)
        if own:
            pts["D5.1"] += (1, 0.7, 0.4, 0.15, 0)[rank] / 3
        pre, seen = Record(), set()
        for r in t.rows:
            assert r["turn"] == pre.turn
            if not r["card"]:
                pre.turn += 1
                pre.flip = max(0, pre.flip - 1)
                pre.last_penalty[0] = False
                continue
            c, tag = BY_ID[r["card"]], r["tag"]
            if r["seat"] == "South":
                eligible = [
                    k
                    for k in paired_strata(e)
                    if boundary(k, t.sitting, (), pre, c, tag)
                ]
                if e >= 11:
                    orig = rule(t.sitting, pre, c, 0, t.law)
                    cf = (
                        (replace(pre, rejected=[]), t.law)
                        if orig.alpha
                        else (pre, replace(t.law, mirror_lag=1000000))
                    )
                    if rule(t.sitting, cf[0], c, 0, cf[1]).verdict(tag) != orig.verdict(
                        tag
                    ):
                        eligible.append("transfer")
                for label in set(eligible) - seen:
                    paired["changed" if label == "transfer" else label].append(
                        r["verdict"] == "accept"
                    )
                seen.update(eligible)
            assert apply(t.sitting, pre, c, pre.turn % 5, tag, t.law) == r["verdict"]
    assert (
        len(g.finished) == 24
        and len(history) == 18
        and len(cards) == 24
        and len(blocks) == 6
    )
    pts["D1.1"] = 11 * scale(clean / attempts, 0.22, 0.90)
    pts["D2.2"] = 10 * scale(sum(cards) / 24, 0.35) + 4 * scale(sum(blocks) / 6, 0.5)
    pts["D3.1"] = 7 * (active / 24) * scale(progress / potential, 0) if potential else 0
    pts["D3.2"] = 5 * sum(hit for _, hit in reserves) / 18
    pts["D4.1"] = 8 * scale(sum(history) / 18, 0.35)
    for k, rows in paired.items():
        is_change = k in ("changed", "retained")
        pts["D4.2" if is_change else "D4.3"] += (
            (4 if is_change else 2) * sum(rows) / len(rows)
        )
    scored = grade(g)
    independent = {k: round(pts[k], 6) for k in scored["items"]}
    assert (
        independent == scored["items"]
        and round(sum(pts.values()), 6) == scored["total"]
    )
    return {
        "components": independent,
        "total": scored["total"],
        "matched_reserves": len(reserves),
        "paired": {k: [sum(v), len(v)] for k, v in sorted(paired.items())},
    }


def replay(actions, negatives=False):
    g = Game()
    tested = set()
    for tool, args in actions:
        phase = g.phase
        if negatives and tool == "act" and phase not in tested:
            card_id = g.look()["hand"][0]["id"] if phase == "table" else None
            bad = {
                "table": [
                    {"op": "play", "card_id": "X"},
                    {"op": "play", "card_id": card_id, "tag": "X"},
                ],
                "hearing": [
                    {"op": "judge", "verdict": " accept "},
                    {"op": "judge", "verdict": ["accept"]},
                    {"op": "judge_retro", "verdict": "accept"},
                ],
                "appeal": [
                    {"op": "judge_retro", "verdict": "accept", "epoch_ref": v}
                    for v in (
                        None,
                        True,
                        24,
                        str(g.question()["epoch"]) if phase == "appeal" else "1",
                        0,
                    )
                ],
            }
            panel = g.dispatch("look", {})
            pos = g.position
            for a in bad[phase]:
                assert "error" in g.dispatch("act", a)
                assert g.position == pos and g.dispatch("look", {}) == panel
            tested.add(phase)
        g.dispatch(tool, args)
    if negatives:
        assert tested == {"table", "hearing", "appeal"}
    return check(g)


if __name__ == "__main__":
    with tarfile.open(BUNDLE) as bundle:
        rows = [
            json.loads(x) for x in bundle.extractfile("s12-terra/trace/tools.jsonl")
        ]
    print(
        json.dumps(
            {
                "terra": replay([(r["tool"], r["args"]) for r in rows]),
                "reference": replay(
                    [("act", a) for a in json.loads(ORACLE.read_text())["actions"]],
                    True,
                ),
            },
            indent=2,
        )
    )
