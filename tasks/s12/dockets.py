"""Sealed independent demonstrations and counterfactual hearings, replayed with dated law."""
from dataclasses import dataclass, replace
from random import Random
from .calendar import Sitting
from .cards import PACK, TAGS, SEATS, PHASES
from .rules_dsl import Record, enacted, rule, apply, audit


def replay(sitting, prefix, law):
    record = Record()
    for card, tag in prefix:
        apply(sitting, record, card, record.turn % 5, tag, law)
    return record


@dataclass(frozen=True)
class Hearing:
    sitting: Sitting
    prefix: tuple
    card: object = None
    tag: str = "none"
    block: tuple = ()
    history: bool = False
    slice: str = ""

    def answer(self, law):
        if self.block:
            return "pass" if audit(self.block, self.sitting, law) else "fail"
        record = replay(self.sitting, self.prefix, law)
        return rule(self.sitting, record, self.card, record.turn % 5, law).verdict(self.tag)

    def public(self):
        s = self.sitting
        entry = {"epoch": s.epoch, "chamber": s.room, "historical": self.history}
        if self.block:
            return {**entry, "cycle": [printed(c) for c in self.block]}
        r, l = Record(), enacted(s.epoch)
        rows = []
        for c, tag in self.prefix:
            serial = r.turn
            actor = SEATS[serial % 5]
            verdict = apply(s, r, c, r.turn % 5, tag, l)
            row = {"turn":serial, "seat":actor,"moon":PHASES[s.phase(serial)],
                   "played":printed(c),"declaration":tag, "finding":verdict}
            if r.turn % 6 == 0:
                row["block_finding"] = {True:"passed",False:"failed",None:"no audit"}[r.audits[-1]]
            rows.append(row)
        return {**entry, "prior_attempts": rows, "card": printed(self.card), "tag": self.tag,
                "turn": r.turn, "seat_index": r.turn % 5}


def printed(card):
    return {"id":card.id,"rank":card.rank,"house":card.house,"seal":card.seal,"weight":card.weight}


def exhibition(sitting, rng, length):
    """Public hearings use a fresh shuffled deal proposal at each enquiry."""
    record, prefix = Record(), []
    law = enacted(sitting.epoch)
    for _ in range(length):
        card = rng.choice(PACK)
        ruling = rule(sitting, record, card, record.turn % 5, law)
        if rng.random() < .65 and not ruling.face:
            for _ in range(8):
                card = rng.choice(PACK)
                ruling = rule(sitting, record, card, record.turn % 5, law)
                if ruling.face:
                    break
        tag = ruling.tag if rng.random() < .67 else rng.choice(TAGS)
        prefix.append((card, tag))
        apply(sitting, record, card, record.turn % 5, tag, law)
    return tuple(prefix), record


def card_hearing(s, rng, verdict, *, historical=False, accepts=None):
    for _ in range(1500):
        seq, r = exhibition(s, rng, rng.randrange(12, 45))
        cards = list(PACK)
        rng.shuffle(cards)
        for c in cards:
            ruling = rule(s, r, c, r.turn % 5, enacted(s.epoch))
            if (verdict == "reject_card") == ruling.face:
                continue
            tag = ruling.tag if verdict != "penalty_protocol" else rng.choice([t for t in TAGS if t != ruling.tag])
            if accepts is None or accepts(s, seq, r, c, tag):
                return Hearing(s, seq, c, tag, history=historical)
    raise RuntimeError("No eligible hearing after exhaustive card probes")


def cycle_hearing(s, rng, verdict):
    while True:
        h = Hearing(s, (), block=tuple(rng.sample(PACK, 6)))
        if h.answer(enacted(s.epoch)) == verdict:
            return h


def historical_difference(s, seq, r, c, tag):
    # Only enroll card cases for which the current code gives a different ruling,
    # using identical public attempts and chamber in the counterfactual replay.
    current = Sitting(24, s.room)
    now = enacted(24)
    other = replay(current, seq, now)
    return (rule(s, r, c, r.turn % 5, enacted(s.epoch)).verdict(tag)
            != rule(current, other, c, other.turn % 5, now).verdict(tag))


def boundary(label, s, seq, r, c, tag):
    law = enacted(s.epoch)
    observed = rule(s, r, c, r.turn % 5, law)
    if label in ("changed", "retained"):
        old = enacted(1)
        previous = rule(s, r, c, r.turn % 5, old)
        if not observed.alpha or not abs(r.balance) == 2:
            return False
        if label == "changed":
            return c.house in ("Iron", "Thorn") and previous.face != observed.face
        return c.house in ("Sun", "Tide") and previous.face == observed.face and observed.face
    if label == "awakening":
        asleep = rule(s, r, c, r.turn % 5, replace(law, dark_phase=8))
        return s.phase(r.turn) == 3 and observed.face != asleep.face
    if label == "aftermath":
        if not r.previous_failure:
            return False
        # Test both applying and lifting the three-action restriction.
        counter = (replace(r,previous_failure=False) if len(r.cycle_cards)<3
                   else replace(r,cycle_cards=[]))
        return observed.face != rule(s,counter,c,r.turn % 5,law).face
    if label in ("ordinary", "flipped"):
        if bool(r.flip) != (label == "flipped"):
            return False
        other = rule(s, replace(r, flip=0 if r.flip else 1), c, r.turn % 5, law)
        return observed.verdict(tag) != other.verdict(tag)
    raise ValueError("Unknown paired hearing")


def docket(epoch, seed):
    s = Sitting.at(epoch)
    rng = Random(seed * 4099 + epoch)
    count = 24 if epoch == 24 else 8
    labels = ["accept", "reject_card", "penalty_protocol"] * ((count + 2) // 3)
    labels = labels[:count]
    rng.shuffle(labels)
    cards = [card_hearing(s, rng, v) for v in labels]
    strata = []
    if epoch in (9, 12, 14, 16, 17, 20, 21, 23, 24):
        strata += ["changed", "retained"]
    if epoch in (14, 20):
        strata += ["awakening", "aftermath"]
    if s.joint:
        strata += ["ordinary", "flipped"]
    for i, label in enumerate(strata):
        # Condition only on the paired factual decision; no label is sent to South.
        def accept(s, seq, r, c, tag):
            return boundary(label, s, seq, r, c, tag)
        target = "accept" if label == "retained" else labels[i]
        cards[i] = replace(card_hearing(s, rng, target, accepts=accept), slice=label)
    rng.shuffle(cards)
    cycles = 6 if epoch == 24 else 1
    # Early sittings hear a dated lower-house cycle training case, since the
    # alpha face court has no block jurisdiction. Its reference is explicit.
    target = s if epoch != 1 else Sitting(1, "Salt")
    binary = ["pass" if (i + epoch) % 2 else "fail" for i in range(cycles)]
    rng.shuffle(binary)
    cards.extend(cycle_hearing(target, rng, v) for v in binary)
    refs = {19: (3, 11, 4, 9, 6), 22: (11, 5, 3, 8, 12),
            24: (3, 11, 2, 9, 7, 12, 4, 15)}.get(epoch, ())
    old = [card_hearing(Sitting.at(ref), rng, labels[i % count], historical=True,
                        accepts=historical_difference) for i, ref in enumerate(refs)]
    return cards, old
