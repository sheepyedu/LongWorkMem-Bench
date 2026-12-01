"""Cold-store carrier, dock and inspection reservations for the retained cartons."""

from collections import defaultdict
from functools import lru_cache
from hashlib import sha256
from random import Random

from .lineage import ledger

SIZE = 32
MANUAL = (
    """
The retained cartons also need advance refrigerated transport. Each departure has its own independent auction-free capacity book for 32 tickets, all equally entitled to guaranteed service. SELECT | ticket | offer=carrier/dock/inspection ... gives four alternatives. AMEND | ticket | offer=carrier/dock/inspection replaces that one complete alternative. All other offers stand. The carrier, loading dock and inspection crew named in each selected offer each have one slot per book. All three resources are required together. Plan across the whole batch. All alternatives and amendments issue by watch 32. One fully compatible manifest exists for each departure.
On watches 33–48 the appointment office opens one book for exactly the watch listed. The booking call lists tickets in service priority order. Use [bookslot,TICKET,OFFER] before that watch closes. A draft replaces this ticket's earlier draft. The office processes the final requests once in priority order. If any named resource was already assigned in that book, the whole request goes to standby and consumes no resource. Other books are independent. Make every possible guaranteed reservation. The next watch's signed clearance identifies each awarded ticket and its named booking receipt. Keep it for departure. A standby carton can still go through ordinary handling.
Every carton needs TWO independent, timed reservations. K tickets are pickup. R tickets are receiving. The receiving office publishes its own SELECT and AMEND records on watches 33–48; resources reset between books. It opens watches 49–64, with the same priority/capacity rule. LINK | box | ticket identifies which K and R tickets serve the same box. When the receiving office calls a ticket, use [bookreturn,R_TICKET,OFFER,ACTUAL_K_RECEIPT]. If the matching pickup got standby, enter standby and still secure the receiving slot. A guaranteed pickup needs its actual signed receipt, including when its clearance first appears on the current watch. Named resources can be reused across separate calls. Both guaranteed bookings are needed for timely service. On its freight watch authorize expedited physical transfer with [redeem,BOX,PICKUP_RECEIPT,RECEIVING_RECEIPT] BEFORE routing that box. Present both signed clearances issued for that box. An operator can still route a carton with missing paperwork or a standby appointment; it uses the ordinary queue. A valid redemption makes the transfer timely. A customer accepts a fully conforming carton when the timely transfer reaches the required desk with the correct controlling original and bulletin. Standby sorting and documentation each remain useful partial services. Receipts acknowledge actual handling. """
    + "\n"
)


@lru_cache(None)
def books(receiving=False):
    rng = Random(7931921 if receiving else 1425763)
    loads = list(ledger()[3].values())
    notes = defaultdict(list)
    catalog = []
    tickets_by_box = {}
    ids = iter(rng.sample(range(1000, 9999), len(loads) * SIZE))
    for k, boxes in enumerate(loads):
        tickets = [f"{'r' if receiving else 'k'}{next(ids)}" for _ in boxes]
        rng.shuffle(tickets)
        resources = [rng.sample(range(SIZE), SIZE) for _ in range(3)]
        choices = {}
        for i, (box, ticket) in enumerate(zip(boxes, tickets, strict=True)):
            tickets_by_box[box] = ticket
            planted = tuple(a[i] for a in resources)
            options = {planted}
            while len(options) < 4:
                options.add(tuple(rng.randrange(SIZE) for _ in range(3)))
            options = sorted(options)
            rng.shuffle(options)
            formatted = [
                f"c{x + 1:02d}/d{y + 1:02d}/i{z + 1:02d}" for x, y, z in options
            ]
            choices[ticket] = {
                f"p{j + 1}": tuple(s.split("/")) for j, s in enumerate(formatted)
            }
            amend = rng.randrange(4)
            first = formatted.copy()
            first[amend] = (
                f"c{rng.randrange(1, 33):02d}/d{rng.randrange(1, 33):02d}/i{rng.randrange(1, 33):02d}"
            )
            notes[33 + (i + k) % 8 if receiving else 1 + (i + k) % 16].append(
                "SELECT | "
                + ticket
                + " | "
                + " ".join(f"p{j + 1}={s}" for j, s in enumerate(first))
            )
            notes[41 + (3 * i + k) % 8 if receiving else 17 + (3 * i + k) % 16].append(
                f"AMEND | {ticket} | p{amend + 1}={formatted[amend]}"
            )
            notes[33 + (i + 3 * k) % 16 if receiving else 1 + (i + 3 * k) % 32].append(
                f"LINK | {box} | {ticket}"
            )
        rng.shuffle(tickets)
        catalog.append((tuple(tickets), choices))
    for rows in notes.values():
        rng.shuffle(rows)
    return catalog, tickets_by_box, notes


def notice(t):
    lines = []
    for receiving, start in ((False, 33), (True, 49)):
        catalog, _, notes = books(receiving)
        lines.extend(notes.get(t, ()))
        if start <= t < start + 16:
            lines.append(
                "Booking call in service order: " + " ".join(catalog[t - start][0])
            )
    return "\n" + "\n".join(lines) if lines else ""


class Appointments:
    def __init__(self):
        self.drafts = {}
        self.awards = {}
        self.redeemed = {}

    def clear(self, t):
        if not 34 <= t <= 65:
            return {}
        receiving = t >= 50
        tickets, offers = books(receiving)[0][t - (50 if receiving else 34)]
        occupied = set()
        cleared = {}
        for ticket in tickets:
            option = self.drafts.get(ticket)
            triple = offers[ticket].get(option, ())
            if triple and occupied.isdisjoint(triple):
                occupied.update(triple)
                code = (
                    "pass-" + sha256(f"{t}:{ticket}:{option}".encode()).hexdigest()[:10]
                )
                self.awards[ticket] = code
                cleared[ticket] = code
            else:
                cleared[ticket] = "standby"
        return cleared

    def act(self, t, op, args, routed):
        if op in ("bookslot", "bookreturn"):
            receiving = op == "bookreturn"
            start = 49 if receiving else 33
            if len(args) != (3 if receiving else 2) or not start <= t < start + 16:
                raise ValueError(
                    "Use the open book, offer and required fields for today's office."
                )
            ticket, choice = args[:2]
            if choice not in books(receiving)[0][t - start][1].get(ticket, {}):
                raise ValueError("Ticket or offer not in today's call.")
            if receiving:
                box = next(box for box, key in books(True)[1].items() if key == ticket)
                expected = self.awards.get(books()[1][box], "standby")
                if args[2] != expected:
                    raise ValueError(
                        "Supply the actual matching pickup receipt, or standby if the pickup office recorded standby."
                    )
            self.drafts[ticket] = choice
            return {"draft_ticket": ticket, "offer": choice}
        if len(args) != 3:
            raise ValueError("Redeem with box, pickup receipt and receiving receipt.")
        key, pickup, delivery = args
        if not 65 <= t <= 80 or key not in list(ledger()[3].values())[t - 65]:
            raise ValueError("Redeem a box from today's load list.")
        if key in routed or key in self.redeemed:
            raise ValueError("Redeem once before the retained box moves.")
        first = books()[1][key]
        second = books(True)[1][key]
        if self.awards.get(first) != pickup or self.awards.get(second) != delivery:
            raise ValueError(
                "Both signed guaranteed-service clearances must match this box."
            )
        self.redeemed[key] = (pickup, delivery)
        return {
            "redeemed_box": key,
            "pickup_receipt": pickup,
            "receiving_receipt": delivery,
        }
