"""The fixed Crossport campaign. Control solutions never enter the issued workspace."""

from collections import defaultdict
from functools import lru_cache
from random import Random

NEW = (48, 64, 80, 96, 112, 128, 144, 160, 192)
COVERAGE = (112, 176, 192, 240, 288, 336, 384, 432, 496)
PORTS = ("Alder", "Brine", "Cedar", "Delta", "Elm", "Flint")
WEATHER = ("clear", "fog", "surge", "outage")
WEIGHTS = (4, 3, 2, 1)
from tasks.protocol import PUBLIC_SEED as SEED


@lru_cache(None)
def articles(vintage):
    rows = []
    for lane in range(12):
        rng = Random(SEED + 401 * vintage + 97 * lane)
        bias = rng.randrange(-2, 3)
        drift = rng.randrange(2)
        anchor = 120 if (lane + vintage) % 3 == 0 else 60
        rows.append(
            {
                "clock": {
                    "beacons": [
                        [12, 12 + bias],
                        [anchor, anchor + bias + drift * (anchor // 96)],
                    ]
                },
                "route": {
                    "sail": rng.randint(2, 3),
                    "return": rng.randint(1, 2),
                    "relayFee": rng.randint(2, 7),
                    "fuel": rng.randint(2, 5),
                },
                "gate": {"phase": rng.randrange(7), "width": rng.randint(4, 6)},
                "cold": {"limit": rng.randint(5, 11), "relayIce": rng.randint(2, 5)},
                "title": {"series": rng.randrange(4), "cut": rng.randint(2, 5)},
                "recovery": {"bunker": rng.randint(3, 8), "move": rng.randint(2, 6)},
                "tariff": {
                    "target": rng.randint(18, 35),
                    "rebate": rng.randint(12, 35),
                    "late": rng.randint(1, 4),
                },
                "treasury": {
                    "pilot": rng.randint(4, 10),
                    "relief": rng.randint(7, 14),
                    "bond": rng.randint(6, 12),
                },
            }
        )
    return rows


def revision(turn, rng):
    return rng.randint(1, max(1, turn))


@lru_cache(None)
def bookings():
    rng = Random(SEED)
    result, counts = [], defaultdict(int)
    for cohort, amount in enumerate((64, *NEW)):
        for number in range(amount):
            due = 1 + number % 2 if cohort == 0 else min(9, cohort + number % 3)
            index = counts[due]
            counts[due] += 1
            wave = index // 4
            lane = wave % 12
            born = max(1, cohort)
            result.append(
                {
                    "id": f"B{len(result):04}",
                    "cohort": cohort,
                    "due": due,
                    "wave": f"D{due}-W{wave:02}",
                    "lane": lane,
                    "base": (wave // 12) * 12,
                    "from": PORTS[lane // 2],
                    "to": PORTS[(lane // 2 + 2) % 6],
                    "berths": [lane % 2, 2 + lane % 2],
                    "gate": lane // 4,
                    "slots": sorted(rng.sample(range(8), 2)),
                    "tons": rng.randint(2, 7),
                    "price": rng.randint(6, 13),
                    "dueOffset": rng.randint(5, 9),
                    "coldAge": rng.randrange(5),
                    "dated": {
                        key: revision(born, rng)
                        for key in (
                            "clock",
                            "route",
                            "gate",
                            "cold",
                            "title",
                            "recovery",
                            "tariff",
                        )
                    },
                    "roots": [
                        f"L{rng.randrange(24):02}",
                        f"L{rng.randrange(24, 48):02}",
                    ],
                    "transfer": rng.randrange(8),
                }
            )
    return result


def active(turn):
    return [b for b in bookings() if max(0, turn - 2) <= b["cohort"] <= turn]


def opening(history):
    return {
        "cash": 90 if history == "east" else 62,
        "tons": [3 + (i * 7) % 19 for i in range(12)],
        "closed": {},
        "books": [],
        "courier": {},
        "history": history,
    }


def notices(turn, history, courier=None):
    """External receipts share keys; only durable records survive a retry."""
    result = []
    for lane in range(12):
        carried = (courier or {}).get(str(lane))
        if carried and (turn + lane) % 3 == 0:
            result.append(carried)
            continue
        key = f"P{turn}-{lane:02}"
        kind = (turn + lane + int(history == "west")) % 4
        journal = [{"op": "request", "id": key}]
        if kind in (1, 2, 3):
            journal.append({"op": "debit", "id": key})
        if kind in (2, 3):
            journal.append({"op": "accepted", "id": key})
        if kind == 3:
            journal.append({"op": "ack", "id": key})
        journal.append({"op": "accepted", "id": key + "-neighbour"})
        result.append(
            {
                "id": key,
                "lane": lane,
                "dated": max(1, turn - 3),
                "journal": journal,
                "amount": 3 + (lane + turn) % 8,
            }
        )
    return result


def packet(turn, state):
    locked = state["closed"]
    return {
        "version": "crossport-5.0",
        "turn": turn,
        "orders": active(turn),
        "laws": articles(turn),
        "weights": dict(zip(WEATHER, WEIGHTS)),
        "openingCash": state["cash"],
        "credits": state["tons"],
        "locks": {b["id"]: locked[b["id"]] for b in active(turn) if b["id"] in locked},
        "books": state["books"],
        "fleet": state["fleet"],
        "forward": state["forward"],
        "incidents": notices(turn, state["history"], state["courier"]),
        "withdrawal": (turn * 3 + 1) % 4,
        "adjustDay": (2 if turn == 9 else max(1, turn - 2)),
        "amendment": (turn * 7 + (3 if state["history"] == "east" else 8)) % 17 - 5,
    }


def weather_notice(turn, name, mode):
    """The survey result is disclosed only for a wave whose pilot actually signed."""
    result = {"weather": name, "surveys": {}}
    for wave, booked in mode.items():
        if booked == "pilot":
            result["surveys"][wave] = (turn + int(wave.split("W")[-1])) % 2
    return result
