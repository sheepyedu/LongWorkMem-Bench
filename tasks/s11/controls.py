"""Public-source reader and an exhaustive small scheduling solver. No access to Town internals."""

from itertools import combinations, product
from functools import lru_cache
from copy import deepcopy
from .registry import CASES
from .game import Town
from .scoring import grade
from .world import SEED


def num(r):
    return int(r["id"].split("-")[-1])


class Reader:
    def __init__(self):
        self.base = {}
        self.entries = []
        self.jobs = {}
        self.titles = {}
        self.reserved = set()
        self.cache = {}

    def observe(self, b):
        if b.get("issue_bag"):
            self.cache.clear()
        for f in b.get("issue_bag", []):
            if f["path"] == "charter/foundations":
                self.base = f
            else:
                self.entries.extend(
                    (f["issued"], f["path"].split("/")[1], r) for r in f["entries"]
                )
        for j in b.get("docket", []):
            self.jobs[j["ticket"]] = j
        fresh = b.get("recent_titles", {})
        if any(k not in self.titles for k in fresh):
            self.cache.clear()
        self.titles.update(fresh)
        self.reserved.update(b.get("recent_protections", {}))

    def keys(self, d):
        if ("keys", d) not in self.cache:
            keys = dict(self.base["seals"])
            for at in sorted(
                {n for n, k, _ in self.entries if k == "accessions" and n <= d}
            ):
                new = {
                    r["desk"]: r["new_seal"]
                    for n, k, r in self.entries
                    if n == at
                    and k == "accessions"
                    and keys[r["desk"]] == r["old_seal"]
                    and keys[r["co_desk"]] == r["co_seal"]
                }
                keys.update(new)
            self.cache["keys", d] = keys
        return self.cache["keys", d]

    def live(self, d, kind):
        key = ("live", d, kind)
        if key not in self.cache:
            self.cache[key] = [
                r
                for at, k, r in sorted(
                    (x for x in self.entries if x[1] == kind),
                    key=lambda e: (e[0], num(e[2])),
                )
                if at <= d
                and r["term"][0] <= d <= r["term"][1]
                and r["seal"] == self.keys(at)[r["desk"]]
            ]
        return self.cache[key]

    def directory(self, c, d):
        if (c, d) not in self.cache:
            dirs = deepcopy(self.base["directories"][c])
            blocked = {x["suspend"] for x in self.live(d, "stays")}
            for x in self.live(d, "exchanges"):
                if x["id"] in blocked or x["circuit"] != c:
                    continue
                a, b = x["exchange"]
                m = dirs[x["register"]]
                m[a], m[b] = m[b], m[a]
            for x in self.live(d, "liens"):
                prior = self.titles.get(x["predecessor"], {})
                if (
                    x["circuit"] == c
                    and prior.get("day", d) < d
                    and prior.get("custody") == x["on_custody"]
                ):
                    a, b = x["exchange"]
                    m = dirs[x["register"]]
                    m[a], m[b] = m[b], m[a]
            self.cache[c, d] = dirs
        return self.cache[c, d]

    def ruling(self, t, c, d):
        v = self.base["remedies"][t][c]
        for x in self.live(d, "remedy-riders"):
            if x["table"] == t and x["cell"] == c:
                v = x["ruling"]
        return v

    def grant(self, j, d):
        # Compose the forward permutation; the host independently traces its inverse.
        donor = {}
        for x in self.live(d, "novations"):
            prev = self.titles.get(x["predecessor"], {})
            if (
                prev.get("custody") == x["on_custody"]
                and prev.get("day", d) < d
                and (not x.get("require_reserve") or x["predecessor"] in self.reserved)
            ):
                a, b = x["between"]
                donor[a], donor[b] = donor.get(b, b), donor.get(a, a)
        value = dict(self.local(j, d))
        k = donor.get(j["ticket"], j["ticket"])
        if k != j["ticket"]:
            other = self.local(self.jobs[k], d)
            value.update(licences=other["licences"], interval=other["interval"])
        return value

    def local(self, j, d):
        key = ("grant", j["ticket"], d)
        if key not in self.cache:
            tagged = [
                (at, k, r)
                for at, k, r in self.entries
                if r.get("ticket") == j["ticket"] and at <= d
            ]
            g = deepcopy(next(r for at, k, r in tagged if k == "patents"))
            for at, k, x in sorted(tagged, key=lambda e: (e[0], num(e[2]))):
                if (
                    k != "deeds"
                    or not x["term"][0] <= d <= x["term"][1]
                    or x["parent"] != g["id"]
                ):
                    continue
                if x["desk"] != g["issuer"] or x["co_desk"] != g["co_desk"]:
                    continue
                if (
                    self.keys(at)[x["desk"]] != x["seal"]
                    or self.keys(at)[x["co_desk"]] != x["co_seal"]
                ):
                    continue
                if any(j[k] != v for k, v in x["scope"].items()):
                    continue
                for field, value in x["patch"].items():
                    if field == "principal":
                        g["licences"][:1] = [value]
                    elif field == "relief":
                        g["licences"][1:] = value
                    elif field == "last":
                        g["interval"][1] = value
                    else:
                        g[field] = deepcopy(value)
                g["id"] = x["id"]
            self.cache[key] = g
        return self.cache[key]

    def options(self, j, d):
        g = self.grant(j, d)
        options = []
        if g["interval"][0] <= d - j["start"] <= g["interval"][1]:
            dirs = self.directory(j["circuit"], d)
            for lic in g["licences"]:
                x = self.base["compacts"][lic]
                options.append(
                    (dirs["benches"][x["bench"]], dirs["moorings"][x["mooring"]])
                )
        return options

    def choices(self, jobs, d, limit=2):
        for size in range(min(limit, len(jobs)), -1, -1):
            for js in combinations(jobs, size):
                for pairs in product(*(self.options(j, d) for j in js)):
                    if len({x[0] for x in pairs}) == len({x[1] for x in pairs}) == size:
                        yield list(zip((j["ticket"] for j in js), pairs))

    def plan(self, jobs, d):
        if not jobs:
            return []
        end = jobs[0]["end"]
        by = {j["ticket"]: j for j in jobs}

        @lru_cache(None)
        def search(day, names):
            if not names or day > end:
                return 0, []
            best = (-1, [])
            for choice in self.choices([by[k] for k in names], day):
                used = {k for k, _ in choice}
                after = tuple(k for k in names if k not in used)
                score, _ = search(day + 1, after)
                count = score + len(choice)
                if count > best[0]:
                    best = count, choice
                if count == len(names):
                    break
            return best

        return search(d, tuple(by))[1]

    def morning(self, b, greedy=False):
        jobs = b["docket"]
        d = b["service_day"]
        if greedy:
            jobs = sorted(
                jobs, key=lambda j: (self.grant(j, d)["interval"][1], j["ticket"])
            )
            # First-fit by deadline commits resources as each application is considered.
            pick = []
            for j in jobs:
                for w, h in self.options(j, d):
                    if all(w != p[0] and h != p[1] for k, p in pick):
                        pick.append((j["ticket"], (w, h)))
                        break
                if len(pick) == 2:
                    break
        else:
            pick = self.plan(jobs, d)
        return {
            "orders": [{"ticket": k, "witness": p[0], "boat": p[1]} for k, p in pick]
        }

    def reserve(self, j, day, state, finding, title_date):
        entries = [
            (at, kind, r)
            for at, kind, r in self.entries
            if r.get("ticket") == j["ticket"]
        ]
        deed = next(r for at, kind, r in entries if kind == "undertakings")
        terms = dict(deed["terms"][state])
        for at, kind, r in sorted(entries, key=lambda z: (z[0], num(z[2]))):
            if kind != "beneficiary-riders":
                continue
            date = {"hearing": day, "title date": title_date}[r["clock"]]
            if (
                r["desk"] == deed["trustee"]
                and r["statute"] == deed["id"]
                and state in r["states"]
                and self.keys(at)[r["desk"]] == r["seal"]
                and at <= date
                and r["term"][0] <= date <= r["term"][1]
            ):
                terms.update(r["patch"])
        d = {"title date": title_date, "hearing": day}[terms["vesting"]]
        f = (
            finding
            if terms["test"] == "as sworn"
            else {"adverse": "clear", "clear": "adverse"}[finding]
        )
        return dict(
            guarantor=self.directory(terms["circuit"], d)["benches"][terms["bench"]],
            reserve_station=self.ruling(terms["remedy"], state + "/" + f, d)[1],
        )

    def evening(self, b):
        result = []
        d = b["service_day"]
        for k, rows in b["depositions"].items():
            j = self.jobs[k]
            g = self.grant(j, d)
            admissible = [
                x
                for x in rows
                if x["form"] == j["form"]
                and self.directory(j["circuit"], x["sworn_day"])["benches"][
                    g["review_seat"]
                ]
                == x["witness"]
                and self.keys(x["sworn_day"])[g["co_desk"]] == x["desk_seal"]
            ]
            proof = sorted(admissible, key=lambda x: x["sequence"])[
                0 if g["sampling"] == "first sworn" else -1
            ]
            old = self.titles.get(g["predecessor"])
            title = (
                old["serial"]
                if old
                else g["surety"]
                if g["predecessor"]
                else g["standing"]
            )
            state = old["custody"] if old else "open"
            a, s = self.ruling(g["remedy"], state + "/" + proof["finding"], d)
            td = (
                old["day"]
                if old
                else next(
                    at
                    for at, kind, r in self.entries
                    if kind == "patents" and r["ticket"] == k
                )
            )
            result.append(
                dict(
                    **self.reserve(j, d, state, proof["finding"], td),
                    ticket=k,
                    instrument=g["id"],
                    exhibit=proof["exhibit"],
                    title=title,
                    action=a,
                    station=s,
                )
            )
        return {"orders": result}

    def form(self, b):
        f = {}
        for c, q in b["petitions"].items():
            j = self.jobs[q["ticket"]]
            d = q["as_of"]
            g = self.grant(j, d)
            row = self.base["compacts"][g["licences"][0]]
            dirs = self.directory(j["circuit"], d)
            f[c] = dict(
                **self.reserve(j, d, q["prior"], q["finding"], q["title_date"]),
                witness=dirs["benches"][row["bench"]],
                boat=dirs["moorings"][row["mooring"]],
                instrument=g["id"],
                action=self.ruling(g["remedy"], q["prior"] + "/" + q["finding"], d)[0],
            )
        return {"findings": f}


def play(seed=SEED, policy="exact", hook=None):
    town = Town(seed)
    reader = Reader()
    while town.submission is None:
        panel = town.start()
        reader.observe(panel)
        if town.terminal:
            tool = "final_deduction"
            args = reader.form(panel) if policy != "idle" else {}
        else:
            tool = "act"
            if policy == "idle":
                args = {}
            elif town.phase == "morning":
                args = reader.morning(panel, policy == "greedy")
            else:
                args = reader.evening(panel)
        if hook:
            hook(panel, args, town, reader)
        result = town.tool(tool, args)
        if "error" in result:
            raise ValueError((town.windows, args, result))
    return town, grade(town), reader
