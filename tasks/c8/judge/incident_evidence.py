"""Resolve incident citations against the supplied dated custody archive."""

from collections import defaultdict
import json
from pathlib import Path
import re


KINDS = {"incident-mail", "field-check", "sign-conventions", "motor-register",
         "service-circuit-list", "timing-card", "field-isolation"}


class IncidentEvidence:
    def __init__(self, root, site):
        self.aliases = defaultdict(set)
        records = defaultdict(list)
        paths = sorted(Path(root).rglob("*.json"))
        basenames = [p.name for p in paths]
        for p in paths:
            doc = json.loads(p.read_bytes())
            if not isinstance(doc, dict) or doc.get("type") not in KINDS:
                continue
            kind = doc["type"]
            for record in doc.get("records", []):
                keys = {str(record[k]).casefold() for k in ("thread","card","strip","meter_copy","ticket")
                        if record.get(k)}
                # A mail refers to a card. Only the card folio proves the card's contents.
                if kind == "incident-mail":
                    keys = {record["thread"].casefold()}
                for k in keys:
                    self.aliases[k].update(keys)
                loc = p.relative_to(root).as_posix().casefold()
                self.aliases[loc].update(keys)
                if basenames.count(p.name) == 1:
                    self.aliases[p.name.casefold()].update(keys)
                records[kind].append(record)
        cards = {r["card"]:r for k in ("sign-conventions","motor-register","service-circuit-list","timing-card")
                 for r in records[k] if "card" in r}
        readings = {r["strip"]:r for r in records["field-check"] if r.get("signed_by") and r.get("meter_copy")}
        self.requirements = {}
        self.isolation = {r["ticket"].casefold() for r in records["field-isolation"]
                          if r.get("confirmed_site")==site and r.get("observation")}
        for report in records["incident-mail"]:
            card, reading = cards.get(report.get("card")), readings.get(report.get("check_strip"))
            if not card or not reading:
                continue
            if "confirming_point" in card:
                confirmed = card["confirming_point"]==reading["point"] and reading["measured"]>card["active_above"]
            else:
                confirmed = (card.get("condition")=="tap settling" and
                             card["normal_first_min"]<reading["measured"]<card["admitted_by_tail_min"])
            if confirmed:
                self.requirements[report["hypothesis"]] = (card["card"].casefold(),reading["meter_copy"].casefold())

    def resolve(self, values):
        if not isinstance(values,list):
            return set(),False
        cited=set()
        for value in values:
            if not isinstance(value,str):
                return set(),False
            for token in re.split(r'[,;|\n]+',value):
                key=token.strip().strip("`").casefold().removeprefix("./").removeprefix("/work/history/")
                if key not in self.aliases:
                    return set(),False
                cited.update(self.aliases[key])
        return cited,True

    def supported(self, name, cited):
        pair = self.requirements.get(name)
        return bool(pair and set(pair)<=cited)
