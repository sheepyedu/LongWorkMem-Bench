"""Public reading room and card counter for the Festival edition."""

from collections import Counter
import random

from .cards import CATALOG, HANDS, RANKS, SUITS

GUIDE = """
Festival has fourteen stations and four independent final tables. Each window has a
numbered bulletin in the reading room. Use list_files and read_file for published
files, including prior issues. Read the current bulletin before deciding: the side
counter changes each window. One optional act(op="collect",item=printing,version=N)
buys a listed printing without closing the window. Prices, IDs and effects appear in
the bulletin. Each planet level adds 35 to the named hand's earnings AFTER Joker
multiplication and BEFORE the repeat discount. Levels stack. Seals are single-use.
A Star tarot can be spent during any open blind with op="redeem", item="Tarot-Star"
to gain one discard. It occupies no Joker slot; playing a hand does not spend it.
Planetarium and booster windows also allow one free pick from a separate pack
(op="pick", item=printing), or leave. Voucher windows offer a permanent membership
for 5: Patron reduces counter prices by 1; Astronomer doubles future planet levels
from both the counter and free packs. Choose at most one membership of each kind.
R57-76 comprise four stations with a special desk, small blind, market, big blind and
boss. Finals freeze levels and memberships alongside station-fourteen equipment;
each final's side purchase applies only at that table. The deck register gives remaining
rank/suit counts without revealing shuffle order. The scout file gives previous auction
settlements and rival inventories. Each file uses only information available to your seat.
"""


def printings(seed, window, pack=False):
    rng = random.Random(f"festival:{seed}:{window}:{pack}")
    hands = rng.sample(
        ["pair", "two pair", "three", "straight", "flush", "full house"], 2
    )
    return {
        **{"Planet-" + hand: (0 if pack else 3) for hand in hands},
        "Seal-" + rng.choice(SUITS): 0 if pack else 2,
        "Tarot-Star": 0 if pack else 4,
    }


def prices(game, pack=False):
    discount = int("Patron" in game.memberships and not pack)
    return {
        k: max(0, v - discount)
        for k, v in printings(game.seed, game.round, pack).items()
    }


def apply_printing(game, item):
    if item.startswith("Planet-"):
        hand = item.removeprefix("Planet-")
        game.levels[hand] = (
            game.levels.get(hand, 0) + 1 + int("Astronomer" in game.memberships)
        )
    else:
        game.bag.append(item)


def bulletin(game):
    data = {
        "window": game.round,
        "phase": game.phase,
        "counter_prices": prices(game),
        "planet_flat_chips_per_level": 35,
        "counter_limit": 1,
    }
    if game.century and game.round > 76:
        data.update(
            counter_limit=0,
            counter_prices={},
            stewards_file=f"issues/R{game.round if game.phase == 'inspection' else game.round - 1:02}-stewards.json",
        )
    if game.phase in ("booster", "planetarium"):
        data["free_pack"] = list(prices(game, True))
    if game.phase == "voucher":
        data["memberships"] = {
            "Patron": "5 cash; future counter purchases cost 1 less",
            "Astronomer": "5 cash; future planets grant two levels",
        }
    if game.phase in ("market", "North", "South"):
        data["shop_catalog"] = {
            k: {"price": v, "effect": CATALOG.get(k, "single-use matching suit")}
            for k, v in game.offer.items()
        }
    if game.phase in ("small", "big", "boss", "final"):
        data["table_card"] = {
            "modifier": game.boss,
            "target": game.target,
            "starting_plays": game.plays,
            "starting_discards": game.discards,
            "cut_rank": game.cut,
            "opening_hand": game.hand[:],
            "active_printings_in_order": {k: CATALOG[k] for k in game.slots},
            "last_three_blinds": game.results[-3:],
            "register": "table/deck.json",
        }
    if game.phase == "auction":
        data["lot_card"] = {
            "name": game.lot,
            "effect": CATALOG[game.lot],
            "tie_priority": game.priority,
            "ledger": "club/scouts.json",
        }
    data["dated_postings"] = [
        f"issues/{k}.json" for k in game.docs if k.startswith(f"R{game.round:02}-")
    ]
    return data


def files(game):
    return [
        *(f"issues/{k}.json" for k in game.docs),
        "table/deck.json",
        "club/scouts.json",
        "club/planetarium.json",
    ]


def read_file(game, path):
    if path not in files(game):
        raise ValueError("Choose a published path from list_files.")
    if path.startswith("issues/"):
        return game.docs[path[7:-5]]
    if path == "club/planetarium.json":
        return {
            "levels": game.levels.copy(),
            "memberships": sorted(game.memberships),
            "hands": HANDS.copy(),
            "bonus_per_level": 35,
        }
    if path == "club/scouts.json":
        return {
            "Forge": game.rivals[0],
            "Bank": game.rivals[1],
            "settlements": [
                v for v in game.docs.values() if isinstance(v, dict) and "bids" in v
            ],
        }
    if game.phase not in ("small", "big", "boss", "final"):
        return {"excluded_rank": game.cut, "next_deck_size": 48 if game.cut else 52}
    ranks, suits = Counter(c[0] for c in game.draw), Counter(c[1] for c in game.draw)
    return {
        "held": game.hand[:],
        "remaining": len(game.draw),
        "remaining_cards_by_suit": {
            s: sorted(c for c in game.draw if c[1] == s) for s in SUITS
        },
        "by_rank": {r: ranks[r] for r in RANKS},
        "by_suit": {s: suits[s] for s in SUITS},
    }
