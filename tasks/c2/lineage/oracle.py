"""Host-side independent evaluator — enumerate writes and explicitly remove dominated writers."""

from datetime import date, datetime, time, timezone, timedelta
from zoneinfo import ZoneInfo
from . import scenario as data

FIELDS = ("channel", "clock", "shift", "status")


class World:
    def __init__(self, full=True):
        self.docs = {}
        self.decisions = {}
        self.add(data.catalog() + data.grants() + data.branches())
        if full:
            self.decide(data.request(1))
            self.decide(data.request(2))
            self.add(data.correction())
            self.decide(data.request(3))

    def add(self, docs):
        for x in docs:
            self.docs[x["kind"], x["doc"]["id"]] = x["doc"]

    def reachable(self, id):
        found = set()
        todo = [id]
        while todo:
            c = todo.pop()
            if c not in found:
                found.add(c)
                todo.extend(self.docs["node", c]["parents"])
        return found

    def frontier(self, id, s, d, f):
        nodes = self.reachable(id)
        skips = {
            v["source"]
            for k in nodes
            for v in self.docs["node", k].get("void", [])
            if (v["series"], v["rid"], v["field"]) == (s, d, f)
        }
        writes = {}
        for k in nodes - skips:
            for e in self.docs["node", k]["edits"]:
                if (
                    e["series"] == s
                    and e["lo"] <= d <= e["hi"]
                    and d not in e.get("except", [])
                    and f in e["set"]
                ):
                    writes[k] = e["set"][f]
        return {
            k: v
            for k, v in writes.items()
            if not any(k != j and k in self.reachable(j) for j in writes)
        } or {"@" + s: self.docs["series", s]["base"][f]}

    def row(self, h, s, d):
        series = self.docs["series", s]
        fs = {k: self.frontier(h, s, d, k) for k in FIELDS}
        vals = {
            k: next(iter(v.values())) if len(set(v.values())) == 1 else None
            for k, v in fs.items()
        }
        due = None
        if vals["clock"] is not None and vals["shift"] is not None:
            day = date.fromisoformat(d) + timedelta(days=vals["shift"])
            due = (
                datetime.combine(
                    day, time.fromisoformat(vals["clock"]), ZoneInfo(series["zone"])
                )
                .astimezone(timezone.utc)
                .strftime("%Y-%m-%dT%H:%M:%SZ")
            )
        return dict(
            series=s,
            rid=d,
            uid=series["prefix"] + "-" + d.replace("-", ""),
            values=vals,
            writers={k: sorted(v) for k, v in fs.items()},
            due=due,
        )

    def rows(self, h, qs):
        return [self.row(h, x["series"], x["rid"]) for x in qs]

    def chain(self, name):
        grants = []
        seen = set()
        while name:
            g = self.docs.get(("grant", name))
            if not g or name in seen:
                return []
            grants.append(g)
            seen.add(name)
            name = g.get("parent")
        return grants

    def decide(self, r):
        key = (r["ticket"], r["rev"])
        if key in self.decisions:
            return self.decisions[key][1]
        chain = self.chain(r["grant"])
        bad = []
        edits = []
        touched = [(x["series"], x["rid"], x["field"]) for x in r["lines"]]
        for i, x in enumerate(r["lines"]):
            fr = self.frontier(r["parent"], *touched[i])
            valid = (
                chain
                and r["delegate"] == chain[0]["delegate"]
                and all(
                    x["series"] == g["series"]
                    and g["lo"] <= x["rid"] <= g["hi"]
                    and x["field"] in g["fields"]
                    for g in chain
                )
            )
            if (
                not valid
                or len(set(fr.values())) < 2
                or set(fr) != set(x["witness"])
                or x["take"] not in fr
                or touched.count(touched[i]) != 1
            ):
                bad.append(i)
            else:
                edits.append(
                    data.edit(
                        x["series"], x["rid"], x["rid"], {x["field"]: fr[x["take"]]}
                    )
                )
        for g in chain:
            used = sum(
                len(prev["lines"])
                for prev, v in self.decisions.values()
                if v["decision"] == "accepted"
                and g["id"] in {z["id"] for z in self.chain(prev["grant"])}
            )
            if not bad and used + len(r["lines"]) > g["quota"]:
                bad = list(range(len(r["lines"])))
        ok = not bad
        if ok:
            self.add([data.node(r["head"], [r["parent"]], edits)])
        receipt = dict(
            ticket=key[0],
            rev=key[1],
            decision="accepted" if ok else "rejected",
            invalid=bad,
            head=r["head"] if ok else None,
        )
        self.decisions[key] = (r, receipt)
        return receipt


def expected_batches(head, rows, ledger):
    needed = []
    for r in rows:
        if None in r["values"].values():
            continue
        for a in data.CHANNELS:
            held = {}
            for b in sorted(ledger[a], key=lambda x: (x["turn"], x["receipt"])):
                held.update(b["rows"])
            old = held.get(r["uid"])
            if a == r["values"]["channel"] and r["values"]["status"] == "CONFIRMED":
                if (
                    old
                    and old["status"] == "CONFIRMED"
                    and datetime.fromisoformat(old["utc"])
                    == datetime.fromisoformat(r["due"])
                ):
                    continue
                status = "CONFIRMED"
                utc = r["due"]
            elif old and old["status"] == "CONFIRMED":
                status = "CANCELLED"
                utc = old["utc"]
            else:
                continue
            key = ".".join([head, a, r["uid"], status])
            needed.append((a, key, dict(uid=r["uid"], utc=utc, status=status)))
    return needed
