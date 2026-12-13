"""Private court interpreters. A verdict is a pure function of the pre-play record."""

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class Law:
    """A finite candidate grammar. Only the registered clauses can vary."""

    positive: tuple = ("Sun", "Iron")
    modulus: int = 3
    mirror_lag: int = 3
    tax_seat: int = 2
    bound: int = 2
    cool_window: int = 8
    flip_length: int = 3
    dark_phase: int = 3
    heavy_residue: int = 0
    keep_salt: bool = True
    sequence: str = "ledger"
    modifier: str = "solid_parity"
    declaration: str = "seal"
    freeze: str = "pair"


def enacted(epoch):
    return Law(positive=("Sun", "Thorn")) if epoch >= 9 else Law()


@dataclass(slots=True)
class Record:
    turn: int = 0
    balance: int = 0
    main: list = field(default_factory=list)
    # Every attempt has a global (within-sitting) serial, including refused cards.
    rejected: list = field(default_factory=list)
    printed_refusals: list = field(default_factory=list)
    last_penalty: list = field(default_factory=lambda: [False] * 5)
    cycle_cards: list = field(default_factory=list)
    previous_failure: bool = False
    flip: int = 0
    audits: list = field(default_factory=list)

    def cooldown(self, window):
        return {
            (c.house, c.weight) for t, c in self.rejected if self.turn - t <= window
        }

    def public_refusals(self):
        return sum(self.turn - t <= 8 for t in self.printed_refusals)


@dataclass(frozen=True, slots=True)
class Ruling:
    face: bool
    tag: str
    alpha: bool

    def verdict(self, given):
        if not self.face:
            return "reject_card"
        return "accept" if self.tag == given else "penalty_protocol"


def signed(card, law):
    return 1 if card.house in law.positive else -1


def audit(block, sitting, law):
    if len(block) != 6:
        raise ValueError("Cycle dockets require six attempted cards")
    ranks = [c.rank for c in block]
    even = sum(c.weight == "Heavy" for c in block) % 2 == law.heavy_residue
    old = sitting.epoch < 10 or (sitting.room == "Salt" and law.keep_salt)
    tail = (
        ranks.index(max(ranks)) > ranks.index(min(ranks))
        if old
        else (ranks[0] + ranks[-1]) % law.modulus == 0
    )
    return even and tail


def alpha_face(s, r, card, law):
    last = r.main[-1] if r.main else None
    if law.sequence != "ledger" and last:
        group = last.house in law.positive
        if law.sequence == "direction":
            return card.rank >= last.rank if group else card.rank <= last.rank
        if law.sequence == "paired_rank":
            return (card.rank == last.rank) == bool(len(r.main) % 2)
        if law.sequence == "paired_house":
            return (card.house == last.house) == bool(len(r.main) % 2)
        if law.sequence == "alternating":
            return (card.house in law.positive) != group
        if law.sequence == "run":
            return not (
                len(r.main) >= 2
                and all(
                    (x.house in law.positive) == (card.house in law.positive)
                    for x in r.main[-2:]
                )
            )
        raise ValueError("Unknown core sequence")
    dark = (
        s.room == "Iron"
        and s.phase(r.turn) == law.dark_phase
        and (s.epoch <= 4 or s.epoch >= 14)
    )
    bound = (
        1
        if s.epoch >= 14 and r.previous_failure and len(r.cycle_cards) < 3
        else law.bound
    )
    balance_ok = abs(r.balance + signed(card, law)) <= bound
    if not balance_ok and not (dark and card.seal == "Double"):
        return False
    if s.epoch >= 3 and s.room == "Iron" and last:
        if law.modifier == "face_lock":
            return not last.face or last.house == card.house
        if law.modifier == "penalty_parity":
            return (
                not r.last_penalty[(r.turn - 1) % 5] or last.rank % 2 == card.rank % 2
            )
        if law.modifier == "parity_run":
            active = len(r.main) >= 2 and r.main[-2].rank % 2 == last.rank % 2
            return not active or (card.rank >= last.rank) != (
                last.house in law.positive
            )
    if s.epoch >= 3 and s.room == "Iron" and last and last.seal == "Solid":
        if ((last.rank - card.rank) % 2 == 0) == dark:
            return False
    return True


def beta_face(r, card, law):
    if not r.main:
        return True
    last = r.main[-1]
    if last.weight == "Light":
        return (last.rank + card.rank) % law.modulus != 0
    group = ("Sun", "Tide")
    return card.weight != last.weight or (
        (last.house in group) != (card.house in group)
    )


def rule(s, r, card, seat, law, *, intake=None):
    from .calendar import admitted

    alpha = s.upper != (s.joint and r.flip > 0)
    open_lane = (
        admitted(s, r.turn, card, r.public_refusals()) if intake is None else intake
    )
    legal = open_lane and (
        alpha_face(s, r, card, law) if alpha else beta_face(r, card, law)
    )
    cooling = (alpha and s.epoch >= 12) or (not alpha and s.epoch >= 8)
    if legal and cooling:
        if law.freeze == "rank":
            legal = not any(
                c.rank == card.rank and r.turn - t <= 6 for t, c in r.rejected
            )
        else:
            legal = (card.house, card.weight) not in r.cooldown(law.cool_window)
    mirror = (alpha and s.epoch >= 5 or not alpha and s.epoch >= 11) and (
        len(r.main) >= law.mirror_lag and r.main[-law.mirror_lag].seal == card.seal
    )
    tax = (not alpha and s.epoch >= 4 or s.joint) and r.last_penalty[
        (seat - law.tax_seat) % 5
    ]
    if (
        alpha and s.epoch >= 5 or not alpha and s.epoch >= 11
    ) and law.declaration != "seal":
        last = r.main[-1] if r.main else None
        tag = "none"
        if (
            law.declaration == "prime_salute"
            and last
            and last.rank in (4, 6, 8, 9, 10, 12)
            and card.prime
        ):
            tag = "salute"
        elif (
            law.declaration == "house_mirror"
            and len(r.main) >= 2
            and r.main[-2].house == card.house
        ):
            tag = "mirror"
        elif (
            law.declaration == "sum_reverse"
            and last
            and (last.rank + card.rank) % 3 == 0
        ):
            tag = "reverse"
        return Ruling(legal, "tax" if tax else tag, alpha)
    # Both candidates can apply. The court routes the protocol independently.
    tag = "none"
    if mirror and tax:
        tag = "mirror" if s.joint and not alpha else "tax"
    elif mirror:
        tag = "mirror"
    elif tax:
        tag = "tax"
    return Ruling(legal, tag, alpha)


def apply(s, r, card, seat, given, law):
    decision = rule(s, r, card, seat, law)
    verdict = decision.verdict(given)
    r.last_penalty[seat] = verdict != "accept"
    r.flip = max(0, r.flip - 1)
    if not decision.face:
        r.rejected.append((r.turn, card))
        r.printed_refusals.append(r.turn)
    else:
        r.main.append(card)
        if decision.alpha:
            r.balance += signed(card, law)
        reset = (
            card.weight == "Heavy" and card.rank == 12
            if decision.alpha
            else card.prime and card.seal == "Double"
        )
        if law.freeze == "rank":
            reset = card.rank == 12
        if reset:
            r.rejected.clear()
        if s.joint and card.seal == "Double":
            r.flip = law.flip_length
    r.cycle_cards.append(card)
    r.turn += 1
    if len(r.cycle_cards) == 6:
        enabled = not s.upper or s.joint or s.epoch >= 14
        result = audit(r.cycle_cards, s, law) if enabled else None
        r.audits.append(result)
        r.previous_failure = result is False
        r.cycle_cards.clear()
    return verdict
