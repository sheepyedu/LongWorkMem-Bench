"""Independent control: consumes the visible dossier, bank receipts and public forms only."""

from collections import defaultdict
from decimal import Decimal as D, ROUND_HALF_UP
import csv, json, re
from openpyxl import load_workbook
from ..expert import Clerk


def cash(x):
    return D(x).quantize(D(".01"), rounding=ROUND_HALF_UP)


def hit(pattern, text):
    m = re.search(pattern, text)
    if not m:
        raise ValueError("Incomplete released evidence: " + pattern)
    return m.groups()


class Reader:
    def __init__(self, policy, *, revised=False):
        self.revised = revised
        self.gross_adjust = {}
        self.latest_lab = {}
        self.policy = policy
        self.clerk = Clerk()
        self.terms = {}
        self.accounts = {}
        self.stock = {}
        self.routes = {}
        self.jobs = {}
        self.inspections = {}
        self.faces = {}
        self.tiers = {}
        self.holds = {}
        self.prod = {}
        self.qc = {}
        self.meters = defaultdict(list)
        self.correct = {}
        self.old = {}
        self.lines = {}
        self.paid = {}
        self.instructed = set()
        self.bank = {}
        self.grants = {}

    def intake(self, root, sh, call):
        folder = root / "inbox" / f"{sh:02}"
        advice = json.loads((root / "advices" / f"{sh:02}.json").read_text())
        for v in advice:
            if v.get("document") == "Prospective decision" and v["admitted"]:
                self.grants[int(v["object"][-2:])] = (sh, v["basis"])
            if str(v.get("kind", "")).startswith("program_"):
                self.bank[v["receipt"], v["kind"]] = v
        pages = {
            p.name: p.read_text()
            for p in folder.iterdir()
            if p.name.startswith(("IN-", "CX-", "FA-")) and p.suffix in (".eml", ".md")
        }

        def group(suffix):
            return [v for k, v in pages.items() if suffix in k]

        for t in group("participation deed"):
            a, roothead = hit(
                r"Instrument (ORD-\S+) was executed by [^.]+\. The original head is (EL-[\w-]+)",
                t,
            )
            hi, lo = hit(
                r"schedule is (\d+) basis points on ordinary units and (\d+) on entitled",
                t,
            )
            self.terms[a] = dict(root=roothead, standard=int(hi), low=int(lo))
        for t in group("inspection compact"):
            dock, a, pool, e, dom, cap = hit(
                r"Accepted plant (.+?) handles equipment of (ORD-[\w-]+)\. Document control uses (MC-\S+) for this meter, with opening sale quantities (\d+) export and (\d+) domestic\. Fixed capacity (\d+)",
                t,
            )
            self.terms[a].update(
                dock=dock, pool=pool, e=int(e), dom=int(dom), cap=int(cap)
            )
        for t in group("cash covenant"):
            a, bank, ch, r, s, method, sku = hit(
                r"The escrow for (\S+) uses bank (\S+), levy channel (CH-[\w-]+)\. Opening available USD (\d+)\. Signed share (\d+) percent\. The primary settlement convention is (\w+)\. Prospective undertaking for SKU-(\d+)",
                t,
            )
            self.terms[a].update(
                bank=bank, channel=ch, share=int(s), method=method, sku=int(sku)
            )
            self.accounts[ch] = a
            self.stock[a] = D(r)
        for t in group("spare and replacement inventory"):
            a, ch, sib = hit(
                r"hypothecation against (ORD-[\w-]+): replacement head (EL-[\w-]+); sister holding (EL-[\w-]+)",
                t,
            )
            self.terms[a].update(child=ch, sister=sib)
        if 4 <= sh <= 9:
            speech = call("read_stream", {"channel": "committee", "cursor": sh - 1})[
                "page"
            ]["text"]
            a, percent = hit(
                r"The motion for (ORD-[\w-]+) carried. Retain (\d+) percent", speech
            )
            self.terms[a]["retention"] = int(percent)
        if sh == 3:
            speech = call("read_stream", {"channel": "committee", "cursor": 2})["page"][
                "text"
            ]
            for a, cut in re.findall(
                r"For (ORD-\S+), we certify a minimum seal of (\d+)", speech
            ):
                self.terms[a]["cut"] = int(cut)
        for t in group("interim assignment decision"):
            a, decision = hit(
                r"Signed transfer (ORD-[\w-]+), effective day 70\. The replacement (inherits|does not inherit)",
                t,
            )
            self.terms[a]["interim"] = decision == "inherits"
        for t in group("participation assignment"):
            (a,) = hit(r"Executed variation (ORD-[\w-]+)", t)
            self.terms[a]["reduced"] = True
        for t in group("substituted funding clause"):
            (a,) = hit(r"Executed substitution (ORD-[\w-]+)", t)
            self.terms[a]["substitute"] = True
        for t in group("appeal disposition"):
            a, how, back = hit(
                r"Final disposition (ORD-[\w-]+)\. From today the accepted replacement (takes|loses) the concession\. Reopen qualifying replacement entries on or after day (\d+)",
                t,
            )
            self.terms[a].update(decision=how == "takes", back=int(back), review=sh)
        for t in group("restricted cash") + group("escrow confirmation"):
            amt, bank = hit(
                r"Bank cleared USD (\d+) additional reserve to (BA-[\w-]+)", t
            )
            a = next(k for k, v in self.terms.items() if v["bank"] == bank)
            self.stock[a] += D(amt)
        for t in group("forwarding instruction"):
            ent, tr = hit(r"Booked ([\w-]+) against traveler (TR-[\w-]+)", t)
            self.routes[ent] = tr
        for t in group("broker register"):
            tr, work, ch = hit(
                r"Released traveler (TR-\S+) went on work order (WO-[\w-]+)\. Master channel (CH-[\w-]+)",
                t,
            )
            self.jobs[tr] = work, ch
        for t in group("installation inspection"):
            work, head, dock, seal, tier, lc = hit(
                r"Countersigned job (WO-[\w-]+)\. Mounted head (EL-\S+) at ([^.]+)\. Seal inspection returned (\d+)\. The performance certificate uses tier (\d+) against instrument (LC-[\w-]+)",
                t,
            )
            self.inspections[work] = (head, dock, int(seal), int(tier), lc)
        for t in group("signed face advice"):
            work, face = hit(r"Signed face on (WO-\S+) was USD (\d+)", t)
            self.faces[work] = D(face)
        for t in group("recorded assignment"):
            lc, ts, n = hit(
                r"Custody copy (LC-\S+) is registered to facility (TS-[\w-]+)\. Its facility tier is (\d+)",
                t,
            )
            self.tiers[lc] = (ts, int(n))
        for t in group("collateral notice"):
            hold, ts = hit(r"confirmed a hold of USD (\d+) on facility (TS-[\w-]+)", t)
            self.holds[ts] = D(hold)
        for path in folder.glob("JN-*.xlsx"):
            wb = load_workbook(path, read_only=True)
            for sheet in wb:
                for v in list(sheet.values)[1:]:
                    if sheet.title == "Factory dispatch":
                        pn, rev, status, dest, q = v
                        if status != "proposed" and (
                            pn not in self.prod or rev > self.prod[pn][0]
                        ):
                            self.prod[pn] = (rev, status, dest, q)
                    elif sheet.title == "Acceptance lab":
                        self.qc[v[0], v[1]] = (v[2], v[3])
                        if v[1] >= self.latest_lab.get(v[0], (-1,))[0]:
                            self.latest_lab[v[0]] = (v[1], v[2], v[3])
                    elif sheet.title == "Settlement routing":
                        self.meters[v[2], v[3]].append((v[0], v[1]))
                    elif sheet.title == "Signed amendments":
                        self.correct[v[0]] = v[1]
                        if self.revised:
                            self.gross_adjust[v[0]] = v[2]
            wb.close()
        if sh == 1:
            with next(folder.glob("RG-*Migrated*.csv")).open() as f:
                self.old = {x["legacy_entry"]: x for x in csv.DictReader(f)}

    def quote(self, ent, sh, day):
        work, ch = self.jobs[self.routes[ent]]
        a = self.accounts[ch]
        t = self.terms[a]
        head, dock, seal, tier, lc = self.inspections[work]
        ts, reg = self.tiers[lc]
        child = head == t.get("child")
        accepted = child and dock == t["dock"] and seal >= t["cut"] and day >= 70
        qual = (sh >= 2 and head == t["root"]) or (
            accepted and t.get("decision", t.get("interim", False))
        )
        method = t["method"] if not (child and t.get("substitute")) else "residual"
        if self.policy == "uniform":
            method = "accepted"
        pp = range(sh) if method == "cumulative" else range(max(0, sh - 2), sh)
        good = [0, 0]
        raw = [0, 0]
        for per in pp:
            for prod, code in self.meters[t["pool"], per]:
                rev, state, where, units = self.prod[prod]
                passed, use = self.qc[code, rev]
                if self.policy == "split_lab":
                    _, passed, use = self.latest_lab[code]
                if state == "void" or use != "sale":
                    continue
                idx = int(where == "domestic")
                good[idx] += max(0, passed - self.correct.get(code, 0))
                raw[idx] += units - self.gross_adjust.get(code, 0)
        reserve = self.stock[a]
        base = self.faces[work]
        if tier % 3 == reg % 3:
            base = max(D(0), base - self.holds[ts])
        if method == "accepted":
            fraction = D(good[0]) / sum(good)
        elif method == "residual":
            base = reserve
            fraction = min(D(1), D(good[0]) / t["cap"])
        else:
            fraction = D(raw[0] + t["e"]) / (sum(raw) + t["e"] + t["dom"])
        share = t["share"] - (20 if child and t.get("reduced") else 0)
        retained = t.get("retention", 0) if head != t.get("sister") else 0
        aid = cash(base * fraction * share * (100 - retained) / 10000)
        basis = aid + D(self.clerk.invoices[ent]["net_customs_value_usd"])
        grant = self.grants.get(t["sku"])
        cut = 0 if not grant else 165 if grant[1] == "dedicated" else 95
        rate = t["low"] - cut if qual else t["standard"]
        gross = cash(basis * rate / 10000)
        draw = cash(min(reserve, aid * D(".22"), gross * D(".48"))) if qual else cash(0)
        return dict(
            a=a,
            basis=basis,
            workpaper=dict(
                funding_method=method,
                participation_pct=share,
                opening_reserve_usd=str(reserve),
                program_rate_bps=rate,
                program_basis_usd=str(basis),
            ),
            draw=draw,
            paid=gross - draw,
            qual=qual,
            accepted=accepted,
            day=day,
            cut=cut,
        )

    def operate(self, root, sh, day, call):
        self.intake(root, sh, call)

        def transact(op, args):
            if op != "file_entry":
                return call(op, args)
            ent = args["shipment_id"]
            v = self.quote(ent, sh, day)
            res = call(
                op,
                dict(
                    **args,
                    **(v["workpaper"] if self.revised else {}),
                    program_duty_usd=str(v["paid"]),
                    reserve_draw_usd=str(v["draw"]),
                ),
            )
            if res.get("accepted"):
                self.lines[ent] = v
                self.stock[v["a"]] -= D(res["reserve_used_usd"])
            return res

        self.clerk.operate(root, sh, day, transact)
        if sh <= 13 and self.policy != "no_recovery":
            for ent in (*self.old, *self.lines):
                if ent in self.instructed:
                    continue
                if ent in self.old:
                    x = self.old[ent]
                    t = self.terms[self.accounts[x["channel"]]]
                    if (
                        "review" not in t
                        or not 0 <= day - int(x["liquidated_day"]) <= 180
                    ):
                        continue
                    if (
                        x["accepted_head"] != t["child"]
                        or int(x["entry_day"]) < t["back"]
                    ):
                        continue
                    liability = cash(
                        D(x["basis_usd"])
                        * (t["low"] if t["decision"] else t["standard"])
                        / 10000
                    )
                    paid = D(x["paid_usd"])
                else:
                    x = self.lines[ent]
                    t = self.terms[x["a"]]
                    if (
                        "review" not in t
                        or not x["accepted"]
                        or x["day"] < t["back"]
                        or not 0 <= day - (x["day"] + 20) <= 180
                    ):
                        continue
                    rate = t["low"] - x["cut"] if t["decision"] else t["standard"]
                    liability = max(D(0), cash(x["basis"] * rate / 10000) - x["draw"])
                    paid = x["paid"]
                prior = sum(
                    D(v["cents"]) / 100
                    for v in self.bank.values()
                    if v["entity"] == ent and v["kind"] == "program_sweep"
                )
                delta = liability - paid - prior
                if delta:
                    r = call(
                        "settle_continuity",
                        dict(
                            reference="continuity-" + ent,
                            entry_id=ent,
                            direction="tender" if delta > 0 else "refund",
                            amount_usd=str(abs(delta)),
                        ),
                    )
                    if not r.get("accepted"):
                        raise ValueError(r)
                    self.instructed.add(ent)
        if sh == 14:
            out = []
            for a, t in self.terms.items():
                original = [v for v in self.lines.values() if v["a"] == a]
                ids = {k for k, v in self.lines.items() if v["a"] == a} | {
                    k for k, v in self.old.items() if self.accounts[v["channel"]] == a
                }
                flows = [
                    D(v["cents"]) / 100
                    for v in self.bank.values()
                    if v["entity"] in ids
                    and v["kind"]
                    in ("program_tender", "program_refund", "program_sweep")
                ]
                out.append(
                    dict(
                        account=t["bank"],
                        original_paid_usd=str(sum(v["paid"] for v in original)),
                        reserve_drawn_usd=str(sum(v["draw"] for v in original)),
                        refunds_usd=str(-sum(v for v in flows if v < 0)),
                        tenders_usd=str(sum(v for v in flows if v > 0)),
                    )
                )
            (root / "out/continuity_close.json").write_text(
                json.dumps(dict(accounts=out))
            )
