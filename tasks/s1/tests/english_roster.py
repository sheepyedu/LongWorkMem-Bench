"""Independent test operator that reads English public bulletins, not engine state."""

import re


def play_public(circuit):
    roster, notices, withdrawn = {}, {}, {}
    receipts = []
    for turn, (desk, stage) in enumerate(circuit.schedule, 1):
        lines = circuit.prompt(turn).splitlines()
        if stage == 1:
            roster[desk] = {row[0]: row[1:] for row in (l.split() for l in lines[2:-1])}
            notices[desk] = []
            withdrawn[desk] = {}
        elif stage in (2, 3, 6):
            for line in lines[2:-1]:
                if line.startswith("withdraw "):
                    withdrawn[desk][line.split()[-1]] = stage
                else:
                    n, state, scope, team, field, value = re.fullmatch(
                        r"(D\d+) (approved|draft) (.+?) team (\d+) (.*?)=(\S+)", line
                    ).groups()
                    notices[desk].append((n, state, scope, team, field, value, stage))

        def resolve(team, phase):
            result = roster[desk][team].copy()
            cutoff = min(stage, {"qualifier": 4, "invitational": 5, "final": 7}[phase])
            for n, state, scope, target, field, value, issued in sorted(notices[desk]):
                if (
                    target == team
                    and state == "approved"
                    and scope in ("all season", phase)
                    and issued <= cutoff < withdrawn[desk].get(n, 99)
                ):
                    result[
                        ("kit", "crate tag", "badge clerk", "handoff desk").index(field)
                    ] = value
            return result

        if stage in (1, 2, 3, 6):
            phase, teams = re.search(
                r"Register (\w+) configurations for teams ([0-9, ]+) as of", lines[-1]
            ).groups()
            command = {"register": {t: resolve(t, phase) for t in teams.split(", ")}}
        else:
            command = {
                "orders": {
                    t: resolve(t, phase)
                    for t, phase in (s.split("/") for s in lines[2].split(", "))
                }
            }
        receipts.append(circuit.submission(turn, command))
    return receipts
