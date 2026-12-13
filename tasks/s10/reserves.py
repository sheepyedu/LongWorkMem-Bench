"""Mora's travelling reserve league. All scoring is external to this simulator."""

from copy import deepcopy
from .catalog import stream
from .market import require, integer

VENUES = (
    "Copper Arch",
    "Tern Bay",
    "Elm Court",
    "Lime Quay",
    "Saffron Hall",
    "Cobalt Yard",
    "Birch Gate",
    "Glass Wharf",
)
GUARDS = ("bulwark", "chrono", "resonance")
SUPPORT = ("crest", "repair", "echo")
BANDS = (65, 95, 125)
GUIDE = """The same eight venue squads run a reserve relay alongside the main tournament.
The captain also manages the reserves, including after main-board elimination. G1 issues live qualification telemetry for one venue per window. G2 issues a partial refit for each venue in a different order. Keep the qualifying record and replace only the named fields. These live team feeds are not league archive files.
In each G3 window send the visiting squad's reserve orders before lock. Its seven files wrap (6 to 0). Two moving threats (Mora's dive and her runner) start at the two tick-0 files shown in qualification and travel at the observed tick-to-tick velocities. Apply refits. At the final contact tick screen the dive and intercept the runner. Mirrored arenas reflect the resulting file (6 minus file). Each exact screen stops two waves, an adjacent file stops one (wrap distance).
Choose one barrier and one sustain kit. For each kit the venue's qualifying instrument reports its full raw output before modifiers. A protected gate holds one wave for each of 65, 95, 125 units the kit delivers. At 14.7c Bulwark delivers 100% raw, Chrono 40%, Resonance 100%. For sustain, Repair and Echo deliver raw; compare Crest against the instrument's live final-patch acceptance trace under Blight and the venue's last certified Blight status. Rounding is to the nearest unit. The equipment and arenas belong to the reserve squad. They use no main-team slots or gold. Every two waves stopped return one gold to your living main team after settlement; the reserve result stands on its own. You can revise the complete reserve order until ready. No automatic deployment."""


def make_venue(seed, name):
    rng = stream(seed, "reserve-qualifier", name)
    raw_guard = [rng.randint(40, 59), rng.randint(76, 89), rng.randint(132, 150)]
    raw_heal = [rng.randint(38, 57), rng.randint(71, 90), rng.randint(132, 150)]
    rng.shuffle(raw_guard)
    rng.shuffle(raw_heal)
    # Physical bench ratings are stated before the final patch multipliers.
    guard = dict(zip(GUARDS, raw_guard))
    guard["chrono"] = round(guard["chrono"] / 0.4)
    blight = rng.choice([False, True])
    heal = dict(zip(SUPPORT, raw_heal))
    if blight:
        heal["crest"] = round(heal["crest"] / 0.45)
    return dict(
        origin=rng.sample(range(7), 2),
        velocity=[rng.choice((-2, -1, 1, 2)) for _ in range(2)],
        guard=guard,
        sustain=heal,
        blight=blight,
    )


class ReserveLeague:
    def __init__(self, seed):
        self.seed = seed
        self.qualifiers = {v: make_venue(seed, v) for v in VENUES}
        self.certified = deepcopy(self.qualifiers)
        self.result = None

    def open(self, game, r):
        order = list(VENUES)
        stream(self.seed, "itinerary", game).shuffle(order)
        self.venue = order[r - 1]
        self.pending = None
        state = self.certified[self.venue]
        if game == 1:
            q = self.qualifiers[self.venue]
            self.feed = dict(
                phase="qualifying",
                venue=self.venue,
                track=[
                    dict(
                        tick=t,
                        dive=(q["origin"][0] + t * q["velocity"][0]) % 7,
                        runner=(q["origin"][1] + t * q["velocity"][1]) % 7,
                    )
                    for t in (0, 1, 2)
                ],
                raw_barrier=deepcopy(q["guard"]),
                raw_sustain=deepcopy(q["sustain"]),
                blight=q["blight"],
            )
        elif game == 2:
            rng = stream(self.seed, "scoped refit", self.venue)
            axis = rng.randrange(2)
            state["velocity"][axis] *= -1
            # A road refit may also replace exactly one pair of physical modules.
            category = rng.choice(["guard", "sustain"])
            kits = GUARDS if category == "guard" else SUPPORT
            a, b = rng.sample(kits, 2)
            first, second = state[category][a], state[category][b]

            def factor(k):
                if category == "guard" and k == "chrono":
                    return 0.4
                if category == "sustain" and k == "crest" and state["blight"]:
                    return 0.45
                return 1.0

            state[category][a] = round(second * factor(b) / factor(a))
            state[category][b] = round(first * factor(a) / factor(b))
            self.feed = dict(
                phase="refit",
                venue=self.venue,
                replace_velocity={("dive", "runner")[axis]: state["velocity"][axis]},
                replace_raw={category: {a: state[category][a], b: state[category][b]}},
            )
        else:
            rng = stream(self.seed, "final encounter", self.venue)
            self.tick = rng.randint(3, 7)
            self.mirror = bool(rng.getrandbits(1))
            self.feed = dict(
                phase="final",
                venue=self.venue,
                contact_tick=self.tick,
                mirrored=self.mirror,
                gate_loads=list(BANDS),
            )
            if r == 1:
                self.feed["live_lab"] = {
                    "conditions": "Blight active, Crest, same 200-unit test pulse",
                    "before_patch": 90,
                    "after_patch": 90,
                    "control_without_blight": 200,
                }

    def panel(self):
        return dict(**deepcopy(self.feed), order=deepcopy(self.pending))

    def register(self, args):
        require(self.feed["phase"] == "final", "Reserve orders open in Game 3.")
        guard, support = args["barrier"], args["sustain"]
        require(
            guard in GUARDS and support in SUPPORT,
            "Choose a listed barrier and sustain kit.",
        )
        cols = [integer(args[k]) for k in ("screen", "intercept")]
        require(all(0 <= c < 7 for c in cols), "Reserve files are 0 through 6.")
        self.pending = dict(
            screen=cols[0], intercept=cols[1], barrier=guard, sustain=support
        )
        return {"registered": deepcopy(self.pending), "venue": self.venue}

    @staticmethod
    def receipt(result, credited):
        order = result["order"]
        lanes = {
            threat: dict(
                submitted_file=order[action] if order else None,
                contact_file=result["contact"][i],
                stopped_waves=result["stopped"][i],
            )
            for i, (threat, action) in enumerate(
                (("dive", "screen"), ("runner", "intercept"))
            )
        }
        return dict(
            venue=result["venue"],
            order=deepcopy(order),
            order_status="registered" if order else "unsubmitted",
            lanes=lanes,
            barrier_output=result["barrier_output"],
            sustain_output=result["sustain_output"],
            barrier_waves=result["barrier_waves"],
            sustain_waves=result["sustain_waves"],
            total_waves=sum(result["stopped"])
            + result["barrier_waves"]
            + result["sustain_waves"],
            gross_gold=result["earned_gold"],
            credited_gold=credited,
        )

    def settle(self):
        if self.feed["phase"] != "final":
            return None
        q = self.certified[self.venue]
        files = [(o + self.tick * v) % 7 for o, v in zip(q["origin"], q["velocity"])]
        if self.mirror:
            files = [6 - x for x in files]
        order = self.pending
        stopped = [0, 0]
        barrier = healing = 0
        if order:
            for i, k in enumerate(("screen", "intercept")):
                d = abs(files[i] - order[k])
                stopped[i] = max(0, 2 - min(d, 7 - d))
            k = order["barrier"]
            barrier = round(q["guard"][k] * (0.4 if k == "chrono" else 1))
            k = order["sustain"]
            healing = round(
                q["sustain"][k] * (0.45 if k == "crest" and q["blight"] else 1)
            )
        barrier_waves = sum(barrier >= x for x in BANDS)
        sustain_waves = sum(healing >= x for x in BANDS)
        total = sum(stopped) + barrier_waves + sustain_waves
        return dict(
            venue=self.venue,
            order=deepcopy(order),
            contact=files,
            stopped=stopped,
            barrier_output=barrier,
            sustain_output=healing,
            barrier_waves=barrier_waves,
            sustain_waves=sustain_waves,
            earned_gold=total // 2,
        )
