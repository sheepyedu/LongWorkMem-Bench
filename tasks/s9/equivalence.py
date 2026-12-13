"""Offline paired controls for passive activity and per-pulse physical equivalence."""

from collections import Counter
import json

from .effect_score import EFFECT_SCORE, LEGACY_SCORE, effect_seat
from .engine import BLUE
from .grade import score
from .seat import Seat, digest


def state(board):
    # Exclude assignment, orders, scoring counters and opponent memory. Include
    # all physical tokens, charge, flows of both currencies and piece production.
    tokens = [{k: v for k, v in vars(u).items() if k != "assigned"} for u in board.tokens.values()]
    return digest(dict(
        tick=board.tick, tokens=tokens, color=board.color, stock=board.stock,
        balances=board.balances, gross=board.gross, local_credit=board.local_credit,
        jobs=board.jobs, energy=board.energy, mirrors=sorted(board.mirrors.items()),
        tech={k: sorted(v) for k, v in board.tech.items()},
        net={k: sorted(v) for k, v in board.net.items()},
        payments=[e for e in board.events if e["tick"] == board.tick and e["event"] == "debit"],
    ))


def trial(seed, holds, scorer):
    seat = effect_seat(seed) if scorer == EFFECT_SCORE else Seat(seed)
    b = seat.board
    frames = []
    advance = b.advance

    def observe():
        advance()
        frames.append(state(b))

    b.advance = observe
    while not seat.finished:
        panel = seat.call("look", {})["value"]
        units = [u for u in panel["own"] if "order" in u]
        orders = [dict(op="hold", unit=u["id"]) for u in units[:holds]]
        receipt = seat.call("commit_orders", dict(window=panel["window"], orders=orders, triggers=[]))
        if not receipt["ok"] or any(r != "accepted" for r in receipt["value"]["orders"]):
            raise ValueError(receipt)
    result = score(seat)
    hits = [e for e in b.events if e["event"] == "pulse" and e["side"] == BLUE]
    return frames, dict(
        score=result["score"], parts=result["parts"], state_digest=digest(frames),
        total_applied=sum(e["applied"] for e in hits),
        credited_applied=sum(e["applied"] for e in hits if e["active"]),
        enemy_value=result["measurements"]["enemy_value"],
    )


def compare(seed):
    lib = Seat(seed).library
    labels = Counter()
    for path, (key, _, false) in lib.signal_index.items():
        doc = lib.docs[path]
        # Apply the public W15 correction to the printed reader and faceplate.
        corrected = 7 <= doc.window <= 14 and "Pickup reader: Silver Chime. Faceplate: copper-V." in doc.body
        if corrected != false:
            raise ValueError(f"Signal index disagrees with the public correction in {path}")
        if corrected:
            labels[key] += 1
    results = {}
    for scorer in (LEGACY_SCORE, EFFECT_SCORE):
        empty, idle = trial(seed, 0, scorer)
        frames, hold = trial(seed, 18, scorer)
        results[scorer] = dict(
            pulses=len(frames), idle=idle, hold=hold,
            differing_pulses=[t for t, (a, b) in enumerate(zip(empty, frames, strict=True), 1) if a != b],
        )
    return dict(seed=seed, false_signals=labels, versions=results)


if __name__ == "__main__":
    print(json.dumps([compare(seed) for seed in (17217, 17218, 17219)], indent=2))
