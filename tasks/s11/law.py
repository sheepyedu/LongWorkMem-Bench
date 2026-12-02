"""Resolve printed instruments as of their legal dates. All sources are seat-visible when issued."""

from collections import defaultdict
from copy import deepcopy
from .registry import CASES


def ordinal(row):
    return int(row["id"].rsplit("-", 1)[1])


class Law:
    def __init__(self, docs):
        self.base = docs["charter/foundations"]
        self.by_kind = defaultdict(list)
        self.root = {}
        self.deeds = defaultdict(list)
        self.source = {}
        self.trusts = {}
        self.riders = defaultdict(list)
        for path, doc in docs.items():
            if "entries" not in doc:
                continue
            section = path.split("/")[1]
            for r in doc["entries"]:
                pair = (doc["issued"], r)
                if section == "patents":
                    self.root[r["ticket"]] = pair
                elif section == "undertakings":
                    self.trusts[r["ticket"]] = pair
                elif section == "beneficiary-riders":
                    self.riders[r["ticket"]].append(pair)
                elif section == "deeds":
                    self.deeds[r["ticket"]].append(pair)
                else:
                    self.by_kind[section].append(pair)
                if "id" in r:
                    self.source[r["id"]] = path
        for v in self.deeds.values():
            v.sort(key=lambda a: (a[0], ordinal(a[1])))
        self.seals = {0: self.base["seals"]}
        for d in sorted({a for a, _ in self.by_kind["accessions"]}):
            old = self.keys(d - 1)
            new = dict(old)
            for at, r in self.by_kind["accessions"]:
                if (
                    at == d
                    and r["old_seal"] == old[r["desk"]]
                    and r["co_seal"] == old[r["co_desk"]]
                ):
                    new[r["desk"]] = r["new_seal"]
            self.seals[d] = new
        self.boards = {}
        self.remedies = {}
        self.titles = {}
        self.reserve_entries = {}

    def keys(self, d):
        return self.seals[max(i for i in self.seals if i <= d)]

    def signed(self, at, r):
        return self.keys(at)[r["desk"]] == r["seal"]

    def active(self, kind, d):
        return sorted(
            (
                (at, r)
                for at, r in self.by_kind[kind]
                if at <= d and r["term"][0] <= d <= r["term"][1] and self.signed(at, r)
            ),
            key=lambda a: (a[0], ordinal(a[1])),
        )

    def board(self, circuit, d):
        key = (circuit, d)
        if key not in self.boards:
            v = deepcopy(self.base["directories"][circuit])
            stayed = {r["suspend"] for _, r in self.active("stays", d)}
            for _, r in self.active("exchanges", d):
                if r["circuit"] == circuit and r["id"] not in stayed:
                    a, b = r["exchange"]
                    m = v[r["register"]]
                    m[a], m[b] = m[b], m[a]
            for _, r in self.active("liens", d):
                if r["circuit"] == circuit:
                    receipt = self.titles.get(r["predecessor"])
                    status = (
                        receipt["custody"] if receipt and receipt["day"] < d else "open"
                    )
                    a, b = r["assignments"][status]
                    m = v[r["register"]]
                    m[a], m[b] = m[b], m[a]
            self.boards[key] = v
        return self.boards[key]

    def triggered(self, order, day):
        rec = self.titles.get(order["predecessor"])
        return bool(
            rec
            and rec["day"] < day
            and rec["custody"] == order["on_custody"]
            and (
                not order.get("require_reserve")
                or order["predecessor"] in self.reserve_entries
            )
        )

    def grant(self, j, d):
        g = self.local_grant(j, d)
        donor = j["ticket"]
        for _, r in reversed(self.active("novations", d)):
            if donor in r["between"] and self.triggered(r, d):
                a, b = r["between"]
                donor = b if donor == a else a
        if donor != j["ticket"]:
            source = self.local_grant(
                {
                    "ticket": donor,
                    **{k: self.root[donor][1][k] for k in ("form", "ward", "circuit")},
                },
                d,
            )
            g["licences"] = source["licences"]
            g["interval"] = source["interval"]
        return g

    def local_grant(self, j, d):
        at, r = self.root[j["ticket"]]
        g = deepcopy(r)
        g["chain"] = [r["id"]]
        for issued, n in self.deeds[j["ticket"]]:
            if (
                issued > d
                or n["parent"] != g["id"]
                or not n["term"][0] <= d <= n["term"][1]
                or n["desk"] != r["issuer"]
                or n["co_desk"] != r["co_desk"]
                or not self.signed(issued, n)
                or n["co_seal"] != self.keys(issued)[r["co_desk"]]
                or any(j[k] != v for k, v in n["scope"].items())
            ):
                continue
            for k, v in n["patch"].items():
                if k == "principal":
                    g["licences"][0] = v
                elif k == "relief":
                    g["licences"] = [g["licences"][0], *v]
                elif k == "last":
                    g["interval"][1] = v
                else:
                    g[k] = deepcopy(v)
            g["id"] = n["id"]
            g["chain"].append(n["id"])
        return g

    def options(self, j, d):
        g = self.grant(j, d)
        b = self.board(j["circuit"], d)
        choices = []
        if not g["interval"][0] <= d - j["start"] <= g["interval"][1]:
            return choices
        for lic in g["licences"]:
            c = self.base["compacts"][lic]
            choices.append((b["benches"][c["bench"]], b["moorings"][c["mooring"]], lic))
        return choices

    def ruling(self, table, cell, d):
        key = table, cell, d
        if key not in self.remedies:
            answer = self.base["remedies"][table][cell]
            for _, r in self.active("remedy-riders", d):
                if (r["table"], r["cell"]) == (table, cell):
                    answer = r["ruling"]
            self.remedies[key] = answer
        return self.remedies[key]

    def protection(self, j, day, state, finding, title_day):
        _, settlement = self.trusts[j["ticket"]]
        term = dict(settlement["terms"][state])
        for at, r in sorted(
            self.riders[j["ticket"]], key=lambda z: (z[0], ordinal(z[1]))
        ):
            cut = title_day if r["clock"] == "title date" else day
            if (
                r["statute"] == settlement["id"]
                and state in r["states"]
                and r["desk"] == settlement["trustee"]
                and self.signed(at, r)
                and at <= cut
                and r["term"][0] <= cut <= r["term"][1]
            ):
                term.update(r["patch"])
        vest = title_day if term["vesting"] == "title date" else day
        sworn = (
            finding
            if term["test"] == "as sworn"
            else ("clear" if finding == "adverse" else "adverse")
        )
        person = self.board(term["circuit"], vest)["benches"][term["bench"]]
        return person, self.ruling(term["remedy"], state + "/" + sworn, vest)[1]
