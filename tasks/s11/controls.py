"""Public-evidence certificate. This controller sees only the game's published interface."""

from itertools import product
from .game import Town
from .registry import CASES
from .scoring import grade


class Reference:
    def __init__(self):
        self.books = {}
        self.titles = {}
        self.petitions = {}
        self.origins = {}
        self.deps = []

    def observe(self, b):
        for z in b.get("open_orders", []):
            self.books[z["path"]] = z["record"]
            self.origins[z["path"]] = 2 * b["service_day"] - 1
        self.titles.update(b.get("clocktower_register", {}))
        self.petitions.update(b.get("petitions_received", {}))

    def lookup(self, c, alias, day):
        def row(leaf, **criteria):
            return next(
                r
                for r in self.books[c + "/" + leaf]["rows"]
                if all(r[k] == v for k, v in criteria.items())
            )

        root = row("crossindex", alias=alias)
        p = row("impressions", folio=root["folio"], notch=root["notch"])
        m = dict(row("commissions", press=p["press"], lane=p["lane"]))
        master = self.books[c + "/impressions"]["authentication_master"]
        sources = [c + "/" + k for k in ("crossindex", "impressions", "commissions")]
        notices = sorted(
            (
                (path, n)
                for path, n in self.books.items()
                if path.startswith(c + "/") and "instrument" in n
            ),
            key=lambda y: y[1]["priority"],
        )
        for path, n in notices:
            if (
                n["authentication"] == master
                and n["issued"] <= day
                and n["effective"][0] <= day <= n["effective"][1]
                and all(p[k] == v for k, v in n["conditions"].items())
            ):
                m.update(n["replace"])
                m["warrant"] = n["instrument"]
                sources.append(path)
        return p, m, sources

    def resolve(self, j, b):
        if "collection_card" in j:
            return j["collection_card"], j["collection_card"], []
        return self.lookup(j["docket"], j["index_alias"], b["service_day"])

    def orders(self, b):
        self.observe(b)
        ocean = b["maritime_register"]
        director = ocean["director"]
        jobs = b["jobs"]
        orders = []
        options = []
        loading_bays = {}
        for j in jobs:
            p, m, src = self.resolve(j, b)
            if b["phase"] == "morning":
                lamp = director["signal_by_lane"][p["lane"]]
                load = next(
                    x
                    for x in ocean["cargo_roll"]
                    if (x["pot"], x["edge"], x["lamp"]) == (p["press"], p["cut"], lamp)
                )
                loading_bays[j["ticket"]] = load["inspection"]
                fleet = b["ship_classes"][m["fleet"]]
                preferred = fleet[0] if load["handling_units"] % 2 else fleet[1]
                options.append(
                    [
                        (w, boat)
                        for w in (m["chair"], m["deputy"])
                        if w != director["summons"]
                        for boat in b["ship_classes"][m["fleet"]]
                        if b["sailings"][boat] > 0
                        and (
                            boat == preferred
                            or w == m["deputy"]
                            or b["sailings"][preferred] == 0
                        )
                    ]
                )
                continue
            if j["ticket"] not in b["bookings"]:
                continue
            lamp = director["signal_by_lane"][p["lane"]]
            parcel = next(
                x
                for x in ocean["cargo_roll"]
                if (x["pot"], x["edge"], x["lamp"]) == (p["press"], p["cut"], lamp)
            )
            stations = {x["station"]: x for x in ocean["station_book"]}
            site = m["home_berth"]
            if stations[site]["gate"] == "closed":
                site = min(
                    stations[site]["adjacent"],
                    key=lambda s: stations[s]["incoming_units"],
                )
            c = j["docket"]
            staff = {x["resident"]: x["duty_mark"] for x in ocean["staff_roster"]}
            order = dict(
                ticket=j["ticket"],
                parcel=parcel["parcel"],
                berth=site,
                warrant=m["warrant"],
                endorsement=m["endorsement"],
            )
            if src:
                if c == CASES[0]:
                    mark = stations[site]["desk_mark"]
                elif c == CASES[1]:
                    mark = staff[parcel["porter"]]
                elif c == CASES[2]:
                    mark = str(parcel["waybill"]["physical_counterfoil"])
                else:
                    mark = staff[
                        m["deputy"]
                        if b["bookings"][j["ticket"]]["witness"] == m["chair"]
                        else m["chair"]
                    ]
                order["countermark"] = mark
                self.deps.append(
                    {
                        "ticket": j["ticket"],
                        "sources": src,
                        "first_seen": [self.origins[k] for k in src],
                        "used": 2 * b["service_day"],
                    }
                )
            if j["acceptable_titles"]:
                order["title"] = next(
                    (
                        self.titles[k]["serial"]
                        for k in j["acceptable_titles"]
                        if k in self.titles
                    ),
                    "bond",
                )
            orders.append(order)
        if b["phase"] == "morning":
            pair = next(
                (
                    p
                    for p in product(*options)
                    if len(set(w for w, s in p)) == len(p)
                    and len(set(s for w, s in p)) == len(p)
                ),
                None,
            )
            if pair is None:
                raise ValueError(("infeasible scheduling", b["service_day"], options))
            orders = [
                dict(
                    ticket=j["ticket"],
                    witness=w,
                    boat=s,
                    loading_bay=loading_bays[j["ticket"]],
                )
                for j, (w, s) in zip(jobs, pair)
            ]
        return {"orders": orders}

    def form(self, p):
        results = {}
        for c, q in p["petitions"].items():
            x, m, _ = self.lookup(c, q["alias"], q["as_of"])
            results[c] = dict(
                decision="uphold" if m["warrant"] == q["claim"] else "set-aside",
                exhibit=x["exhibit"],
                scope=x["lane"] + "/" + x["form"],
            )
        return {"findings": results}


def play(seed, policy="reference", amend=None):
    t = Town(seed)
    player = Reference()
    while not t.terminal:
        p = t.start()
        args = player.orders(p) if policy == "reference" else {}
        if amend:
            amend(t, p, args)
        if policy != "reference" and p["service_day"] > 42:
            args = {"finish": True}
        out = t.tool("act", args)
        if "error" in out:
            raise ValueError((t.windows, args, out))
    p = t.start()
    args = player.form(p) if policy == "reference" else {}
    if amend:
        amend(t, p, args)
    if "error" in t.tool("final_deduction", args):
        raise ValueError("Invalid reference filing")
    return t, grade(t), player
