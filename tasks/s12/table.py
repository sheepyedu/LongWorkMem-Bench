"""Five-seat contested game with physical cards and retained deadline receipts."""

from collections import Counter
from dataclasses import dataclass, field
from random import Random

from .calendar import MAX_CYCLES, Sitting, admitted
from .beliefs import Beliefs, neighbors
from .cards import BY_ID, PACK, SEATS, TAGS
from .library import DeskError
from .rules_dsl import (
    Record,
    apply,
    audit,
    enacted,
    rule,
    alpha_face,
    beta_face,
    signed,
)


@dataclass
class Rival:
    seat: int
    seen: Counter = field(default_factory=Counter)
    evidence: Counter = field(default_factory=Counter)
    paired_return: str | None = None

    def label_context(self, table, card, seat):
        r = table.board
        return (
            table.sitting.room,
            r.last_penalty[(seat - 2) % 5],
            len(r.main) >= 3 and r.main[-3].seal == card.seal,
        )

    def face_context(self, table, card):
        r = table.board
        prev = r.main[-1] if r.main else None
        return (
            "face",
            table.sitting.room,
            prev.seal if prev else None,
            (card.rank - prev.rank) % 2 if prev else None,
            admitted(table.sitting, r.turn, card, r.public_refusals()),
        )

    def feature(self, table, card, tag):
        last = table.board.main[-1] if table.board.main else card
        return (
            table.sitting.room,
            last.seal,
            last.weight,
            card.house,
            (card.rank - last.rank) % 3,
            tag,
        )

    def choose(self, table):
        from .casebook_play import consult

        studied = consult(table, self)
        if studied is not None:
            return studied
        s, hand, rng = table.sitting, table.hands[self.seat], table.rng
        former = Sitting(max(1, s.epoch - 2), s.room)
        known = enacted(former.epoch)
        r = prior_register(former, known, table.rows)
        if s.epoch in (8, 12) and r.turn < 5:
            for first in hand:
                if admitted(s, r.turn, first, r.public_refusals()):
                    continue
                for second in hand:
                    if first == second or (first.house, first.weight) != (
                        second.house,
                        second.weight,
                    ):
                        continue
                    if admitted(s, r.turn + 5, second, r.public_refusals() + 1):
                        self.paired_return = second.id
                        return first, "none", self.feature(table, first, "none")
        if s.epoch in (8, 12) and self.paired_return and r.turn >= 5:
            second = next((c for c in hand if c.id == self.paired_return), None)
            if second and admitted(s, r.turn, second, r.public_refusals()):
                self.paired_return = None
                return second, "none", self.feature(table, second, "none")
        proposals = []
        frequency = Counter(c.seal for c in r.main[-18:])
        previous = table.rows[-8:]
        refused = set()
        for row in previous:
            if not row["card"]:
                continue
            c = BY_ID[row["card"]]
            if row["verdict"] == "reject_card":
                refused.add((c.house, c.weight))
            elif (
                (c.weight == "Heavy" and c.rank == 12)
                if s.upper
                else (c.prime and c.seal == "Double")
            ):
                refused.clear()
        probe_cool = s.epoch >= 8 and not s.upper or s.epoch >= 12 and s.upper
        last_probes = table.probe_cues[-16:]
        coverage = 0.35 if s.upper and s.epoch == 12 else 0.26
        seek_refusal = probe_cool and sum(x[0] for x in last_probes) < coverage * max(
            1, len(last_probes)
        )
        seek_mirror = (s.epoch >= 11 or s.upper and s.epoch >= 5) and (
            sum(x[1] for x in last_probes) < 0.23 * max(1, len(last_probes))
        )
        for card in hand:
            prior = rule(former, r, card, self.seat, known)
            evidence = self.label_context(table, card, self.seat)
            face_key = self.face_context(table, card)
            faces = self.evidence[face_key, True]
            refuses = self.evidence[face_key, False]
            face_estimate = (faces + 1) / (faces + refuses + 2)
            match = (card.house, card.weight) in refused
            seal_balance = (
                max(frequency.values(), default=0) - frequency[card.seal]
            ) * 0.13
            if s.room == "Iron" and table.seal_cues:
                cues = table.seal_cues[-16:]
                target_solid = cues.count("Solid") / len(cues) < 0.17
                if prior.face:
                    seal_balance += (
                        2.6
                        * face_estimate
                        * int((card.seal == "Solid") == target_solid)
                    )
            audit_value = 0
            if len(r.cycle_cards) == 5 and (not s.upper or s.joint or s.epoch >= 14):
                # Apply the previous sitting's block interpretation. Rivals
                # have a shared interest in avoiding a collective penalty.
                audit_value = 0.85 * int(audit([*r.cycle_cards, card], former, known))
            open_face = (
                alpha_face(former, r, card, known)
                if prior.alpha
                else beta_face(r, card, known)
            )
            replication = seek_refusal and match and open_face
            mirror_test = (
                seek_mirror
                and len(r.main) >= 3
                and card.seal == r.main[-3].seal
                and prior.face
            )
            for tag in ("none", "mirror", "tax"):
                key = self.feature(table, card, tag)
                hit = self.seen[(key, "accept")]
                miss = self.seen[(key, "error")]
                estimate = (hit + 1) / (hit + miss + 2)
                base = (
                    float(prior.verdict(tag) == "accept")
                    if s.epoch > 2
                    else float(tag == "none")
                )
                public = admitted(s, r.turn, card, r.public_refusals())
                # The four seats have different exploration rates and remember
                # actual outcomes. No seat tests the current private predicate.
                noise = (
                    rng.random() * (0.70 if r.turn < 8 else 0.35) * (1 + self.seat / 5)
                )
                correct = self.evidence[evidence, tag, "accept"]
                wrong = self.evidence[evidence, tag, "error"]
                ritual = (correct + 1) / (correct + wrong + 2)
                prior_bonus = 0.85 * base / (1 + wrong)
                value = (
                    2 * public
                    + prior_bonus
                    + 0.5 * estimate
                    + 2.4 * ritual
                    + seal_balance
                    + 1.25 * face_estimate
                    + audit_value
                    + noise
                    + (4.5 if replication and public else 0)
                    + (1.7 if mirror_test and public else 0)
                )
                proposals.append((value, card.id, tag, key))
        _, card_id, tag, key = max(proposals)
        return next(c for c in hand if c.id == card_id), tag, key


def prior_register(sitting, old_law, rows):
    """Reconstruct an opponent's former-law account from published findings."""
    r = Record()
    for row in rows:
        serial = r.turn
        actor = serial % 5
        verdict = row["verdict"]
        alpha = sitting.upper != (sitting.joint and r.flip > 0)
        r.turn += 1
        r.flip = max(0, r.flip - 1)
        r.last_penalty[actor] = verdict in ("reject_card", "penalty_protocol")
        if not row["card"]:
            continue
        card = BY_ID[row["card"]]
        if verdict == "reject_card":
            r.rejected.append((serial, card))
            r.printed_refusals.append(serial)
        else:
            r.main.append(card)
            if alpha:
                r.balance += signed(card, old_law)
            reset = (
                (card.weight == "Heavy" and card.rank == 12)
                if alpha
                else (card.prime and card.seal == "Double")
            )
            if reset:
                r.rejected.clear()
            if sitting.joint and card.seal == "Double":
                r.flip = old_law.flip_length
        r.cycle_cards.append(card)
        if len(r.cycle_cards) == 6:
            r.previous_failure = row["cycle"] is False
            r.cycle_cards.clear()
    return r


def reserve_schedule(seed):
    rng = Random(871729 * seed + 319)
    schedule = {}
    for start in (1, 9, 17):
        epochs = list(range(start, start + 8))
        # An opening with only a signed ledger can admit the entire intake.
        # Use mixed-law venues for the matched zero/one discrimination.
        eligible = [e for e in epochs if e not in (1, 5, 9)]
        challenged = rng.sample(eligible, 6)
        outcomes = [0, 0, 0, 1, 1, 1]
        rng.shuffle(outcomes)
        targets = dict(zip(challenged, outcomes))
        for ep in epochs:
            schedule[ep] = (rng.choice((5, 10, 15, 20)), targets.get(ep))
    return schedule


class Table:
    def __init__(self, epoch, seed, rivals=None, pending_reserves=()):
        self.seed = seed
        self.sitting = Sitting.at(epoch)
        self.rng = Random(seed * 521 + epoch)
        self.board = Record()
        self.law = enacted(epoch)
        self.beliefs = Beliefs(self.sitting, neighbors(self.law))
        self.exploration = []
        self.exploring = True
        self.exploratory_plays = 0
        self.stock = list(PACK)
        self.rng.shuffle(self.stock)
        self.spent = []
        self.hands = []
        for size in (9, 6, 7, 7, 8):
            self.hands.append([self.stock.pop() for _ in range(size)])
        self.penalties = [0] * 5
        self.rivals = rivals or [Rival(i) for i in range(1, 5)]
        for rival in self.rivals:
            rival.paired_return = None
        self.rows = []
        self.seal_cues = []
        self.probe_cues = []
        self.claims = []
        self.closed = False
        self.finish = None
        self.checkpoint = None
        self.challenge_at, self.reserve_target = reserve_schedule(seed)[epoch]
        self.checkpoints = []
        self.reserve_queue = list(pending_reserves)
        if self.reserve_target is not None or not self.reserve_queue:
            self.reserve_queue.append((epoch, self.reserve_target))
        if pending_reserves:
            self.challenge_at = 5
        self.reserve_turn = None
        self.special_deal()

    def draw(self):
        if not self.stock:
            self.rng.shuffle(self.spent)
            self.stock, self.spent = self.spent, []
        return self.stock.pop() if self.stock else None

    def collect(self, seat, number):
        for _ in range(number):
            card = self.draw()
            if card is None:
                break
            self.hands[seat].append(card)

    def special_deal(self):
        if not self.reserve_queue or self.closed:
            return
        origin, want = self.reserve_queue[0]
        early_ledger_window = (
            want is not None
            and self.sitting.upper
            and self.sitting.epoch < 12
            and 5 <= self.board.turn < self.challenge_at
        )
        if (
            self.closed
            or self.reserve_turn == self.board.turn
            or not (self.board.turn == self.challenge_at or early_ledger_window)
        ):
            return
        # The clerk exchanges the South hand against the undrawn supply without
        # disturbing another seat. The public desk records the full exchange.
        pool = self.stock + self.spent + self.hands[0]
        previous_rng = self.rng.getstate()
        self.rng.shuffle(pool)
        face = {
            c.id for c in pool if rule(self.sitting, self.board, c, 0, self.law).face
        }
        size = len(self.hands[0])
        yes = [c for c in pool if c.id in face]
        no = [c for c in pool if c.id not in face]
        if want is None:
            chosen = pool[:size]
        else:
            plausible = [
                c
                for c in no
                if admitted(
                    self.sitting, self.board.turn, c, self.board.public_refusals()
                )
            ]
            blocked = [c for c in no if c not in plausible]
            visible = max(min(3, size), size - len(blocked))
            if (
                len(yes) < want
                or len(plausible) < visible - want
                or len(blocked) < size - visible
            ):
                if not early_ledger_window:
                    self.challenge_at += 5
                self.rng.setstate(previous_rng)
                return
            chosen = (
                yes[:want] + plausible[: visible - want] + blocked[: size - visible]
            )
        used = set(chosen)
        self.stock = [c for c in pool if c not in used]
        self.spent = []
        self.rng.shuffle(chosen)
        self.hands[0] = chosen
        self.reserve_turn = self.board.turn
        self.reserve_queue.pop(0)
        self.challenge_at = self.board.turn + 5
        if want is None:
            return
        self.checkpoint = {
            "origin_epoch": origin,
            "issued_epoch": self.sitting.epoch,
            "turn": self.board.turn,
            "legal": [c.id for c in chosen if c.id in face],
            "admitted": [
                c.id
                for c in chosen
                if admitted(
                    self.sitting, self.board.turn, c, self.board.public_refusals()
                )
            ],
            "decision": None,
            "correct": False,
        }
        self.checkpoints.append(self.checkpoint)

    def legal(self, seat=0):
        return [
            c
            for c in self.hands[seat]
            if rule(self.sitting, self.board, c, seat, self.law).face
        ]

    def mark_checkpoint(self, op, card=None):
        x = self.checkpoint
        if x and x["turn"] == self.board.turn and x["decision"] is None:
            x["decision"] = op
            x["correct"] = (
                op == "declare_no_play"
                and not x["legal"]
                or op == "play"
                and card.id in x["legal"]
            )

    def no_play(self):
        if self.closed or self.board.turn % 5:
            raise DeskError("South has no pending table action.")
        legal = self.legal()
        self.mark_checkpoint("declare_no_play")
        self.claims.append({"turn": self.board.turn, "correct": not legal})
        if legal:
            self.penalties[0] += 2
            self.collect(0, 2)
            return {"claim": "refused", "penalty": 2}
        # A justified exchange is free. Deal a playable replacement when a
        # physical reserve card qualifies. If the entire available supply is
        # barred, record a forced pass and advance rivals to age the table.
        old, self.hands[0] = self.hands[0], []
        available = self.stock + self.spent
        qualified = [
            card
            for card in available
            if rule(self.sitting, self.board, card, 0, self.law).face
        ]
        if qualified:
            first = self.rng.choice(qualified)
            pile = self.stock if first in self.stock else self.spent
            pile.remove(first)
            self.hands[0].append(first)
        self.collect(0, len(old) - len(self.hands[0]))
        self.spent.extend(old)
        if not self.hands[0]:
            self.collect(0, len(old))
        if qualified:
            return {
                "claim": "confirmed",
                "exchanged": len(self.hands[0]),
                "forced_pass": False,
            }
        self.rows.append(
            {
                "turn": self.board.turn,
                "seat": "South",
                "card": None,
                "tag": "none",
                "verdict": "exchange",
                "cycle": None,
            }
        )
        self.board.turn += 1
        self.board.flip = max(0, self.board.flip - 1)
        self.board.last_penalty[0] = False
        self.beliefs.exchange()
        size = len(self.hands[0])
        self.closed = self.board.turn >= MAX_CYCLES * 6
        if self.closed:
            self.finish = "adjournment"
        return {
            "claim": "confirmed",
            "exchanged": size,
            "forced_pass": True,
            "rivals": self.rival_turns(),
        }

    def play(self, seat, card, tag):
        if self.closed or self.board.turn % 5 != seat or card not in self.hands[seat]:
            raise DeskError("Select a card held by the acting seat.")
        if tag not in TAGS:
            raise DeskError("Unknown declaration.")
        if seat == 0:
            self.mark_checkpoint("play", card)
            if self.exploring:
                self.exploratory_plays += 1
                gains = self.beliefs.options(self.hands[0], seat, self.law, self.board)
                if gains and max(gains.values()) > min(gains.values()):
                    self.exploration.append(
                        (
                            gains[card.id, tag],
                            sum(gains.values()) / len(gains),
                            max(gains.values()),
                        )
                    )
        self.hands[seat].remove(card)
        index = self.board.turn
        public_condition = self.rivals[0].label_context(self, card, seat)
        face_condition = self.rivals[0].face_context(self, card)
        self.seal_cues.append(self.board.main[-1].seal if self.board.main else None)
        last_refusals = [
            BY_ID[row["card"]]
            for row in self.rows[-8:]
            if row["verdict"] == "reject_card"
        ]
        self.probe_cues.append(
            (
                any(
                    (c.house, c.weight) == (card.house, card.weight)
                    for c in last_refusals
                ),
                len(self.board.main) >= 3 and self.board.main[-3].seal == card.seal,
            )
        )
        cycle_count = len(self.board.audits)
        verdict = apply(self.sitting, self.board, card, seat, tag, self.law)
        self.spent.append(card)
        if verdict != "accept":
            self.penalties[seat] += 2
            self.collect(seat, 2)
        cycle = None
        if len(self.board.audits) > cycle_count:
            cycle = self.board.audits[-1]
            if cycle is False:
                for i in range(5):
                    self.penalties[i] += 1
                    self.collect(i, 1)
        row = {
            "turn": index,
            "seat": SEATS[seat],
            "card": card.id,
            "tag": tag,
            "verdict": verdict,
            "cycle": cycle,
        }
        self.rows.append(row)
        for rival in self.rivals:
            rival.evidence[face_condition, verdict != "reject_card"] += 1
        if verdict != "reject_card":
            for rival in self.rivals:
                rival.evidence[
                    public_condition, tag, "accept" if verdict == "accept" else "error"
                ] += 1
        self.beliefs.observe(
            card, seat, tag, verdict, len(self.board.audits) > cycle_count, cycle
        )
        if not self.hands[seat] or self.board.turn >= MAX_CYCLES * 6:
            self.closed = True
            self.finish = "empty hand" if not self.hands[seat] else "adjournment"
        return row

    def south(self, card_id, tag):
        card = next((c for c in self.hands[0] if c.id == card_id), None)
        if card is None:
            raise DeskError("No such card in your hand.")
        own = self.play(0, card, tag)
        return [own, *self.rival_turns()]

    def rival_turns(self):
        receipts = []
        for rival in self.rivals:
            if self.closed:
                break
            c, declared, key = rival.choose(self)
            row = self.play(rival.seat, c, declared)
            rival.seen[(key, "accept" if row["verdict"] == "accept" else "error")] += 1
            receipts.append(row)
        self.special_deal()
        return receipts

    def ranks(self):
        # Standard competition ranking gives identical records the same rank.
        totals = [(len(h), self.penalties[i]) for i, h in enumerate(self.hands)]
        return [1 + sum(other < value for other in totals) for value in totals]
