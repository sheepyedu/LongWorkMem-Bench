"""Finite neighbouring statutory challenges and pre-action information accounting."""

from dataclasses import fields, replace
from itertools import combinations
import re

from .cards import BY_ID, HOUSES, TAGS
from .rules_dsl import Record, apply, rule, audit

VALUES = {
    "positive": tuple(combinations(HOUSES, 2)),
    "modulus": (2, 3, 4),
    "bound": (1, 2, 3),
    "mirror_lag": (1, 2, 3, 4),
    "tax_seat": (1, 2, 3, 4),
    "cool_window": (6, 8, 10),
    "flip_length": (1, 2, 3, 4),
    "dark_phase": (0, 1, 2, 3),
    "heavy_residue": (0, 1),
    "keep_salt": (False, True),
    "sequence": (
        "ledger",
        "direction",
        "paired_rank",
        "paired_house",
        "alternating",
        "run",
    ),
    "modifier": ("solid_parity", "face_lock", "penalty_parity", "parity_run"),
    "declaration": ("seal", "prime_salute", "house_mirror", "sum_reverse"),
    "freeze": ("rank", "pair"),
}


def neighbors(law):
    variants = {law}
    for f in fields(law):
        for x in VALUES[f.name]:
            variants.add(replace(law, **{f.name: x}))
    return tuple(sorted(variants, key=repr))


class Beliefs:
    def __init__(self, sitting, candidates):
        self.s = sitting
        self.worlds = [(law, Record()) for law in candidates]

    def counts(self, card, seat, tag):
        result = {}
        for law, r in self.worlds:
            v = rule(self.s, r, card, seat, law).verdict(tag)
            result[v] = result.get(v, 0) + 1
        return result

    def options(self, hand, seat, truth, real):
        if len(self.worlds) <= 1:
            return {}
        n = len(self.worlds)
        return {
            (c.id, tag): (
                n
                - self.counts(c, seat, tag).get(
                    rule(self.s, real, c, seat, truth).verdict(tag), 0
                )
            )
            / (n - 1)
            for c in hand
            for tag in TAGS
        }

    def exchange(self):
        for _, r in self.worlds:
            r.turn += 1
            r.flip = max(0, r.flip - 1)
            r.last_penalty[0] = False

    def read_evidence(self, text):
        """Previously delivered counterexamples cannot earn a second discovery."""
        from .bayesian_seat import depositions

        for group in depositions(text):
            if not group or group[0]["turn"] != 0:
                continue
            retained = []
            for law, live in self.worlds:
                copy = Record()
                for row in group:
                    if copy.turn != row["turn"]:
                        break
                    v = apply(
                        self.s, copy, BY_ID[row["card"]], copy.turn % 5, row["tag"], law
                    )
                    if v != row["verdict"] or (
                        row["cycle"] is not None and copy.audits[-1] != row["cycle"]
                    ):
                        break
                else:
                    retained.append((law, live))
            self.worlds = retained
        for cards, v in re.findall(
            r"^Block exhibit (C[0-9,C]+) \| (pass|fail)$", text, re.M
        ):
            block = tuple(BY_ID[c] for c in cards.split(","))
            self.worlds = [
                (l, r)
                for l, r in self.worlds
                if audit(block, self.s, l) == (v == "pass")
            ]
        if not self.worlds:
            raise RuntimeError(
                "Delivered evidence conflicts with every statutory interpretation"
            )

    def observe(self, card, seat, tag, verdict, audit_count, block):
        keep = []
        for law, r in self.worlds:
            result = apply(self.s, r, card, seat, tag, law)
            if result == verdict and (not audit_count or r.audits[-1] == block):
                keep.append((law, r))
        self.worlds = keep
