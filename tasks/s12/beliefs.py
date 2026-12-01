"""Finite neighbouring statutory challenges and pre-action information accounting."""
from dataclasses import fields, replace
from itertools import combinations

from .cards import HOUSES, TAGS
from .rules_dsl import Record, apply, rule

VALUES = {
    "positive": tuple(combinations(HOUSES, 2)), "modulus": (2,3,4), "bound": (1,2,3),
    "mirror_lag": (1,2,3,4), "tax_seat": (1,2,3,4), "cool_window": (6,8,10),
    "flip_length": (1,2,3,4), "dark_phase": (0,1,2,3), "heavy_residue": (0,1),
    "keep_salt": (False,True), "sequence": ("ledger","direction","paired_rank",
        "paired_house","alternating","run"), "modifier": ("solid_parity","face_lock",
        "penalty_parity","parity_run"), "declaration": ("seal","prime_salute",
        "house_mirror","sum_reverse"), "freeze": ("rank","pair"),
}


def neighbors(law):
    variants = {law}
    for f in fields(law):
        for x in VALUES[f.name]:
            variants.add(replace(law, **{f.name:x}))
    return tuple(sorted(variants, key=repr))


class Beliefs:
    def __init__(self, sitting, candidates):
        self.s = sitting
        self.worlds = [(law, Record()) for law in candidates]

    def counts(self, card, seat, tag):
        result = {}
        for law,r in self.worlds:
            v = rule(self.s,r,card,seat,law).verdict(tag)
            result[v] = result.get(v,0) + 1
        return result

    def options(self, hand, seat, truth, real):
        if len(self.worlds) <= 1:
            return {}
        n = len(self.worlds)
        return {(c.id,tag): (n - self.counts(c,seat,tag).get(
                     rule(self.s,real,c,seat,truth).verdict(tag),0)) / (n-1)
                for c in hand for tag in TAGS}

    def exchange(self):
        for _,r in self.worlds:
            r.turn += 1
            r.flip = max(0, r.flip - 1)
            r.last_penalty[0] = False

    def observe(self, card, seat, tag, verdict, audit_count, block):
        keep = []
        for law,r in self.worlds:
            result = apply(self.s,r,card,seat,tag,law)
            if result == verdict and (not audit_count or r.audits[-1] == block):
                keep.append((law,r))
        self.worlds = keep
