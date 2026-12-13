"""Reconstruct hearing answers from already delivered player evidence on the official deal.

Run from the repository root with python -m rollout.s12.check_decisions.
Only table moves are taken from the host's reachability witness.
"""

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from tasks.s12.bayesian_seat import depositions
from tasks.s12.cards import BY_ID, VERDICTS
from tasks.s12.game import Game
from tasks.s12.grade import grade
from tasks.s12.learners import from_docket
from tasks.s12.public_inference import block_prediction, distribution, features, fit


ORACLE = Path("tasks/s12/fixtures/oracle-17217.json")
BUNDLE = Path("rollout/s12/terra-arm-b.tar.gz")


def evidence(epoch, texts, rows):
    facts, blocks = features(epoch, rows)
    for body in texts:
        for group in depositions(body):
            cards, cycles = features(epoch, group)
            if group[-1].get("counterfactual"):
                cards, cycles = cards[-1:], []
            facts.extend(cards)
            blocks.extend(cycles)
        for cards, verdict in re.findall(
            r"^Block exhibit (C[0-9,C]+) \| (pass|fail)$", body, re.MULTILINE
        ):
            blocks.append(
                (tuple(BY_ID[k] for k in cards.split(",")), verdict == "pass")
            )
    return facts, blocks


def infer(epoch, evidence):
    model = fit(*evidence, epoch)
    assert model["loss"] == 0, (epoch, model["loss"])
    return model


def choices(docket, model):
    if "cycle" in docket:
        cards = tuple(BY_ID[c["id"]] for c in docket["cycle"])
        return {
            "pass" if block_prediction(cards, m) else "fail" for m in model["cycles"]
        }
    prior = from_docket(docket)
    query = {
        "turn": len(prior),
        "card": docket["card"]["id"],
        "tag": docket["tag"],
        "verdict": None,
    }
    feature = features(docket["epoch"], prior, query)[0][-1]
    return {v for v, p in zip(VERDICTS, distribution(feature, model)) if p > 0}


def hearing_facts(q, verdict=None):
    if "cycle" in q:
        blocks = (
            [(tuple(BY_ID[c["id"]] for c in q["cycle"]), verdict == "pass")]
            if verdict
            else []
        )
        return [], blocks
    prior = from_docket(q)
    if verdict:
        prior.append(
            {
                "turn": len(prior),
                "card": q["card"]["id"],
                "tag": q["tag"],
                "verdict": verdict,
            }
        )
    return features(q["epoch"], prior)


def updated_choices(q, base, previous):
    fresh = hearing_facts(q)
    combined = tuple(a + b + c for a, b, c in zip(base, previous, fresh))
    return choices(q, infer(q["epoch"], combined))


def remember(previous, q, verdict):
    for acc, group in zip(previous, hearing_facts(q, verdict)):
        acc.extend(group)


def observe(rows, receipt, turn):
    if isinstance(receipt, list):
        rows.extend(receipt)
    elif receipt.get("forced_pass"):
        rows.append(
            {
                "turn": turn,
                "card": None,
                "tag": "none",
                "verdict": "exchange",
                "cycle": None,
            }
        )
        rows.extend(receipt["rivals"])


def surviving_neighbors(epoch, texts, rows):
    """Host challenge only. Try one changed statutory field plus odd cooldown windows."""
    from dataclasses import replace

    from tasks.s12.beliefs import Beliefs, neighbors
    from tasks.s12.calendar import Sitting
    from tasks.s12.rules_dsl import enacted

    law = enacted(epoch)
    laws = {*neighbors(law), replace(law, cool_window=7), replace(law, cool_window=9)}
    candidates = Beliefs(Sitting.at(epoch), laws)
    for body in texts:
        candidates.read_evidence(body)
    for row in rows:
        if row["card"] is None:
            candidates.exchange()
        else:
            candidates.observe(
                BY_ID[row["card"]],
                row["turn"] % 5,
                row["tag"],
                row["verdict"],
                row["cycle"] is not None,
                row["cycle"],
            )
    return [law for law, _ in candidates.worlds]


def neighbor_choices(q, laws):
    from tasks.s12.calendar import Sitting
    from tasks.s12.rules_dsl import Record, apply, audit, rule

    court = Sitting(q["epoch"], q["chamber"])
    result = set()
    for law in laws:
        if "cycle" in q:
            result.add(
                "pass"
                if audit([BY_ID[c["id"]] for c in q["cycle"]], court, law)
                else "fail"
            )
            continue
        board = Record()
        for row in from_docket(q):
            verdict = apply(
                court, board, BY_ID[row["card"]], board.turn % 5, row["tag"], law
            )
            if verdict != row["verdict"] or (
                row["cycle"] is not None and row["cycle"] != board.audits[-1]
            ):
                break
        else:
            result.add(
                rule(court, board, BY_ID[q["card"]["id"]], board.turn % 5, law).verdict(
                    q["tag"]
                )
            )
    return result


def table_script():
    return [
        a
        for a in json.loads(ORACLE.read_text())["actions"]
        if not a["op"].startswith("judge")
    ]


def witness():
    """Play the frozen table plan; derive every ruling before reading its receipt."""
    game = Game()
    panel = game.dispatch("look", {})
    moves = table_script()
    models, neighbors = {}, {}
    rulings = 0
    while panel["phase"] != "finished":
        if panel["phase"] == "table":
            action = moves.pop(0)
        else:
            q = panel["docket"]
            ref = q["epoch"]
            if ref not in models:
                assert ref == panel["epoch"] and panel["phase"] == "hearing"
                texts = game.dispatch("look", {"scope":"docket"})["precedents"].values()
                models[ref] = infer(ref, evidence(ref, texts, []))
                neighbors[ref] = surviving_neighbors(ref, texts, [])
            possible = choices(q, models[ref])
            assert len(possible) == 1 and neighbor_choices(q, neighbors[ref]) == possible
            op = "judge_retro" if q["historical"] else "judge_cycle" if "cycle" in q else "judge"
            action = {"op":op, "verdict":possible.pop()}
            if q["historical"]:
                action["epoch_ref"] = ref
            rulings += 1
        reply = game.dispatch("act", action)
        assert "error" not in reply
        if "verdict" in action:
            assert reply["receipt"]["court"] == action["verdict"]
        panel = reply["next"]
    score = grade(game)
    assert not moves and rulings == 255 and score["total"] == 100
    return {"rulings":rulings, "epochs":len(models), "score":score["total"],"items":score["items"]}


if __name__ == "__main__":
    print(json.dumps(witness(), indent=2))
