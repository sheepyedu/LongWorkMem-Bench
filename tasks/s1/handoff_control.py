"""Offline transfer controls for the English public S1 circuit (score 3, parser 5)."""

import argparse
import hashlib
import json
import re
from statistics import mean, median, pstdev

from tasks.protocol import PUBLIC_SEED, PUBLIC_VARIANT
from .circuit import Circuit, read_command
from .english import FIELDS

VERSION = "s1-memory-transfer/1"
BUDGETS = (10800, 14100, 16900, 21600, 24600, 49100)
CUTS = {"single": (40,), "segmented": (20, 40, 60), "rollover": (20, 40, 60)}
PHASES = {"qualifier": 4, "invitational": 5, "final": 7}


class Ledger:
    """A player that sees English prompts and only the note across a reset."""

    def __init__(self, note=""):
        self.roster = {}
        self.changes = {}
        for line in note.splitlines():
            kind, district, team, *values = line.split()
            if kind == "base":
                self.roster[district, team] = values
            elif kind == "notice":
                self.changes[district, team, values[0]] = values[1:]
            else:
                raise ValueError("Unknown ledger row")

    def transfer(self, cap, trial):
        base = [
            " ".join(["base", *key, *values])
            for key, values in sorted(self.roster.items())
        ]
        changes = [
            " ".join(["notice", *key, *values])
            for key, values in sorted(self.changes.items())
        ]
        available = len("\n".join(base + changes))
        remaining = available

        def priority(line):
            return hashlib.sha256(f"{trial}/{line}".encode()).digest()

        drop = set()
        for row in sorted(changes, key=priority):
            if remaining <= cap:
                break
            drop.add(row)
            remaining -= len(row) + 1
        note = "\n".join(base + [row for row in changes if row not in drop])
        if len(note) > cap:
            raise ValueError("Budget below required roster size")
        return note, dict(
            cap=cap, available=available, retained=len(note), dropped=len(drop)
        )

    def answer(self, prompt):
        lines = prompt.splitlines()
        district, shift = re.fullmatch(
            r"Central desk, turn \d+ \| District (\d+), shift (\d+)", lines[0]
        ).groups()
        stage = int(shift)
        if stage == 1:
            for line in lines[2:-1]:
                team, *values = line.split()
                self.roster[district, team] = values
        elif stage in (2, 3, 6):
            for line in lines[2:-1]:
                if line.startswith("withdraw "):
                    number = line.split()[1]
                    for (desk, _, n), change in self.changes.items():
                        if desk == district and n == number:
                            change[-1] = shift
                    continue
                number, status, scope, team, field, value = re.fullmatch(
                    r"(D\d+) (approved|draft) (.+?) team (\d+) (.*?)=(\S+)", line
                ).groups()
                if status == "approved":
                    self.changes[district, team, number] = [
                        scope.replace(" ", "_"),
                        str(FIELDS.index(field)),
                        value,
                        shift,
                        "9",
                    ]

        active = sorted(
            (key, row) for key, row in self.changes.items() if key[0] == district
        )

        def resolve(team, phase):
            result = self.roster.get((district, team), ["?"] * 4).copy()
            cutoff = min(stage, PHASES[phase])
            for (desk, target, _), change in active:
                scope, field, value, start, stop = change
                if (
                    (desk, target) == (district, team)
                    and scope in (phase, "all_season")
                    and int(start) <= cutoff < int(stop)
                ):
                    result[int(field)] = value
            return result

        if stage in (1, 2, 3, 6):
            phase, teams = re.search(
                r"Register (\w+) configurations for teams ([0-9, ]+) as of", lines[-1]
            ).groups()
            return {"register": {t: resolve(t, phase) for t in teams.split(", ")}}
        orders = [s.split("/") for s in lines[2].split(", ")]
        return {"orders": {team: resolve(team, phase) for team, phase in orders}}


def play(condition, budget=0, trial=0):
    """Reset the offline player between windows without changing the official engine."""
    circuit = Circuit(PUBLIC_SEED, PUBLIC_VARIANT, 10, 2, 2, version=3, language="en")
    actor = Ledger()
    cuts = CUTS.get(condition, ())
    if not cuts and condition not in ("continuous", "cold", "blank_second"):
        raise ValueError("Unknown condition")
    receipts, events = [], []
    credit = 0
    for turn in range(1, 81):
        command = actor.answer(circuit.prompt(turn))
        if condition == "blank_second" and turn > 40:
            # Retain a valid form while omitting all usable answers.
            command = {k: {t: ["?"] * 4 for t in rows} for k, rows in command.items()}
        if turn in cuts:
            cap, spare = divmod(budget, len(cuts))
            cap += int(cuts.index(turn) < spare)
            if condition == "rollover":
                cap += credit
            command["note"], event = actor.transfer(cap, trial)
            credit = cap - event["retained"]
            events.append(event)
        form = read_command(json.dumps(command), 5)
        receipt = circuit.submission(turn, form, "handover")
        receipts.append(receipt)
        if turn in cuts:
            # Shift 40 uses the real receipt. Other cuts are simulated locally.
            actor = Ledger(receipt["memo"] if turn == 40 else form["note"])
        if condition == "cold" and turn == 40:
            actor = Ledger()
    spent = sum(e["retained"] for e in events)
    if spent > budget or (condition == "rollover" and spent + credit != budget):
        raise ValueError("Transfer accounting mismatch")
    score = circuit.score(receipts)
    groups = [score["groups"][str(i)] for i in range(1, 9)]
    return dict(
        version=VERSION,
        scoring=3,
        parser=5,
        windows=80,
        condition=condition,
        budget=budget,
        trial=trial,
        events=events,
        total=score["total"],
        first=round(sum(groups[:4]), 6),
        second=round(sum(groups[4:]), 6),
        quarters=[round(sum(groups[i : i + 2]), 6) for i in range(0, 8, 2)],
        shifts=[round(x, 6) for x in groups],
        history=round(groups[-1], 6),
    )


def distribution(values):
    return {
        func.__name__: round(func(values), 6)
        for func in (min, mean, median, max, pstdev)
    }


def summary(rows):
    out = {}
    for key in ("total", "first", "second", "history"):
        out[key] = distribution([r[key] for r in rows])
    out["retained"] = distribution(
        [sum(e["retained"] for e in r["events"]) for r in rows]
    )
    return out


def compare(trials=30):
    if trials < 1:
        raise ValueError("At least one trial is required")
    controls = [play(k) for k in ("continuous", "cold", "blank_second")]
    rows, report = [], {}
    for budget in BUDGETS:
        by_mode = {}
        for mode in CUTS:
            by_mode[mode] = [play(mode, budget, i) for i in range(trials)]
            rows.extend(by_mode[mode])
        stats = {mode: summary(group) for mode, group in by_mode.items()}
        for mode in ("segmented", "rollover"):
            paired = zip(by_mode["single"], by_mode[mode], strict=True)
            stats[f"single_minus_{mode}"] = distribution(
                [a["total"] - b["total"] for a, b in paired]
            )
        report[budget] = stats
    return dict(
        version=VERSION,
        seed=PUBLIC_SEED,
        variant=PUBLIC_VARIANT,
        trials=trials,
        policy="offline public English ledger",
        cuts=CUTS,
        controls=controls,
        report=report,
        rows=rows,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=30)
    args = parser.parse_args()
    print(json.dumps(compare(args.trials)))
