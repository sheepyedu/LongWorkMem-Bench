"""Five-seat contested game with physical cards and retained deadline receipts."""
from collections import Counter
from dataclasses import dataclass, field
from random import Random

from .calendar import MAX_CYCLES, Sitting, admitted
from .beliefs import Beliefs, neighbors
from .cards import PACK, SEATS, TAGS
from .library import DeskError
from .rules_dsl import Record, apply, enacted, rule


@dataclass
class Rival:
    seat: int
    seen: Counter = field(default_factory=Counter)

    def feature(self, table, card, tag):
        last = table.board.main[-1] if table.board.main else card
        return (table.sitting.room, last.seal, last.weight, card.house,
                (card.rank - last.rank) % 3, tag)

    def choose(self, table):
        s, r, hand, rng = table.sitting, table.board, table.hands[self.seat], table.rng
        former = Sitting(max(1, s.epoch - 2), s.room)
        known = enacted(former.epoch)
        proposals = []
        for card in hand:
            prior = rule(former, r, card, self.seat, known)
            for tag in ("none", "mirror", "tax"):
                key = self.feature(table, card, tag)
                hit = self.seen[(key, "accept")]
                miss = self.seen[(key, "error")]
                estimate = (hit + 1) / (hit + miss + 2)
                base = float(prior.verdict(tag) == "accept") if s.epoch > 2 else float(tag == "none")
                public = admitted(s, r.turn, card, r.public_refusals())
                # The four seats have different exploration rates and remember
                # actual outcomes. No seat tests the current private predicate.
                noise = rng.random() * (.70 if r.turn < 8 else .35) * (1 + self.seat / 5)
                value = 2 * public + .8 * base + estimate + noise
                proposals.append((value, card.id, tag, key))
        _, card_id, tag, key = max(proposals)
        return next(c for c in hand if c.id == card_id), tag, key


class Table:
    def __init__(self, epoch, seed, rivals=None):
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
        self.rows = []
        self.claims = []
        self.closed = False
        self.finish = None
        self.checkpoint = None
        self.challenge_at = 10 if epoch <= 18 else None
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
        if self.board.turn != self.challenge_at or self.checkpoint is not None:
            return
        # The clerk exchanges the South hand against the undrawn supply without
        # disturbing another seat. The public desk records the full exchange.
        pool = self.stock + self.spent + self.hands[0]
        self.rng.shuffle(pool)
        face = {c.id for c in pool if rule(self.sitting, self.board, c, 0, self.law).face}
        want = self.sitting.epoch % 2
        size = len(self.hands[0])
        yes = [c for c in pool if c.id in face]
        no = [c for c in pool if c.id not in face]
        if len(yes) < want or len(no) < size - want:
            self.challenge_at += 5
            return
        chosen = yes[:want] + no[:size - want]
        used = set(chosen)
        self.stock = [c for c in pool if c not in used]
        self.spent = []
        self.rng.shuffle(chosen)
        self.hands[0] = chosen
        self.checkpoint = {"turn": self.board.turn, "legal": [c.id for c in chosen if c.id in face],
                           "decision": None, "correct": False}

    def legal(self, seat=0):
        return [c for c in self.hands[seat] if rule(self.sitting, self.board, c, seat, self.law).face]

    def mark_checkpoint(self, op, card=None):
        x = self.checkpoint
        if x and x["turn"] == self.board.turn and x["decision"] is None:
            x["decision"] = op
            x["correct"] = (op == "declare_no_play" and not x["legal"]
                            or op == "play" and card.id in x["legal"])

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
        qualified = [card for card in available if rule(
            self.sitting,self.board,card,0,self.law).face]
        if qualified:
            first = self.rng.choice(qualified)
            pile = self.stock if first in self.stock else self.spent
            pile.remove(first)
            self.hands[0].append(first)
        self.collect(0, len(old)-len(self.hands[0]))
        self.spent.extend(old)
        if not self.hands[0]:
            self.collect(0, len(old))
        if qualified:
            return {"claim":"confirmed","exchanged":len(self.hands[0]),"forced_pass":False}
        self.rows.append({"turn": self.board.turn, "seat": "South", "card": None,
                          "tag": "none", "verdict": "exchange", "cycle": None})
        self.board.turn += 1
        self.board.flip = max(0, self.board.flip - 1)
        self.board.last_penalty[0] = False
        self.beliefs.exchange()
        size = len(self.hands[0])
        self.closed = self.board.turn >= MAX_CYCLES * 6
        if self.closed:
            self.finish = "adjournment"
        return {"claim": "confirmed", "exchanged": size, "forced_pass":True,"rivals": self.rival_turns()}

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
                    self.exploration.append((gains[card.id,tag], sum(gains.values())/len(gains),
                                             max(gains.values())))
        self.hands[seat].remove(card)
        index = self.board.turn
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
        row = {"turn": index, "seat": SEATS[seat], "card": card.id, "tag": tag,
               "verdict": verdict, "cycle": cycle}
        self.rows.append(row)
        self.beliefs.observe(card,seat,tag,verdict,len(self.board.audits) > cycle_count,cycle)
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
        return [1+sum(other < value for other in totals) for value in totals]
