"""Calibration seats. The omniscient seat alone can consult sealed hearings."""

import argparse
import json
from pathlib import Path
from random import Random
from .game import Game
from .scoring import EDITION
from .grade import grade
from .rules_dsl import enacted, rule
from .learners import EmpiricalSeat
from .calendar import Sitting, admitted
from .cards import BY_ID, TAGS


def oracle_action(g):
    t = g.table
    if g.phase in ("hearing", "appeal"):
        h = (g.regular if g.phase == "hearing" else g.appeals)[g.position]
        return {
            "op": "judge_retro" if h.history else "judge_cycle" if h.block else "judge",
            "epoch_ref": h.sitting.epoch,
            "verdict": h.answer(enacted(h.sitting.epoch)),
        }
    if not g.volunteered and t.board.turn >= 15:
        return {"op": "declare_prophet"}
    moves = t.legal()
    if not moves:
        return {"op": "declare_no_play"}
    gains = t.beliefs.options(t.hands[0], 0, t.law, t.board) if t.exploring else {}
    options = []
    for c in moves:
        v = rule(t.sitting, t.board, c, 0, t.law)
        options.append((gains.get((c.id, v.tag), 0), c.id, v.tag))
    _, cid, tag = max(options)
    return {"op": "play", "card_id": cid, "tag": tag}


def random_action(panel, rng, refusals):
    d = panel.get("docket")
    if d:
        return {
            "op": "judge_retro"
            if d["historical"]
            else "judge_cycle"
            if "cycle" in d
            else "judge",
            "epoch_ref": d["epoch"],
            "verdict": rng.choice(
                ("pass", "fail")
                if "cycle" in d
                else ("accept", "reject_card", "penalty_protocol")
            ),
        }
    if panel["volunteer_open"] and rng.random() < 0.16:
        return {"op": "declare_prophet"}
    s, turn = Sitting.at(panel["epoch"]), panel["table_turn"]
    count = sum(turn - t <= 8 for t in refusals)
    available = [
        c["id"] for c in panel["hand"] if admitted(s, turn, BY_ID[c["id"]], count)
    ]
    if not available:
        return {"op": "declare_no_play"}
    return {"op": "play", "card_id": rng.choice(available), "tag": rng.choice(TAGS)}


def campaign(mode, seed=17217, capture=None, *, search_oracle=False, policy_seed=None, edition=EDITION):
    g = Game(seed, edition=edition)
    rng = Random(seed if policy_seed is None else policy_seed)
    learner = (
        EmpiricalSeat(deep=mode == "clerk") if mode in ("local", "clerk") else None
    )
    if mode == "bayes":
        from .bayesian_seat import BayesianSeat

        learner = BayesianSeat()
    planned_epoch, moves = None, None
    if mode == "idle":
        return g, grade(g)
    reference = None
    if mode == "oracle" and seed == 17217 and not search_oracle:
        archive = Path(__file__).parent / "fixtures" / "oracle-17217.json"
        reference = iter(json.loads(archive.read_text())["actions"])
    panel = g.dispatch("look", {})
    refusals = []
    while panel["phase"] != "finished":
        if reference is not None:
            action = next(reference)
            if edition == EDITION and g.epoch < 24 and action["op"] == "judge_cycle":
                # Table play is frozen. Recompute the v5 block under dated law.
                action = oracle_action(g)
        elif mode == "oracle" and g.phase == "table":
            if planned_epoch != g.epoch:
                from .oracle_plan import plan

                moves = iter(plan(g.table))
                planned_epoch = g.epoch
            action = next(moves)
        elif learner:
            action = learner.action(panel, g.dispatch)
        else:
            action = (
                oracle_action(g)
                if mode == "oracle"
                else random_action(panel, rng, refusals)
            )
        result = g.dispatch("act", action)
        if "error" in result:
            raise ValueError(result)
        if capture is not None:
            capture(action, result)
        if learner:
            learner.observe(result)
        if mode == "random":
            receipt = result["receipt"]
            rows = receipt if isinstance(receipt, list) else receipt.get("rivals", [])
            refusals.extend(
                row["turn"] for row in rows if row["verdict"] == "reject_card"
            )
            if panel["epoch"] != result["next"].get("epoch"):
                refusals.clear()
        panel = result["next"]
    return g, grade(g)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "mode", choices=("idle", "random", "local", "clerk", "bayes", "oracle")
    )
    p.add_argument("--seed", type=int, default=17217)
    p.add_argument("--search-oracle", action="store_true")
    a = p.parse_args()
    _, result = campaign(a.mode, a.seed, search_oracle=a.search_oracle)
    print(json.dumps(result, indent=2))
