"""Cold-store carrier, dock and inspection reservations for the retained cartons."""

import re
from collections import defaultdict
from functools import lru_cache
from hashlib import sha256
from random import Random

from .lineage import ledger

SIZE = 32
MANUAL = (
    """
The retained cartons also need advance refrigerated transport. Each departure has its own independent auction-free capacity book for 32 tickets, all equally entitled to guaranteed service. SELECT | ticket | offer=carrier/dock/inspection ... gives four alternatives. AMEND | ticket | offer=carrier/dock/inspection replaces that one complete alternative. All other offers stand. The carrier, loading dock and inspection crew named in each selected offer each have one slot per book. All three resources are required together. Plan across the whole batch. All pickup alternatives and pickup amendments issue by watch 32. One fully compatible manifest exists for each departure.
On watches 33–48 the appointment office opens one book for exactly the watch listed. The booking call lists tickets in service priority order. Use [bookslot,TICKET,OFFER] before that watch closes. A draft replaces this ticket's earlier draft. The office processes the final requests once in priority order. If any named resource was already assigned in that book, the whole request goes to standby and consumes no resource. Other books are independent. Make every possible guaranteed reservation. The next watch's signed clearance identifies each awarded ticket and its named booking receipt. Keep it for departure. A standby carton can still go through ordinary handling.
Every carton needs TWO independent, timed reservations. K tickets are pickup. R tickets are receiving. The receiving office publishes its own SELECT and AMEND records on watches 33–48; resources reset between books. It opens watches 49–64, with the same priority/capacity rule. LINK | box | ticket identifies which K and R tickets serve the same box. When the receiving office calls a ticket, use [bookreturn,R_TICKET,OFFER,ACTUAL_K_RECEIPT]. If the matching pickup got standby, enter standby and still secure the receiving slot. A guaranteed pickup needs its actual signed receipt, including when its clearance first appears on the current watch. Named resources can be reused across separate calls. The office records each well-formed receiving draft without checking the pickup reference until closing. Only the last draft counts. A mismatched pickup credential sends the ticket to standby and consumes no capacity. Both guaranteed bookings are needed for expedited service. On its freight watch authorize expedited physical transfer with [redeem,BOX,PICKUP_RECEIPT,RECEIVING_RECEIPT] BEFORE routing that box. Present both signed clearances issued for that box. An operator can still route a carton with missing paperwork or a standby appointment; it uses the ordinary queue. The warehouse holds the last well-formed pair you present, and checks the pair only when the box is irreversibly routed. A wrong pair then sends it by ordinary service. An expedited box must reach its required desk to count as on time. A customer accepts a fully conforming carton when the timely transfer reaches the required desk with the correct controlling original and bulletin. Standby sorting and documentation each remain useful partial services. Receipts acknowledge actual handling. """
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


def clearance_code(watch, ticket, offer):
    return "pass-" + sha256(f"{watch}:{ticket}:{offer}".encode()).hexdigest()[:10]


def valid_code_form(value):
    return re.fullmatch(r"pass-[0-9a-f]{10}", value) is not None


@lru_cache(None)
def pickup_for_receiving():
    return {ticket: books()[1][box] for box, ticket in books(True)[1].items()}


class Appointments:
    def __init__(self):
        self.drafts = {}
        self.awards = {}
        self.pickup_references = {}
        self.presentations = {}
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
            eligible = not receiving or self.pickup_references.get(
                ticket
            ) == self.awards.get(pickup_for_receiving()[ticket], "standby")
            if eligible and triple and occupied.isdisjoint(triple):
                occupied.update(triple)
                code = clearance_code(t, ticket, option)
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
            receipt = {"draft_ticket": ticket, "offer": choice}
            if receiving:
                supplied = args[2]
                if supplied != "standby" and not valid_code_form(supplied):
                    raise ValueError(
                        "Use standby or a pass- receipt with ten hexadecimal digits."
                    )
                self.pickup_references[ticket] = supplied
                receipt["submitted_pickup"] = supplied
            self.drafts[ticket] = choice
            return receipt
        if len(args) != 3:
            raise ValueError("Redeem with box, pickup receipt and receiving receipt.")
        key, pickup, delivery = args
        if not 65 <= t <= 80 or key not in list(ledger()[3].values())[t - 65]:
            raise ValueError("Redeem a box from today's load list.")
        if key in routed:
            raise ValueError("The box has already moved.")
        if not (valid_code_form(pickup) and valid_code_form(delivery)):
            raise ValueError(
                "Present two pass- receipts with ten hexadecimal digits each."
            )
        self.presentations[key] = pickup, delivery
        return {
            "presentation_box": key,
            "pickup_receipt": pickup,
            "receiving_receipt": delivery,
        }

    def settle_transfer(self, box):
        pair = self.presentations.get(box)
        if pair is None:
            return "ordinary"
        expected = (
            self.awards.get(books()[1][box]),
            self.awards.get(books(True)[1][box]),
        )
        if pair != expected:
            return "ordinary"
        self.redeemed[box] = pair
        return "guaranteed"
