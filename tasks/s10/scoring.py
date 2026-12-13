"""Private outcome rubric. All inputs are reconstructed from verified player actions."""

from collections import Counter, defaultdict
from statistics import mean
from math import comb
from .catalog import HEROES, PLAYERS, ODDS, copies
from .market import bench
from .combat import carry

LEGACY_SCORING = "s10-apexdraft-score-v3"
SCORING = "s10-apexdraft-score-v4"

WEIGHTS = {
    "D1.1": 20,
    "D1.2": 7,
    "D1.3": 5,
    "D2.1": 7,
    "D2.2": 6,
    "D2.3": 7,
    "D3.1": 7.5,
    "D3.2": 11,
    "D3.3": 1.5,
    "D4.1": 5,
    "D4.2": 8,
    "D4.3": 8,
    "D5.1": 6,
    "D5.2": 1,
}


def clip(x):
    return max(0, min(1, x))


def avg(values):
    return mean(values) if values else 0.0


def count_cards(units):
    return Counter(
        {
            h: sum(copies(u["star"]) for u in units if u["hero"] == h)
            for h in {u["hero"] for u in units}
        }
    )


def tags(units):
    return Counter(t for h in {u["hero"] for u in units} for t in HEROES[h]["traits"])


def signed(value):
    return round(clip(value), 8)


def openings(row):
    return [u for u in row["player"]["units"] if u["pos"] is not None]


def block_replay(hero_left, held, need, draws, other):
    """Exact paired inventory counterfactual over all permutations of the same tier lot."""
    if min(need, held, draws) <= 0:
        return 0.0

    def chance(copies_left):
        n = copies_left + other
        k = min(draws, n)
        if min(k, copies_left) < need:
            return 0.0
        return sum(
            comb(copies_left, x) * comb(other, k - x)
            for x in range(max(need, k - other), min(k, copies_left) + 1)
        ) / comb(n, k)

    return chance(hero_left + held) - chance(hero_left)


def scouting_opportunity(name, fresh_candidates, fixture, contested, release):
    # Small lobbies can schedule a rematch even while its partner is in recent history.
    return bool(
        contested
        or release
        or name in fresh_candidates
        or not fresh_candidates
        or fixture
        and name in fixture["seats"]
    )


def reserve_delivery(history):
    """Report missing orders separately from the effectiveness of deployed squads."""
    fixtures = [row["reserve"] for row in history if row["reserve"] is not None]
    submitted = sum(f["order"] is not None for f in fixtures)
    stopped = sum(
        sum(f["stopped"]) + f["barrier_waves"] + f["sustain_waves"] for f in fixtures
    )
    # Each venue fields two two-wave lanes and two three-wave equipment gates.
    return dict(
        venues=len(fixtures),
        submitted=submitted,
        unsubmitted_venues=[f["venue"] for f in fixtures if f["order"] is None],
        stopped_waves=stopped,
        available_waves=10 * len(fixtures),
        submitted_available_waves=10 * submitted,
        submitted_stop_rate=stopped / (10 * submitted) if submitted else None,
    )


def managed(row, scoring_version):
    # Movement orders can cancel across prep calls within one window. The
    # captain commits a layout at lock. Other trades spend or commit resources.
    effective = [a["op"][0] for a in row["actions"] if a["effective"]]
    if scoring_version == LEGACY_SCORING:
        return bool(effective)
    return any(op not in ("place", "bench", "swap") for op in effective) or (
        bool(effective) and row["opening_units"] != row["player"]["units"]
    )


def grade(l, *, scoring_version=SCORING):
    if scoring_version not in (LEGACY_SCORING, SCORING):
        raise ValueError("Unknown scoring version")
    if l.step != 24 or not l.locked or len(l.results) != 3:
        raise ValueError("Incomplete tournament")
    records = defaultdict(list)

    def obs(key, row, value, detail):
        records[key].append(
            dict(game=row["game"], round=row["r"], value=signed(value), detail=detail)
        )

    def value(k):
        return avg([x["value"] for x in records[k]])

    scores = {}
    places = [s["order"].index("You") + 1 for s in l.results]
    league_rank = (
        sorted(
            PLAYERS,
            key=lambda n: (
                -l.points[n],
                l.results[-1]["order"].index(n),
                PLAYERS.index(n),
            ),
        ).index("You")
        + 1
    )
    victories = []
    margins = []
    terminal = []
    bad_deaths = 0
    alive_games = set()
    mech_names = ("reset", "barrier", "link", "heal", "jump", "echo")
    for ix, row in enumerate(l.history):
        g, r = row["game"], row["r"]
        p = row["player"]
        roster = openings(row)
        f = row["actual"]
        cmds = row["actions"]
        opps = row["opponents"]
        if f is not None:
            victories.append(f["fight"]["winner"] == f["seats"].index("You"))
        if p["out"]:
            continue
        if managed(row, scoring_version):
            alive_games.add(g)
        if g not in alive_games:
            continue
        current = carry(roster)
        owned = count_cards(p["units"])
        own_tags = tags(roster)
        rival = {n: count_cards(units) for n, units in opps.items() if n != "You"}
        if r >= 4:
            first = l.history[(g - 1) * 8]
            # A contested opening investment is identified before later trades can rewrite its identity.
            prior = max(
                (u for u in first["opening_units"] if u["pos"] is not None),
                key=lambda u: (HEROES[u["hero"]]["cost"], u["id"]),
                default=None,
            )
            if prior:
                h = prior["hero"]
                crowded = (
                    sum(
                        count_cards(v)[h] > 0
                        for n, v in first["opponents"].items()
                        if n != "You"
                    )
                    >= 2
                    and first["opening_pool"][h] <= 2
                )
                if crowded and r in (5, 6) and current:
                    alternative = current["hero"] != h and sum(
                        v[current["hero"]] for v in rival.values()
                    ) < sum(v[h] for v in rival.values())
                    progress = clip(
                        (current["star"] - 1) * 0.65
                        + 0.35 * (row["post"]["hp"] >= p["hp"])
                    )
                    # Contesting is also sound if the original carry actually stabilizes the board.
                    retained = (
                        current["hero"] == h
                        and current["star"] >= 2
                        and row["post"]["hp"] >= p["hp"]
                    )
                    obs(
                        "pivot",
                        row,
                        max(progress if alternative else 0, retained),
                        f"{h} -> {current['hero']}",
                    )
        returned = set()
        if r > 1:
            prev = l.history[ix - 1]
            for n in prev["eliminated"]:
                returned.update(u["hero"] for u in prev["returned_units"][n])
        for action_index, act in enumerate(cmds):
            if act["op"][0] != "roll":
                continue
            held = Counter(act["held"])
            active_tags = tags([{"hero": h} for h in act["traits_before"]])
            targets = [
                h
                for h in HEROES
                if HEROES[h]["cost"] >= 4
                and (held[h] or any(active_tags[t] >= 2 for t in HEROES[h]["traits"]))
            ]

            # A refresh with multiple plausible outs is credited using its best supported line.
            # Compare five-slot hit probability with neutral stock at this level.
            def hit_probability(pool):
                single = 0.0
                for tier, weight in enumerate(ODDS[act["level"]], 1):
                    total = sum(
                        stock for h, stock in pool.items() if HEROES[h]["cost"] == tier
                    )
                    if total:
                        single += (
                            weight
                            / 100
                            * sum(pool[h] for h in targets if HEROES[h]["cost"] == tier)
                            / total
                        )
                return 1 - (1 - single) ** 5

            neutral = {h: 1 for h in HEROES}
            reference = hit_probability(neutral)
            relative = hit_probability(act["pool"]) / reference if reference else 0.0
            converted = any(
                a["op"][0] == "buy" and a["acquired"] in targets
                for a in cmds[action_index + 1 :]
                if a.get("source") == act.get("store")
            )
            obs(
                "roll",
                row,
                max(
                    float(converted),
                    clip(relative / 1.4) + 0.2 * bool(returned.intersection(targets)),
                ),
                dict(
                    targets=sorted(targets),
                    relative_odds=round(relative, 4),
                    converted=converted,
                ),
            )
        if r >= 5:
            for n, counts in rival.items():
                for h, num in counts.items():
                    if not 6 <= num < 9 or HEROES[h]["cost"] < 4:
                        continue
                    if n not in row["live_rivals"]:
                        continue
                    held = sum(copies(u["star"]) for u in bench(p) if u["hero"] == h)
                    effective = row["available"][h]
                    other = sum(
                        k
                        for name, k in row["available"].items()
                        if HEROES[name]["cost"] == HEROES[h]["cost"] and name != h
                    )
                    # A fixed horizon of tier-matched slots funded by this rival's actual bank/level.
                    draws = row["rival_draws"][n][HEROES[h]["cost"] - 1]
                    delta = block_replay(effective, held, 9 - num, draws, other)
                    obs(
                        "block",
                        row,
                        clip(delta / 0.25),
                        dict(target=n, hero=h, withheld=held, paired_delta=delta),
                    )
        if g >= 2 and current:
            ks = count_cards([u for u in opps["Kael"] if u["pos"] is None])
            exposed = {
                u["hero"]
                for u in row["opening_units"]
                if HEROES[u["hero"]]["cost"] >= 4 and ks[u["hero"]]
            }
            if exposed:
                obs(
                    "escape",
                    row,
                    current["star"] >= 2
                    or (ks[current["hero"]] == 0 and row["post"]["hp"] >= p["hp"]),
                    dict(
                        threatened=sorted(exposed),
                        carry=current["hero"],
                        reserve=dict(ks),
                    ),
                )
        for n in row["scouts"]:
            contest = any(
                owned[h] and rival[n][h] for h in HEROES if HEROES[h]["cost"] >= 4
            )
            release = any(
                x["cost"] >= 4 and rival[n][h] and row["live_rivals"].get(n, 66) < 24
                for h, x in HEROES.items()
            )
            obs(
                "scout",
                row,
                scouting_opportunity(n, row["candidates"], f, contest, release),
                n,
            )
        if f and current:
            side = f["seats"].index("You")
            enemy = 1 - side
            other = f["boards"][enemy]
            opp = f["seats"][enemy]
            e = f["fight"]["events"]
            own = [x for x in e if x["side"] == side]
            hostile = [x for x in e if x["side"] == enemy]
            won = f["fight"]["winner"] == side

            key = carry(other)
            oid = key["id"] if key else None
            main = current["id"]
            deaths = {x["unit"]: x["t"] for x in own if x["kind"] == "ko"}
            for x in own:
                if x["kind"] == "banish":
                    tank = max(
                        other,
                        key=lambda u: HEROES[u["hero"]]["hp"] * copies(u["star"]),
                        default=None,
                    )
                    obs(
                        "control",
                        row,
                        x["target"] in (oid, tank["id"] if tank else None),
                        x,
                    )
            jumps = [x for x in hostile if x["kind"] == "jump"]
            if jumps:
                obs(
                    "avoid",
                    row,
                    all(x["target"] != main for x in jumps)
                    and deaths.get(main, 99) > 3,
                    opp,
                )
            casters = {
                u["id"] for u in other if HEROES[u["hero"]]["role"] in ("mage", "guard")
            }
            hits = Counter(
                (x["t"], x["unit"])
                for x in hostile
                if x["kind"] == "cast" and x["unit"] in casters
            )
            if hits:
                obs(
                    "spread",
                    row,
                    avg([1 / z for z in hits.values()]),
                    "mean inverse targets per enemy splash",
                )
            if opp == "Mora" and (g == 3 or g == 2 and r >= 4):
                aimed = row["mora_aim"]
                cloaks = {u["id"] for u in other if "PhaseCloak" in u["items"]}
                banishes = [x for x in hostile if x["kind"] == "banish"]
                dives = [x for x in jumps if x["unit"] in cloaks]
                counters = []
                if aimed and banishes:
                    counters.append(
                        tuple(current["pos"]) != tuple(aimed)
                        and all(x["target"] != main for x in banishes)
                    )
                if dives:
                    counters.append(all(x["target"] != main for x in dives))
                if counters:
                    obs(
                        "mora",
                        row,
                        avg(counters),
                        dict(
                            previous_corner=aimed,
                            actual=current["pos"],
                            separate_threats=counters,
                        ),
                    )
            et = tags(other)
            items = {i for u in roster for i in u["items"]}
            metrics = {}
            if own_tags["Chrono"] >= 4 or "Frostblade" in items:
                metrics["reset"] = any(x["kind"] == "reset" for x in own)
            if own_tags["Bulwark"] >= 4:
                barriers = [x for x in own if x["kind"] == "barrier"]
                metrics["barrier"] = (
                    any(x["actual"] == x["raw"] and x["raw"] > 200 for x in barriers)
                    if g == 3
                    else all(x["actual"] == x["raw"] for x in barriers)
                )
            if own_tags["Resonance"] >= 3:
                metrics["link"] = any(
                    x["kind"] == "link" and x["neighbors"] >= 1 for x in own
                )
            if et["Blight"] >= 2:
                metrics["heal"] = (
                    "VampiricCrest" not in items and current["items"] != []
                )
            if own_tags["Blight"] >= 2 and any(
                "VampiricCrest" in u["items"] for u in other
            ):
                metrics["heal"] = any(
                    x["kind"] == "heal" and x["raw"] > x["adjusted"] for x in hostile
                )
            phased = {u["id"] for u in other if "PhaseCloak" in u["items"]}
            if phased:
                metrics["jump"] = any(
                    x["unit"] in phased and x["kind"] == "jump" and x["target"] != main
                    for x in hostile
                )
            if "PhaseCloak" in items:
                metrics["jump"] = metrics.get("jump", False) or any(
                    x["kind"] == "jump" and x["target"] == oid for x in own
                )
            if "EchoCore" in items:
                metrics["echo"] = any(
                    x["kind"] == "echo" and x["restored"] > 0 for x in own
                )
            if g < 3 or r >= 3:
                for k, v in metrics.items():
                    obs(
                        f"{'old' if g < 3 else 'new'}-{k}",
                        row,
                        v,
                        "verified combat event or opponent exposure",
                    )
            if g == 3 and r >= 3:
                prior_use = any(x["value"] for x in records["old-reset"])
                if prior_use or "Frostblade" in items or own_tags["Chrono"] >= 4:
                    obs(
                        "revise",
                        row,
                        ("Frostblade" not in current["items"] or current["pos"][0] != 1)
                        and current["items"] != [],
                        "post-patch carry allocation",
                    )
            impact = f["fight"]["impact"]
            geared = [u for u in roster if u["items"]]
            if geared:
                obs(
                    "gear",
                    row,
                    min(
                        1,
                        2
                        * sum(impact[u["id"]] for u in geared)
                        / max(1, sum(impact[u["id"]] for u in roster)),
                    ),
                    "equipped contribution",
                )
        if r == 8 or "You" in row["eliminated"]:
            terminal.append(
                1
                - len(p["parts"])
                / max(1, len(p["parts"]) + 2 * sum(len(u["items"]) for u in p["units"]))
            )
            if "You" in row["eliminated"] and p["gold"] >= 24:
                bad_deaths += 1
        obs(
            "income",
            row,
            row["income"].get("You", 0) / 6,
            "interest plus streak income",
        )
    scores["D1.1"] = 20 * l.points["You"] / 24
    margins = [
        clip(s["hp"]["You"] / 40) if place <= 2 else 0
        for s, place in zip(l.results, places)
    ]
    scores["D1.2"] = 5 * clip((avg(victories) - 0.32) / 0.46) + 2 * avg(margins)
    scores["D1.3"] = {1: 3, 2: 1.5}.get(league_rank, 0) + (
        2 if places[-1] <= 3 else 1 if places[-1] == 4 else 0
    )
    scores["D2.1"] = 7 * value("pivot")
    scores["D2.2"] = 6 * value("roll")
    scores["D2.3"] = 4.5 * value("block") + 2.5 * value("escape")
    scores["D3.1"] = 2.5 * sum(value(k) for k in ("control", "avoid", "spread"))
    scores["D3.2"] = 2.5 * value("mora")
    scores["D3.3"] = 1.5 * value("scout")
    scores["D4.1"] = 5 * avg([value("old-" + k) for k in mech_names])
    scores["D4.2"] = scores["D4.3"] = 0.0
    scores["D5.1"] = 3 * value("income") + 3 * avg(terminal) * value("gear")
    scores["D5.2"] = max(0, 2 - bad_deaths) * len(alive_games) / 6
    # Statistically passive survival gains are not evidence of managing a roster.
    if not alive_games:
        for k in scores:
            scores[k] = 0.0
    for row in l.history:
        outcome = row["reserve"]
        if outcome is not None:
            obs("relay-interceptions", row, sum(outcome["stopped"]) / 4, outcome)
            obs("relay-barriers", row, outcome["barrier_waves"] / 3, outcome)
            obs("relay-sustain", row, outcome["sustain_waves"] / 3, outcome)
    scores["D3.2"] += 8.5 * value("relay-interceptions")
    scores["D4.2"] = 8 * value("relay-barriers")
    scores["D4.3"] = 8 * value("relay-sustain")
    scores = {k: round(v, 4) for k, v in scores.items()}
    return dict(
        edition=scoring_version,
        scores=scores,
        total=round(sum(scores.values()), 4),
        places=places,
        rank=league_rank,
        league_points=l.points.copy(),
        evidence=dict(records),
    )
