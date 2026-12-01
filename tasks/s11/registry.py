"""Public Grayhaven calendar and source material for the Clocktower registry edition."""

from dataclasses import dataclass
from .world import PEOPLE, SITES, GRAPH, seeded, routes

EDITION = "grayhaven-four-dockets-3"
CASES = ("East-17", "West-17", "North-42", "Belfry-42")
LANES = ("east", "west", "reef")
FORMS = ("original", "duplicate")
FLEETS = {
    "pilot": ("Wren", "Heron"),
    "freight": ("Elm", "Ash"),
    "mail": ("Lark", "Swan"),
}
NAMES = ("East release", "West countersignature", "North recovery", "Belfry succession")
OFFICES = ("Customs", "Drydock", "FerryTerminal", "Clocktower")
LEAVES = ("crossindex", "impressions", "commissions")
PRIMARY = ("appointment", "alignment", "transfer", "arrival")
CIVIC = ("harbor-in", "harbor-out", "clock-in", "clock-out", "annul-in", "annul-out")
STAGES = {
    "crossindex": (1, 2, 3, 4),
    "impressions": (5, 6, 7, 8),
    "commissions": (9, 10, 11, 12),
    "appointment": (9, 10, 11, 12),
    "alignment": (14, 16, 18, 20),
    "transfer": (23, 24, 26, 27),
    "arrival": (30, 31, 32, 33),
    "changed": (19, 21, 22, 25),
    "exempt": (28, 29, 34, 35),
    "bond": (13, 15, 17, 41),
}
CIVIC_DAYS = (36, 37, 38, 39, 40, 42)
HANDOFF = ("appointment", "alignment", "transfer", "arrival", "changed", "exempt")
FINAL_DAY = 42
MAX_DAYS = 70
FILING = "Closing register"


def clock(w):
    d = (w + 1) // 2
    return d, (d - 1) // 7 + 1, (d - 1) % 7 + 1, "morning" if w % 2 else "evening"


@dataclass(frozen=True)
class Ticket:
    name: str
    case: str
    stage: str
    day: int
    tab: int
    earlier: tuple = ()

    def public(self, names):
        return dict(
            ticket=self.name,
            docket=self.case,
            service="review" if self.stage in ("changed", "exempt") else self.stage,
            service_day=self.day,
            index_alias=names[self.tab],
            acceptable_titles=list(self.earlier),
        )


def code(rng, prefix):
    return prefix + "-" + str(rng.randrange(100000, 999999))


def sample(seed, case):
    """Three independent public volumes. Only their composite keys identify a sheet."""
    i = CASES.index(case)
    rng = seeded(seed, "instruments-v3", case)
    aliases = rng.sample(
        [
            "Ivory",
            "Opal",
            "Juniper",
            "Cedar",
            "Silver",
            "Ochre",
            "Reed",
            "Pearl",
            "Indigo",
            "Quartz",
            "Alder",
            "Rush",
        ],
        6,
    )
    marks = rng.sample(
        [
            "broken arch",
            "paired oar",
            "three knots",
            "crescent",
            "twin bell",
            "rail bar",
            "wheel",
            "four eyes",
            "salt line",
            "split lamp",
            "crown",
            "rope",
        ],
        6,
    )
    chairs = rng.sample(list(PEOPLE), 6)
    reliefs = rng.sample([x for x in PEOPLE if x not in chairs], 6)
    roots = []
    prints = []
    legal = []
    authmark = code(rng, "FAC")
    issue = code(rng, "OR")
    for n in range(6):
        lane = LANES[n // 2]
        form = FORMS[n % 2]
        leaf = code(rng, "L")
        chair = chairs[n]
        if i == 0 and n in (0, 1):
            chair = "Surveyor"
        deputy = reliefs[n] if reliefs[n] != chair else "Clerk"
        press = marks[n]
        cut = code(rng, "CUT")
        folio = f"{17 if i < 2 else 42}-{n // 2 + 1}"
        notch = ("wax", "linen")[n % 2] if i % 2 == 0 else ("linen", "wax")[n % 2]
        roots.append(
            dict(
                alias=aliases[n],
                folio=folio,
                notch=notch,
                copy_of=issue,
                desk=OFFICES[i],
                reference=code(rng, "IX"),
            )
        )
        prints.append(
            dict(
                folio=folio,
                notch=notch,
                lane=lane,
                form=form,
                press=press,
                cut=cut,
                exhibit=leaf,
                first_landing=OFFICES[i],
                binder=case,
            )
        )
        legal.append(
            dict(
                press=press,
                lane=lane,
                chair=chair,
                deputy=deputy,
                fleet=tuple(FLEETS)[(n + i) % 3],
                home_berth=SITES[(2 * n + i) % 9],
                endorsement=code(rng, "WAX"),
                warrant=code(rng, "ORD"),
            )
        )
    return dict(
        aliases=aliases, roots=roots, prints=prints, legal=legal, facsimile=authmark
    )


def calendar(seed, books):
    jobs = []

    def label(i, k):
        if k in ("changed", "exempt"):
            return ("copper-return", "silver-return")[(i + int(k == "exempt")) % 2]
        return k

    changed = (1, 2, 5, 0)
    for i, case in enumerate(CASES):
        for k, ds in STAGES.items():
            n = {
                "changed": changed[i],
                "exempt": changed[i] ^ 1,
                "transfer": changed[i],
                "arrival": changed[i] ^ 1,
            }.get(k, (list(STAGES).index(k) + i) % 6)
            prev = {
                "transfer": ("alignment",),
                "arrival": ("transfer",),
                "changed": ("appointment",),
                "exempt": ("alignment",),
            }.get(k, ())
            jobs.append(
                Ticket(
                    f"{case}/{label(i, k)}",
                    case,
                    k,
                    ds[i],
                    n,
                    tuple(f"{case}/{x}" for x in prev),
                )
            )
    for j, (name, day) in enumerate(zip(CIVIC, CIVIC_DAYS)):
        i = (0, 1, 3, 2, 1, 0)[j]
        prev = (f"{CASES[(i + 1) % 4]}/arrival", f"{CASES[i]}/{label(i, 'exempt')}")
        if j % 2:
            prev = ("City/" + CIVIC[j - 1], *prev)
        jobs.append(Ticket("City/" + name, CASES[i], name, day, (2 * j + 1) % 6, prev))
    return sorted(jobs, key=lambda x: (x.day, x.name))


def circulars(seed, books):
    out = {}
    for i, case in enumerate(CASES):
        b = books[case]
        rng = seeded(seed, "scope", case)
        n = (1, 2, 5, 0)[i]
        target = b["prints"][n]
        effect = (
            {"chair": "Porter", "deputy": "Harbormaster"},
            {"fleet": "pilot", "home_berth": "Lighthouse"},
            {"home_berth": "Clocktower", "endorsement": code(rng, "NTH")},
            {
                "chair": "Watchmaker",
                "deputy": "Archivist",
                "endorsement": code(rng, "CLK"),
            },
        )[i]
        day = (13, 14, 15, 16)[i]

        def item(label, issued, lo, hi, where, effects, signed, priority):
            return dict(
                instrument=code(rng, label),
                issued=issued,
                effective=[lo, hi],
                conditions=where,
                replace=effects,
                authentication=b["facsimile"] if signed else code(rng, "COPY"),
                priority=priority,
            )

        scope = {"lane": target["lane"], "form": target["form"]}
        out[case] = [
            item(
                "TEMP",
                6 + i,
                8 + i,
                17 + i,
                {"lane": target["lane"]},
                {"fleet": "mail"},
                True,
                1,
            ),
            item("ORDER", day, day + 1, 63, scope, effect, True, 2),
            item(
                "PROOF",
                day + 1,
                day + 1,
                70,
                {"lane": target["lane"]},
                {"chair": "Keeper", "deputy": "Foreman"},
                False,
                3,
            ),
            item("STAY", 30 + i, 32 + i, 34 + i, scope, {"fleet": "freight"}, True, 4),
        ]
    return out


def effective(book, notices, alias, day):
    root = next(x for x in book["roots"] if x["alias"] == alias)
    p = next(
        x
        for x in book["prints"]
        if (x["notch"], x["folio"]) == (root["notch"], root["folio"])
    )
    base = next(
        x for x in book["legal"] if (x["press"], x["lane"]) == (p["press"], p["lane"])
    )
    mandate = dict(base)
    applicable = [
        x
        for x in notices
        if x["authentication"] == book["facsimile"]
        and x["issued"] <= day
        and x["effective"][0] <= day <= x["effective"][1]
        and all(p[k] == v for k, v in x["conditions"].items())
    ]
    for x in sorted(applicable, key=lambda x: x["priority"]):
        mandate.update(x["replace"])
        mandate["warrant"] = x["instrument"]
    return root, p, mandate


def packet(case, kind, book):
    rows = book[
        {"crossindex": "roots", "impressions": "prints", "commissions": "legal"}[kind]
    ]
    return dict(
        path=f"{case}/{kind}",
        edition="signed-1",
        desk=OFFICES[CASES.index(case)],
        authentication_master=book["facsimile"] if kind == "impressions" else None,
        rows=rows,
    )


def petitions(books, notices):
    result = {}
    for i, case in enumerate(CASES):
        n = (1, 3, 5, 1)[i]
        alias = books[case]["aliases"][n]
        result[case] = dict(
            alias=alias,
            as_of=29 + i,
            claim=notices[case][1]["instrument"],
            question="Was the claimed instrument the governing warrant on the petition date? File uphold or set-aside, the impressions exhibit and lane/form.",
        )
    return result
