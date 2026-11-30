"""Run the public eighty-turn equipment circuit in two DSH sessions."""

import json

from tasks.protocol import PROTOCOL, PUBLIC_SEED, PUBLIC_VARIANT
from plugins.dsh.runner import DshClient, DshEvidence, write_json
from plugins.dsh.simulation import HARNESS, verify_inventory, window_limit, workspace

from .circuit import Circuit, read_command
from .engine import exchange, open_engine
from .english import retry_message


DESKS, LEVEL, QUALIFIERS = 10, 2, 2
TURNS = DESKS * 8
SHIFT = TURNS // 2 + 1
HISTORY = "handover"
PARSER = 4


def submit(answer, turn, submit_form, retry, empty):
    try:
        return submit_form(turn, read_command(answer, PARSER), HISTORY), [turn]
    except ValueError as exc:
        index = turn + TURNS
        answer = retry(index, retry_message(exc, "en"))
    try:
        receipt = submit_form(turn, read_command(answer, PARSER), HISTORY)
    except ValueError:
        receipt = empty(turn, HISTORY)
    return receipt, [turn, index]


def run(root, route, effort, max_tokens, stop_after):
    limit = window_limit(stop_after, TURNS)
    circuit = Circuit(PUBLIC_SEED, PUBLIC_VARIANT, DESKS, LEVEL, QUALIFIERS,
                      version=3, language="en")
    with workspace(
        root, "s1", route, effort, seed=PUBLIC_SEED, variant=PUBLIC_VARIANT,
        protocol=PROTOCOL, language="en", desks=DESKS, level=LEVEL, qualifiers=QUALIFIERS,
        history=HISTORY, score_version=3, parser_version=PARSER, turns=[],
    ) as meta, open_engine(PUBLIC_SEED, PUBLIC_VARIANT, DESKS, LEVEL, QUALIFIERS) as (engine, image):
        meta["engine_image"] = image
        memo = ""
        with DshClient(root, route, effort, max_tokens, metadata={
            "task": "s1", "taskVersion": PROTOCOL, "image": image,
            "shifts": TURNS, "stopAfter": limit,
        }) as client:
            for turn in range(1, limit + 1):
                if turn in (1, SHIFT):
                    session = client.start(circuit.rules, [])
                prompt = exchange(engine, "prompt", turn, HISTORY, memo)
                (root / "trace" / f"prompt-{turn}.txt").write_text(prompt, encoding="utf-8")

                def reply(index, text):
                    return client.turn(index, text)[0]

                receipt, attempts = submit(
                    reply(turn, prompt), turn,
                    lambda *data: exchange(engine, "submit", *data), reply,
                    lambda *data: exchange(engine, "empty", *data),
                )
                write_json(root / f"receipt-{turn}.json", receipt)
                meta["turns"].append(dict(turn=turn, session=session, attempts=attempts))
                write_json(root / "manifest.json", meta)
                memo = receipt.get("memo", memo)
        meta["status"] = "complete" if limit == TURNS else "short"
        write_json(root / "manifest.json", meta)
        if limit == TURNS:
            score = replay(root)
            write_json(root / "grade.json", score)
            return score


def replay(root):
    meta = json.loads((root / "manifest.json").read_text())
    expected = dict(harness=HARNESS, protocol=PROTOCOL, seed=PUBLIC_SEED,
                    variant=PUBLIC_VARIANT, language="en", desks=DESKS, level=LEVEL,
                    qualifiers=QUALIFIERS, history=HISTORY, score_version=3, parser_version=PARSER)
    if meta["status"] != "complete" or any(meta[k] != value for k, value in expected.items()):
        raise ValueError("Expected a complete public DSH circuit")
    if [entry["turn"] for entry in meta["turns"]] != list(range(1, TURNS + 1)):
        raise ValueError("Missing or reordered circuit turns")
    first, following = meta["turns"][0]["session"], meta["turns"][SHIFT - 1]["session"]
    if first == following:
        raise ValueError("The circuit handover requires a fresh session")
    circuit = Circuit(PUBLIC_SEED, PUBLIC_VARIANT, DESKS, LEVEL, QUALIFIERS,
                      version=3, language="en")
    evidence = DshEvidence(root)
    verify_inventory(evidence, ((entry["session"], attempt) for entry in meta["turns"]
                                for attempt in entry["attempts"]))
    memo, receipts = "", []
    for entry in meta["turns"]:
        turn = entry["turn"]
        session = first if turn < SHIFT else following
        prompt = circuit.prompt(turn, HISTORY, memo)
        if (entry["session"] != session
                or prompt != (root / "trace" / f"prompt-{turn}.txt").read_text()):
            raise ValueError(f"Unexpected circuit handover or prompt at {turn}")

        def reply(index, text):
            return evidence.verify_turn(index, session, text, [])

        receipt, attempts = submit(reply(turn, prompt), turn, circuit.submission, reply,
                                   lambda t, history: circuit.receipt(t, {}, history))
        if (entry["attempts"] != attempts
                or receipt != json.loads((root / f"receipt-{turn}.json").read_text())):
            raise ValueError(f"Circuit receipt mismatch at {turn}")
        receipts.append(receipt)
        memo = receipt.get("memo", memo)
    return circuit.score(receipts)
