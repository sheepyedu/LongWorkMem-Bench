"""Reconstruct hearing answers from already delivered player evidence on the official deal.

Run from the repository root with python -m rollout.s12.check_decisions.
Only table moves are taken from the host's reachability witness.
"""

import json
import re
import tarfile
from collections import Counter, defaultdict
from pathlib import Path

from tasks.s12.bayesian_seat import depositions
from tasks.s12.cards import BY_ID, VERDICTS
from tasks.s12.game import Game
from tasks.s12.grade import grade
from tasks.s12.learners import from_docket
from tasks.s12.public_inference import block_prediction, distribution, features, fit

from .replay_public import verify

ORACLE = Path("tasks/s12/fixtures/oracle-17217.json")
BUNDLE = Path("rollout/s12/terra-arm-b.tar.gz")
DELAY = {5, 7, 12, 22}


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


def witness(delay, read_before_extra_play=True):
    g = Game()
    panel = g.dispatch("look", {})
    moves = table_script()
    original_answers = (
        iter(
            a["verdict"]
            for a in json.loads(ORACLE.read_text())["actions"]
            if a["op"].startswith("judge")
        )
        if not delay
        else None
    )
    published = set()
    rows, models = defaultdict(list), {}
    counts, reads = Counter(), 0
    ambiguous = []
    neighbors_by_epoch, neighbor_conflicts = {}, []
    bases, prior = {}, defaultdict(lambda: ([], []))
    courts = {}
    while panel["phase"] != "finished":
        epoch, turn = panel["epoch"], panel["table_turn"]
        published.update(panel["new_files"])

        courts[epoch] = (panel["chamber"], panel["topology"])

        def study(epoch=epoch):
            nonlocal reads
            names = sorted(p for p in published if f"/E{epoch:02}-" in p)
            texts = [
                g.dispatch("archive", {"op": "read", "path": p})["text"] for p in names
            ]
            reads += len(names)
            return texts

        if panel["phase"] == "table":
            a = moves.pop(0)
            if a["op"] == "declare_prophet" and epoch in DELAY and delay and turn == 10:
                if read_before_extra_play:
                    study()
                moves.insert(1, a)
                a = moves.pop(0)
        else:
            q = panel["docket"]
            ref = q["epoch"]
            if ref not in models:
                assert ref == epoch
                texts = study()
                bases[ref] = evidence(ref, texts, rows[ref])
                if delay:
                    neighbors_by_epoch[ref] = surviving_neighbors(ref, texts, rows[ref])
                models[ref] = infer(ref, bases[ref])
            possible = choices(q, models[ref])
            idx = counts[epoch, panel["phase"]] + 1
            if len(possible) != 1:
                updated = updated_choices(q, bases[ref], prior[ref])
                ambiguous.append(
                    {
                        "epoch": epoch,
                        "number": idx,
                        "turn": turn,
                        "at_entry": sorted(possible),
                        "at_question": sorted(updated),
                    }
                )
                for old in reversed(range(1, ref)):
                    if courts[old] == courts[ref]:
                        joint = tuple(a + b for a, b in zip(bases[ref], bases[old]))
                        carried = updated_choices(q, joint, prior[ref])
                        ambiguous[-1].update(
                            prior_comparable=old, if_carried=sorted(carried)
                        )
                        break
                possible = updated
                if delay:
                    raise AssertionError(ambiguous[-1])
            if delay:
                predictions = neighbor_choices(q, neighbors_by_epoch[ref])
                if predictions != possible:
                    neighbor_conflicts.append(
                        (epoch, idx, sorted(predictions), sorted(possible))
                    )
            op = (
                "judge_retro"
                if q["historical"]
                else "judge_cycle"
                if "cycle" in q
                else "judge"
            )
            fallback = next(original_answers) if original_answers is not None else None
            if len(possible) == 1:
                verdict = possible.pop()
            else:
                # Original timing only: continue past ambiguity to inspect the rest.
                verdict = fallback
            a = {"op": op, "verdict": verdict}
            if q["historical"]:
                a["epoch_ref"] = ref
            counts[epoch, panel["phase"]] += 1
        res = g.dispatch("act", a)
        assert "error" not in res, (epoch, a, res)
        if "verdict" in a:
            assert a["verdict"] == res["receipt"]["court"], (epoch, a)
            remember(prior[ref], q, res["receipt"]["court"])
        observe(rows[epoch], res["receipt"], turn)
        panel = res["next"]
    assert not moves and sum(counts.values()) == 255
    scored = grade(g)
    if read_before_extra_play:
        assert scored["total"] == 100
    else:
        assert round(scored["total"] - scored["items"]["D3.1"], 6) == 93
    return {
        "grade": scored["items"],
        "total": scored["total"],
        "hearings": sum(counts.values()),
        "actions": sum(tool == "act" for _, _, tool, _, _ in g.journal),
        "archive_reads": reads,
        "unresolved": ambiguous,
        "neighbor_conflicts": neighbor_conflicts if delay else None,
    }


def actual():
    original = verify(BUNDLE)
    with tarfile.open(BUNDLE) as archive:
        trace = [
            json.loads(line)
            for line in archive.extractfile("s12-terra/trace/tools.jsonl")
        ]
    g = Game()
    panels = g.dispatch("look", {})
    published, models, rows = set(), {}, defaultdict(list)
    outcomes = Counter()
    ambiguous, still_open = [], []
    bases, prior = {}, defaultdict(lambda: ([], []))
    courts = {}
    for entry in trace:
        epoch, turn, args = entry["epoch"], entry["turn"], entry["args"]
        published.update(panels["new_files"])
        if panels["phase"] != "finished":
            courts[epoch] = (panels["chamber"], panels["topology"])
        if (
            entry["tool"] == "act"
            and args.get("op", "").startswith("judge")
            and "error" not in entry["result"]
        ):
            q = panels["docket"]
            ref = q["epoch"]
            if ref not in models:
                # Passive copy of files a seat could read; inspecting must not change its score.
                names = sorted(p for p in published if f"/E{ref:02}-" in p)
                texts = [
                    g.service(
                        {
                            "command": "seat",
                            "tool": "archive",
                            "args": {"op": "read", "path": p},
                            "epoch": epoch,
                            "turn": turn,
                        }
                    )["text"]
                    for p in names
                ]
                bases[ref] = evidence(ref, texts, rows[ref])
                models[ref] = infer(ref, bases[ref])
            possible = choices(q, models[ref])
            correct = entry["result"]["receipt"]["court"]
            assert correct in possible
            if len(possible) != 1:
                ambiguous.append(entry["index"])
                updated = updated_choices(q, bases[ref], prior[ref])
                assert correct in updated
                if len(updated) != 1:
                    still_open.append(
                        {
                            "call": entry["index"],
                            "epoch": epoch,
                            "reference": ref,
                            "choices": sorted(updated),
                            "filed": args["verdict"],
                            "court": correct,
                        }
                    )
                    for old in reversed(range(1, ref)):
                        if courts[old] == courts[ref]:
                            old_texts = [
                                g.service(
                                    {
                                        "command": "seat",
                                        "tool": "archive",
                                        "args": {"op": "read", "path": p},
                                        "epoch": epoch,
                                        "turn": turn,
                                    }
                                )["text"]
                                for p in sorted(published)
                                if f"/E{old:02}-" in p
                            ]
                            old_facts = evidence(old, old_texts, rows[old])
                            joint = tuple(a + b for a, b in zip(bases[ref], old_facts))
                            carried = updated_choices(q, joint, prior[ref])
                            still_open[-1].update(
                                prior_comparable=old, if_carried=sorted(carried)
                            )
                            assert correct in carried
                            break
            remember(prior[ref], q, correct)
            outcomes["correct" if args["verdict"] == correct else "incorrect"] += 1
        result = g.dispatch(entry["tool"], args)
        assert result == entry["result"]
        if entry["tool"] == "act" and "next" in result:
            observe(rows[epoch], result["receipt"], turn)
            panels = result["next"]
    return {
        "calls": len(trace),
        "grade": original["items"],
        "total": original["total"],
        "submitted": dict(outcomes),
        "unresolved_at_entry": ambiguous,
        "unresolved_at_question": still_open,
    }


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "original": witness(False),
                "timely": witness(True),
                "timely_without_early_reads": witness(True, False),
                "terra": actual(),
            },
            indent=2,
        )
    )
