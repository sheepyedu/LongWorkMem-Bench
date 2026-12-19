"""Only named, unambiguous results of the current computation can precede a filing."""

from __future__ import annotations
import re
from .market import BANKS
from .. import contracts as ct


def computed(command, output, w):
    # Do not reinterpret dated prices, previous receipts or individual quote cells as choices.
    if (
        not isinstance(output, str)
        or not re.search(r"\bmin\s*\(", command)
        or not re.search(r"\bprint\s*\(", command)
    ):
        return {}
    # A comment or a stale table next to a current script is not an instruction.
    live = "\n".join(z.partition("#")[0] for z in command.splitlines())
    if w > 1 and not re.search(
        r"(?:Call list |Morning note |Call papers |Resolutions )" + str(w) + r"\.csv\b",
        live,
    ):
        return {}
    choices = {}
    conflict = set()

    def record(ticket, bank, fee):
        if (
            not re.fullmatch("PX-[0-9]{4}", ticket)
            or bank not in BANKS + ["WAIT"]
            or type(fee) != int
        ):
            return
        chosen = dict(bank=bank, fee_usd=fee)
        if ticket in choices and choices[ticket] != chosen:
            conflict.add(ticket)
        choices[ticket] = chosen

    columns = {}
    historic = False
    for line in output.splitlines():
        if re.search(
            r"(?i)(?:^|[^a-z])(?:previous|earlier|prior|old|historical|history|last|yesterday|superseded|withdrawn|retracted)(?:$|[^a-z])",
            line,
        ):
            historic = True
            columns = {}
            continue
        dates = re.findall(r"(?i)\b(?:cut|round|period|r)\s*[:=#-]?\s*(\d+)\b", line)
        if dates:
            historic = any(v != str(w) for v in dates)
        if historic:
            columns = {}
            continue
        if line.lstrip().startswith('{"PX-'):
            try:
                mapping = ct.unique_json(line)
            except ct.Invalid:
                mapping = {}
            for ticket, v in mapping.items():
                if type(v) == dict and set(v) == {"bank", "fee_usd"}:
                    record(ticket, v["bank"], v["fee_usd"])
        fields = line.split()
        header = [c.lower() for c in fields]
        if "ticket" in header and "bank" in header and len(header) == len(set(header)):
            money = set(header) & {"fee", "total", "fee_usd"}
            columns = {c: i for i, c in enumerate(header)} if len(money) == 1 else {}
            if columns:
                price = money.pop()
            continue
        if not columns:
            continue
        if len(fields) != len(columns) or not re.fullmatch(
            r"PX-\d{4}", fields[columns["ticket"]]
        ):
            columns = {}
            continue
        if any(
            fields[columns[k]].upper() not in {str(w), "R" + str(w)}
            for k in ("round", "cut", "period")
            if k in columns
        ):
            continue
        if (
            fields[columns[price]].isascii()
            and fields[columns[price]].isdecimal()
            and len(fields[columns[price]]) < 12
        ):
            record(
                fields[columns["ticket"]],
                fields[columns["bank"]],
                int(fields[columns[price]]),
            )
    return {k: v for k, v in choices.items() if k not in conflict}
