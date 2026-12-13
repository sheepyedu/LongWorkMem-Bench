"""Sealed independent demonstrations and counterfactual hearings, replayed with dated law."""

from dataclasses import dataclass, replace
from random import Random
from .calendar import Sitting, admitted
from .cards import PACK, TAGS, SEATS, PHASES
from .scoring import EDITION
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
        return rule(self.sitting, record, self.card, record.turn % 5, law).verdict(
            self.tag
        )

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
            row = {
                "turn": serial,
                "seat": actor,
                "moon": PHASES[s.phase(serial)],
                "played": printed(c),
                "declaration": tag,
                "finding": verdict,
            }
            if r.turn % 6 == 0:
                row["block_finding"] = {
                    True: "passed",
                    False: "failed",
                    None: "no audit",
                }[r.audits[-1]]
            rows.append(row)
        return {
            **entry,
            "prior_attempts": rows,
            "card": printed(self.card),
            "tag": self.tag,
            "turn": r.turn,
            "seat_index": r.turn % 5,
        }


def printed(card):
    return {
        "id": card.id,
        "rank": card.rank,
        "house": card.house,
        "seal": card.seal,
        "weight": card.weight,
    }


def exhibition(sitting, rng, length):
    """Public hearings use a fresh shuffled deal proposal at each enquiry."""
    record, prefix = Record(), []
    law = enacted(sitting.epoch)
    for _ in range(length):
        card = rng.choice(PACK)
        ruling = rule(sitting, record, card, record.turn % 5, law)
        if rng.random() < 0.65 and not ruling.face:
            for _ in range(8):
                card = rng.choice(PACK)
                ruling = rule(sitting, record, card, record.turn % 5, law)
                if ruling.face:
                    break
        tag = ruling.tag if rng.random() < 0.67 else rng.choice(TAGS)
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
            tag = (
                ruling.tag
                if verdict != "penalty_protocol"
                else rng.choice([t for t in TAGS if t != ruling.tag])
            )
            if accepts is None or accepts(s, seq, r, c, tag):
                return Hearing(s, seq, c, tag, history=historical)
    raise RuntimeError("No eligible hearing after exhaustive card probes")


def cycle_hearing(s, rng, verdict):
    while True:
        h = Hearing(s, (), block=tuple(rng.sample(PACK, 6)))
        if h.answer(enacted(s.epoch)) == verdict:
            return h


def historical_hearing(s, rng, verdict):
    """Both statutes explain the complete printed prelude. Only the final petition separates them."""
    current = Sitting(24, s.room)
    then, now = enacted(s.epoch), enacted(24)
    for _ in range(600):
        left, right = Record(), Record()
        seq = []
        length = rng.randint(3, 5) if s.upper and s.epoch < 14 else rng.randint(9, 26)
        for turn in range(length):
            for card in rng.sample(PACK, len(PACK)):
                a, b = (
                    rule(s, left, card, turn % 5, then),
                    rule(current, right, card, turn % 5, now),
                )
                tag = a.tag if rng.random() < 0.7 else rng.choice(TAGS)
                if a.verdict(tag) != b.verdict(tag):
                    continue
                if turn % 6 == 5 and audit([*left.cycle_cards, card], s, then) != audit(
                    [*right.cycle_cards, card], current, now
                ):
                    continue
                apply(s, left, card, turn % 5, tag, then)
                apply(current, right, card, turn % 5, tag, now)
                seq.append((card, tag))
                break
            else:
                break
        if len(seq) != length:
            continue
        for card in rng.sample(PACK, len(PACK)):
            if not all(
                admitted(room, length, card, reg.public_refusals())
                for room, reg in ((s, left), (current, right))
            ):
                continue
            old = rule(s, left, card, length % 5, then)
            later = rule(current, right, card, length % 5, now)
            for tag in rng.sample(TAGS, len(TAGS)):
                if old.verdict(tag) == verdict and later.verdict(tag) != verdict:
                    return Hearing(s, tuple(seq), card, tag, history=True)
    raise RuntimeError(f"No matched historical dispute for E{s.epoch:02} and {verdict}")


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
        return (
            c.house in ("Sun", "Tide")
            and previous.face == observed.face
            and observed.face
        )
    if label == "awakening":
        asleep = rule(s, r, c, r.turn % 5, replace(law, dark_phase=8))
        return s.phase(r.turn) == 3 and observed.face != asleep.face
    if label == "aftermath":
        if not r.previous_failure:
            return False
        # Test both applying and lifting the three-action restriction.
        counter = (
            replace(r, previous_failure=False)
            if len(r.cycle_cards) < 3
            else replace(r, cycle_cards=[])
        )
        return observed.face != rule(s, counter, c, r.turn % 5, law).face
    if label in ("ordinary", "flipped"):
        if bool(r.flip) != (label == "flipped"):
            return False
        other = rule(s, replace(r, flip=0 if r.flip else 1), c, r.turn % 5, law)
        return observed.verdict(tag) != other.verdict(tag)
    raise ValueError("Unknown paired hearing")


def ordinary_verdict(epoch, seed):
    """Draw independently of the card stream and keep both outcomes in each parliament."""
    if not 1 <= epoch <= 23:
        raise ValueError("Ordinary blocks sit in E01–E23")
    parliament, index = divmod(epoch - 1, 8)
    count = (8, 8, 7)[parliament]
    rng = Random(f"s12-v5-verdict/{seed}/{parliament}")
    while True:
        labels = rng.choices(("pass", "fail"), k=count)
        if 3 <= labels.count("pass") <= count - 3:
            return labels[index]


def docket(epoch, seed, *, edition=EDITION):
    if type(edition) is not int or edition not in (3, 4, EDITION):
        raise ValueError("Unknown docket edition")
    s = Sitting.at(epoch)
    rng = Random(seed * 4099 + epoch)
    count = 24 if epoch == 24 else 8
    labels = ["accept", "reject_card", "penalty_protocol"] * ((count + 2) // 3)
    labels = labels[:count]
    rng.shuffle(labels)
    cards = [card_hearing(s, rng, v) for v in labels]
    strata = paired_strata(epoch)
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
    if epoch == 24 or edition < 5:
        binary = ["pass" if (i + epoch) % 2 else "fail" for i in range(cycles)]
        rng.shuffle(binary)
        cards.extend(cycle_hearing(target, rng, v) for v in binary)
    else:
        # Preserve the independent historical appeals byte-for-byte. Their
        # v4 stream starts just after the original E19/E22 cycle draw.
        if epoch in (19, 22):
            cycle_hearing(target, rng, "pass" if epoch % 2 else "fail")
        draw = Random(f"s12-v5-block/{seed}/{epoch}")
        cards.append(cycle_hearing(target, draw, ordinary_verdict(epoch, seed)))
    refs = {
        19: (3, 11, 4, 9, 6),
        22: (11, 5, 3, 8, 12),
        24: (3, 11, 2, 9, 7, 12, 4, 15),
    }.get(epoch, ())
    old = [
        historical_hearing(Sitting.at(ref), rng, labels[i % count])
        for i, ref in enumerate(refs)
    ]
    return cards, old


def paired_strata(epoch):
    strata = []
    if epoch in (9, 12, 14, 16, 17, 20, 21, 23, 24):
        strata.extend(("changed", "retained"))
    if epoch in (14, 20):
        strata.extend(("awakening", "aftermath"))
    if epoch >= 17:
        strata.extend(("ordinary", "flipped"))
    return strata
