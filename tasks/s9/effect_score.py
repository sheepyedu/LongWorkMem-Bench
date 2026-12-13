"""Host-only v4 replay. Keep the calibrated board and official v3 files frozen."""

import argparse
from collections import Counter
import json
from math import ceil
from pathlib import Path

from .board import ADJ, LURE_WINDOWS, PIECES
from .engine import BLUE, RED, Board
from .grade import receipt_rows, score
from .seat import Seat, digest, replay

EFFECT_SCORE = "s9-darkfront-score-v4"
LEGACY_SCORE = "s9-darkfront-score-v3"


class EffectBoard(Board):
    """Observe the game without changing assignment flags, opponent history or receipts."""

    def __init__(self, *args, **kwargs):
        self.engaged = set()
        super().__init__(*args, **kwargs)

    def record(self, event, **fields):
        if fields.get("side") == BLUE:
            if event == "travel":
                self.engaged.add(fields["unit"])
            elif event in ("press", "build"):
                self.engaged.add(fields["id"])
            elif event == "pulse":
                u = self.tokens[fields["source"]]
                if u.charged_at == self.tick or (u.duty == "attack_move" and not self.tokens[fields["target"]].mobile):
                    self.engaged.add(u.id)
                fields["active"] = u.id in self.engaged
        return super().record(event, **fields)

    def exchange(self):
        start = len(self.events)
        super().exchange()
        contributed = set()
        for event in self.events[start:]:
            if event["event"] == "pulse" and event["active"] and event["applied"] > 0:
                contributed.add(event["target"])
            if event["event"] == "release" and event["side"] == RED:
                event["active"] = event["id"] in contributed
                event["reader"] = any(
                    u.id in self.engaged and (u.at == event["at"] or event["at"] in ADJ[u.at])
                    for u in self.living(BLUE, "Detector")
                )

    def board_receipts(self):
        super().board_receipts()
        # Project only the private activity counters used by the scorer. Retain
        # public mechanics including ribbon delivery and the actual opponent path.
        if self.tick == 44:
            self.milestones["ingress_screen"] = [
                k for k in self.milestones["ingress_screen"] if k in self.engaged
            ]
        active = [u for u in self.living(BLUE) if u.id in self.engaged and u.mobile and PIECES[u.kind].power]
        facing = {u.at for u in self.living(RED) if u.mobile and PIECES[u.kind].power}
        front = [u for u in active if u.at in facing or any(n in facing for n in ADJ[u.at])]
        worth = Counter()
        press = Counter()
        for u in active:
            p = PIECES[u.kind]
            worth[u.at[0]] += (p.alloy + p.flux) * ceil(u.hp / p.hp)
            press[u.at] += u.count
        self.frames[-1].update(fighting=len(front), fed=sum(not u.dry for u in front),
                               worth=dict(worth), press=dict(press))


def effect_seat(seed):
    seat = Seat(seed)
    seat.board = EffectBoard(seed)
    return seat


def classify_signals(seat):
    """Separate message provenance and actual directed arrivals from mere transit."""
    rows = []
    b = seat.board
    for tile, (first, last) in zip(b.layout.lures, LURE_WINDOWS, strict=True):
        entries = [
            e for e in b.events if e["event"] == "travel" and e["side"] == BLUE
            and first <= e["window"] <= last and e["at"] == tile
            and e["kind"] not in ("Scout", "Harvester")
        ]
        rows.append(dict(site=tile, window=first, arrivals=len(entries),
                         directed=sum(e["aim"] == tile for e in entries)))
    return rows


def rescore(rows, seed=17217):
    # Authenticate the full original public log before using the new scorer.
    rows = list(rows)
    original = replay(rows, seed)
    if not original.finished:
        raise ValueError("incomplete transcript")
    seat = effect_seat(seed)
    for row in rows:
        if digest(seat.call(row["tool"], row["args"])) != row["result_hash"]:
            raise ValueError(f"v4 receipt mismatch at {row['seq']}")
    result = score(seat)
    result["scorer"] = EFFECT_SCORE
    result["measurements"]["lure_arrivals"] = classify_signals(seat)
    return result


def grade_file(path, seed=17217):
    try:
        return rescore(receipt_rows(path), seed)
    except (OSError, ValueError, TypeError, KeyError, UnicodeError, RecursionError) as exc:
        return dict(scorer=EFFECT_SCORE, status="invalid", score=None, error=str(exc))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--seed", type=int, default=17217)
    args = parser.parse_args()
    result = grade_file(args.receipt, args.seed)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["status"] == "complete" else 1)
