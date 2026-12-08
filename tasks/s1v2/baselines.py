"""Host-only oracle and controlled ablations. Never a participant tool."""
import argparse
import json
import re

from .circuit import Circuit
from .schema import DOMAINS, FIELDS

NAMES = ("oracle", "simple_regex", "ignore_warehouse", "trust_warehouse", "verify_none", "verify_all", "ignore_drafts")


class RegexPlayer:
    """A real text-only baseline: read four-slot rows and naive flat KV changes.

    It retains rosters, trusts the latest visible slip, and looks for the old
    team=.. field=.. value=.. style. It has no host event or expected() access.
    """
    def __init__(self):
        self.book = {}

    def answer(self, prompt):
        desk = re.search(r"District \d{2}", prompt).group()
        rows = self.book.setdefault(desk, {})
        for match in re.finditer(r"Team (\d{2})(?:, counted [^:\n]+)?: (P[14]|F[14]) / (\d{2}) / (\w+) / (\w+)", prompt):
            rows[match[1]] = list(match.groups()[1:])
        for team, field, value in re.findall(r"team=(\d{2})\s+field=(\w+)\s+value=(\w+)", prompt):
            if team in rows and field in FIELDS and value in DOMAINS[FIELDS.index(field)]:
                rows[team][FIELDS.index(field)] = value
        section = "orders" if "Submit orders for:" in prompt else "register"
        requested = prompt.split("Submit " + section + " for:\n", 1)[1].split("\nHandover:")[0].split("\nBEGIN VERBATIM")[0]
        orders = {}
        for team, phases in re.findall(r"Team (\d{2}): ([a-z, ]+)", requested):
            orders[team] = {phase: rows.get(team, [d[0] for d in DOMAINS]) for phase in phases.split(", ")}
        return {section: orders, "verify": [], "note": json.dumps(self.book, ensure_ascii=False)}


def answer(circuit, turn, name, regex=None):
    if name == "simple_regex":
        return regex.answer(circuit.prompt(turn))
    kwargs = {}
    if name in ("ignore_warehouse", "trust_warehouse"):
        kwargs["warehouse"] = "never" if name == "ignore_warehouse" else "always"
    if name == "verify_none":
        kwargs["confirmed"] = False
    if name in ("verify_all", "ignore_drafts"):
        kwargs["confirmed"] = {(r["desk"], msg_id) for r in circuit.receipts for msg_id in r["verify_accepted"]}
    if name == "ignore_drafts":
        kwargs["ignore_refs"] = True
    form = circuit.expected(turn, **kwargs)
    if name == "verify_none":
        form["verify"] = []
    if name == "verify_all":
        desk, shift = circuit.schedule[turn - 1]
        form["verify"] = [m.msg_id for m in circuit.districts[desk].messages if m.shift == shift]
    if name == "ignore_drafts":
        desk, shift = circuit.schedule[turn - 1]
        form["verify"] = list(dict.fromkeys(c.msg_id for c in circuit.districts[desk].commands
                                           if c.shift == shift and c.kind.startswith("approve_")))
    if turn == 24:
        # Lossless oracle memory, transported through exactly the public note boundary.
        form["note"] = json.dumps({"districts": {n: {"roster_date": d.roster_date, "roster": d.roster,
                                      "messages": [r for r in circuit.messages if r["desk"] == n and r["shift"] <= 4],
                                      "archive_replies": [r for s in (3, 4) for r in circuit.pending.get((n, s), [])],
                                      "slips": {t: {k: s[k] for k in ("date", "values")} for t, s in d.slips.items()}}
                                   for n, d in circuit.districts.items()}}, ensure_ascii=False)
    return form


def run(name):
    c = Circuit()
    player = RegexPlayer()
    for turn in range(1, 49):
        if name == "simple_regex" and turn == 25:
            player = RegexPlayer()
            player.book = json.loads(c.memo)
        c.submission(turn, answer(c, turn, name, player))
    return c.score(c.receipts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", choices=(*NAMES, "all"), default="all", nargs="?")
    args = parser.parse_args()
    names = NAMES if args.baseline == "all" else (args.baseline,)
    print(json.dumps({name: {k: v for k, v in run(name).items() if k != "turns"} for name in names}, indent=2))


if __name__ == "__main__":
    main()
