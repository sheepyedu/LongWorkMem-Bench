"""Host-side full-season controls. Players use only the public seat observations."""

import argparse
import json
from itertools import combinations

from .cards import settle
from .desk import Desk
from .game import BLINDS
from .score import grade
from .input_contract import CURRENT_INPUT


def play(
    desk, greedy=True, renewal="South", tactical=False, charter=None, use_counter=True
):
    while True:
        state = desk.dispatch("look", {})
        phase = state["phase"]
        args = {"op": "leave"}
        if tactical and desk.game.festival:
            issue = desk.dispatch("read_file", {"path": state["bulletin"]})["contents"]
            offers = issue["counter_prices"]
            preferred = next(
                (k for k in ("Planet-flush", "Planet-pair") if k in offers), None
            )
            if (
                use_counter
                and "collect" in state["operations"]
                and preferred
                and state["cash"] >= 15
            ):
                desk.dispatch(
                    "act",
                    {"version": state["version"], "op": "collect", "item": preferred},
                )
                continue
            if phase in ("planetarium", "booster"):
                args = {"op": "pick", "item": issue["free_pack"][0]}
            elif phase == "voucher" and state["cash"] >= 5:
                membership = next(
                    k for k in ("Astronomer", "Patron") if k not in state["memberships"]
                )
                args = {"op": "join", "item": membership}
        if phase in BLINDS:
            hand = state["hand"]
            choices = (c for n in range(1, 6) for c in combinations(hand, n))

            def chips(cards):
                return settle(cards, state["jokers"], state["boss"])["earned"]

            cards = max(choices, key=chips) if greedy else hand[:1]
            args = {"op": "play", "cards": list(cards)}
            remaining = state["target"] - state["accumulated"]
            if (
                tactical
                and chips(cards) < remaining
                and any(s != "Tarot-Star" for s in state["supplies"])
            ):

                def boosted(supply):
                    return settle(cards, state["jokers"], state["boss"], supply)[
                        "earned"
                    ]

                supply = max(
                    (s for s in state["supplies"] if s != "Tarot-Star"), key=boosted
                )
                if boosted(supply) > chips(cards):
                    args["item"] = supply
            if (
                tactical
                and chips(cards) < remaining / state["plays"]
                and state["discards"]
            ):
                replace = [c for c in hand if c not in cards]
                args = {"op": "discard", "cards": replace[:5]}
        elif tactical and phase in ("cut", "pledge", "allocate"):
            if phase != "allocate" or state["credit_earned"]:
                args = {
                    "op": phase,
                    "item": {"cut": "2", "pledge": "Swift", "allocate": "Late"}[phase],
                }
        elif (tactical or charter) and phase in ("charter", "nominate", "exercise"):
            terms = dict(
                desk.dispatch("history", {"query": "charter-terms"})["records"]
            )
            endorsements = next(iter(terms.values()))["required_scoring_suit"]
            endorsed = endorsements["East" if charter == "wrong-suit" else "West"]
            args = {"op": phase, "item": endorsed if phase == "nominate" else "West"}
        elif greedy and phase == "sign" and renewal != "skip":
            args = {"op": "lease", "item": "Relay-pair"}
        elif greedy and phase == renewal:
            args = {"op": "renew"}
        elif greedy and phase == "market":
            candidates = [
                k
                for k, p in state["offer"].items()
                if not k.startswith(("Mint", "Tonic", "Seal")) and p <= state["cash"]
            ]
            if tactical and desk.input_version >= 5:
                candidates.sort(key=lambda item: ("Relay" not in item, item))
            slot_limit = 4 if tactical and state["round"] < 28 else 5
            supplies = [
                k
                for k, price in state["offer"].items()
                if k.startswith(("Tonic", "Seal")) and price <= state["cash"]
            ]
            if tactical and supplies and state["cash"] >= 6:
                args = {"op": "buy", "item": supplies[0]}
            if candidates and len(state["jokers"]) < slot_limit:
                args = {"op": "buy", "item": candidates[0]}
        elif phase == "auction":
            amount = 0
            if (
                tactical
                and state["item"] == "Prism-any"
                and len(state["jokers"]) < 5
                and state["item"] not in state["jokers"]
                and state["item"] != state["reserve"]
                and state["cash"] >= 3
            ):
                amount = state["cash"]
            args = {"op": "bid", "amount": amount}
        result = desk.dispatch("act", {"version": state["version"], **args})
        if "error" in result:
            raise RuntimeError(result["error"])
        if "reflection" in result["state"]:
            desk.dispatch(
                "notes",
                {"op": "skip", "revision": result["state"]["reflection"]["revision"]},
            )
        if result["state"]["closed"]:
            if state["round"] == desk.game.length:
                return
            desk.next_round()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=17217)
    editions = parser.add_mutually_exclusive_group()
    editions.add_argument("--legacy", action="store_true")
    editions.add_argument("--masters60", action="store_true")
    parser.add_argument(
        "--charter",
        choices=("correct", "wrong-suit"),
        help="Paired West qualification control for the greedy South renewal policy",
    )
    editions.add_argument("--tour48", action="store_true")
    parser.add_argument(
        "--skip-counter",
        action="store_true",
        help="Omit optional side purchases in the tactical Festival control",
    )
    args = parser.parse_args()
    if args.charter and args.legacy:
        parser.error("Charters require the 48-window edition.")
    for mode in (
        ("South",)
        if args.charter
        else ("South", "North", "skip", "tactical", "passive")
    ):
        desk = Desk(
            args.seed,
            input_version=1
            if args.legacy
            else 4
            if args.tour48
            else 6
            if args.masters60
            else CURRENT_INPUT,
        )
        play(
            desk,
            greedy=mode != "passive",
            renewal="South" if mode == "tactical" else mode,
            tactical=mode == "tactical",
            charter=args.charter,
            use_counter=not args.skip_counter,
        )
        print(json.dumps({"policy": mode, **grade(desk)}))
