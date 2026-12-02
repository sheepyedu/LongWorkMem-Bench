"""Check evidence present immediately before each actual filed ruling."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from tasks.s12.game import Game
from tasks.s12.native_run import write

from .check_decisions import (
    choices,
    evidence,
    infer,
    observe,
    remember,
    updated_choices,
)


def inspect(root):
    historical = json.loads((root / "grade.json").read_text())["version"] == "s12-namelesslaw-v3"
    game = Game(replay_v3=historical)
    meta = json.loads((root / "manifest.json").read_text())
    turns = {t["first_call"]: t["epoch"] for t in meta["turns"]}
    shown, models, prior = set(), {}, defaultdict(lambda: ([], []))
    logs, courts, findings = defaultdict(list), {}, []
    panel = game.look()
    for line in (root / "trace/tools.jsonl").open():
        r = json.loads(line)
        epoch, turn, idx = r["epoch"], r["turn"], r["index"]
        if idx in turns:
            game.assigned_epoch = turns[idx]
        shown.update(panel.get("new_files", []))
        if "topology" in panel:
            courts[epoch] = (panel["chamber"], panel["topology"])

        def context(ref, epoch=epoch, turn=turn):
            names = tuple(sorted(p for p in shown if f"/E{ref:02}-" in p))
            cache = ref, names, len(logs[ref])
            if cache not in models:
                texts = [
                    game.service(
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
                if not historical and ref == epoch and panel["phase"] == "hearing":
                    texts.extend(game.hearing_precedents().values())
                ev = evidence(ref, texts, logs[ref])
                models[cache] = ev, infer(ref, ev)
            return models[cache]

        a, result = r["args"], r["result"]
        if (
            r["tool"] == "act"
            and isinstance(result.get("receipt"), dict)
            and "court" in result["receipt"]
        ):
            q = panel["docket"]
            ref = q["epoch"]
            data, fitted = context(ref)
            possible = choices(q, fitted)
            at_entry = sorted(possible)
            if len(possible) != 1:
                possible = updated_choices(q, data, prior[ref])
            native = sorted(possible)
            old = None
            if len(possible) != 1:
                for past in reversed(range(1, ref)):
                    if courts[past] == courts[ref]:
                        old = past
                        additional, _ = context(past)
                        joint = tuple(x + y for x, y in zip(data, additional))
                        possible = updated_choices(q, joint, prior[ref])
                        break
            truth = result["receipt"]["court"]
            assert truth in possible, (idx, truth, possible)
            findings.append(
                dict(
                    index=idx,
                    epoch=epoch,
                    ref=ref,
                    turn=turn,
                    op=a["op"],
                    filed=a["verdict"],
                    court=truth,
                    at_entry=at_entry,
                    at_question=native,
                    previous_comparable=old,
                    survivors=sorted(possible),
                )
            )
            remember(prior[ref], q, truth)
        assert result == game.dispatch(r["tool"], a), idx
        if r["tool"] == "act" and "next" in result:
            observe(logs[epoch], result["receipt"], turn)
            panel = result["next"]
    assert game.phase == "finished"
    return findings


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    write(args.run / "hearing-evidence.json", inspect(args.run))
