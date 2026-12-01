"""Independent control desk. No access to instance objects, fiscal engine, or future releases."""

import csv
from collections import defaultdict
import re
from openpyxl import load_workbook

DATES = (0, 30, 62, 98, 135, 171, 209, 246, 284, 320)


def round_duty(base, bp):
    return (base * bp + 5000) // 10000


class Evidence:
    def __init__(self):
        self.policy = defaultdict(dict)
        self.entry = {}
        self.pack = {}
        self.quality = {}
        self.owner = {}
        self.rates = {}
        self.books = defaultdict(lambda: defaultdict(list))
        self.amend = {}
        self.cross = {}
        self.levy_rates = {}
        self.stamps = {}
        self.remission = set()
        self.pool_value = {}
        self.attendance = defaultdict(dict)
        self.assign = {}
        self.hearings = {}
        self.vintage = {}

    def load(self, folder, t):
        for path in sorted(folder.iterdir()):
            if path.is_dir():
                continue
            if path.suffix in (".txt", ".eml", ".md"):
                self.read_text(path.read_text(), t)
            elif path.suffix == ".csv":
                with path.open() as fh:
                    reader = csv.reader(fh)
                    h = next(reader, None)
                    if h and h[0] == "register":
                        for r in reader:
                            self.read_row(r)
            elif path.suffix == ".xlsx":
                wb = load_workbook(path, read_only=True, data_only=True)
                try:
                    for ws in wb:
                        it = iter(ws.values)
                        h = next(it, None)
                        if h and h[0] == "register":
                            for r in it:
                                self.read_row(r)
                finally:
                    wb.close()

    def read_row(self, r):
        kind, ref, other, desc, amount, qty, day, status = r
        if status == "posted":
            self.books[kind][ref].append((other, desc, int(amount)))

    def read_text(self, text, t):
        rules = [
            (
                r"Schedule of representation\. (\w+) \| holder ([^|]+) \| responsible division (Line_[A-D])\.",
                ("holder", "line"),
            ),
            (
                r"Plant licence\. (\w+) \| works ([^|]+) \| opening construction ([\w-]+)\. Replacement source ([^\n]+?) requires",
                ("works", "old", "successor"),
            ),
            (
                r"Signed rider\. (\w+) \| annex ([\w-]+) \| protected agreement ([\w-]+) \| spot agreement ([\w-]+)",
                ("annex", "protected", "spot"),
            ),
            (
                r"Service authority\. (\w+) \| designated box ([\w-]+) \| registered signatory ([\w-]+) \| opening preservation through desk (\d+)",
                ("mailbox", "signatory", "until"),
            ),
            (
                r"Beneficiary instruction\. (\w+) \| operating account ([\w-]+) \| trust account ([\w-]+) \| bank lag (\d+)",
                ("op_bank", "trust", "lag"),
            ),
            (r"Valuation warrant\. (\w+) \| includible charge ([^|]+) \|", ("charge",)),
            (
                r"Expansion guarantee for (\w+): the customer requires (\d+) times",
                ("factor",),
            ),
        ]
        for pattern, keys in rules:
            for family, *v in re.findall(pattern, text):
                self.policy[family].update({k: a.strip() for k, a in zip(keys, v)})
        for family, ordinary, original, revised in re.findall(
            r"Gazetted rates\. (\w+) \| general (\d+) bp \| original preference (\d+) bp \| replacement preference (\d+) bp",
            text,
        ):
            self.rates[family] = tuple(map(int, (ordinary, original, revised)))
        for en, f, day, br, tag in re.findall(
            r"Arrival record\. ([\w-]+) \| programme (\w+) \| entry day (\d+) \| broker ([\w-]+) \| status ([^.]+)\.",
            text,
        ):
            self.entry[en] = (f, int(day), br, tag == "predecessor deposit", t)
        self.pack.update(
            {
                a: (b, int(c))
                for a, b, c in re.findall(
                    r"Pack release ([\w-]+) matches pick ([\w-]+)\. Signed at collection day (\d+)",
                    text,
                )
            }
        )
        self.quality.update(
            {
                a: (b, c, int(d))
                for a, b, c, d in re.findall(
                    r"Production acceptance ([\w-]+): fitted ([\w-]+) at ([^\n]+?) on build day (\d+)",
                    text,
                )
            }
        )
        self.owner.update(
            {
                a: (b, c)
                for a, b, c in re.findall(
                    r"Commercial release ([\w-]+): invoiced holder ([^;]+); executed agreement ([\w-]+)",
                    text,
                )
            }
        )
        for br, message in re.findall(
            r"Beneficial interest\. ([\w-]+) \| settlement mandate ([^.]+)\.", text
        ):
            self.assign[br] = "transfer" in message
        for ref, amt in re.findall(
            r"Final value adjustment ([\w-]+): ([+-]\d+) USD", text
        ):
            self.amend[ref] = int(amt)
        for ref, pk in re.findall(
            r"Notice crosswalk ([\w-]+) applies only to parcel ([\w-]+)", text
        ):
            self.cross[pk] = (ref, t)
        for f, bp in re.findall(r"Suspense tariff for (\w+): (\d+) bp", text):
            self.levy_rates[f] = int(bp)
        for br, stamp in re.findall(
            r"Security endorsement ([\w-]+): customs stamp (PV-[LN])", text
        ):
            self.stamps[br] = stamp
        self.remission.update(re.findall(r"Final remission order for (\w+)", text))
        for f, holder, contract in re.findall(
            r"Executed succession for (\w+)\. Eligible transferee ([^;]+); novated agreement ([\w-]+)",
            text,
        ):
            self.policy[f].update(transferee=holder, transfer_contract=contract)
        for f, site, day in re.findall(
            r"Transfer annex for (\w+): licensed site ([^;]+); first qualifying collection day (\d+)",
            text,
        ):
            self.policy[f].update(transfer_site=site, transfer_day=int(day))
        for pool, value in re.findall(
            r"Signed pool consideration ([\w-]+): ([+-]\d+) USD", text
        ):
            self.pool_value[pool] = (int(value), t)
        for pool, pick, h, rev in re.findall(
            r"Pool attendance ([\w-]+) / pick ([\w-]+) / accepted hours (\d+) / revision (\d+)",
            text,
        ):
            if int(rev) > self.attendance[pool].get(pick, (-1, 0))[0]:
                self.attendance[pool][pick] = (int(rev), int(h))
        for f in re.findall(r"Variation listed for (\w+)\.", text):
            self.hearings[f] = t

    def testimony(self, f, text):
        match = re.search(
            r"Service minute: instrument ([\w-]+); effective build day (\d+); test (\w+)\.",
            text,
        )
        if match:
            self.policy[f].update(instrument=match[1], cut=int(match[2]), test=match[3])

    def pool_share(self, op, turn):
        from fractions import Fraction

        total = 0
        for pool, (value, issued) in self.pool_value.items():
            if issued > turn or op not in self.attendance[pool]:
                continue
            hs = {p: r[1] for p, r in self.attendance[pool].items()}
            parcel_for = {pick: pk for pk, (pick, _) in self.pack.items() if pick in hs}
            targets = {
                p: Fraction(abs(value) * h, sum(hs.values())) for p, h in hs.items()
            }
            base = {p: int(v) for p, v in targets.items()}
            order = sorted(hs, key=lambda p: (base[p] - targets[p], parcel_for[p]))
            for p in order[: abs(value) - sum(base.values())]:
                base[p] += 1
            total += base[op] * (1 if value > 0 else -1)
        return total

    def lines(self, en, state, t, mode="expert", deposits=False):
        f, day, _, old_entry, _ = self.entry[en]
        p = self.policy[f]
        general, old, new = self.rates[f]
        out = {}
        for parcel, _, _ in self.books["manifest"][en]:
            op, collect = self.pack[parcel]
            component, plant, build = self.quality[op]
            inv = self.books["crossdock"][op][0][0]
            holder, contract = self.owner[inv]
            basis = self.books["invoice"][inv][0][2]
            charges = {
                description: value
                for _, description, value in self.books["charges"][inv]
            }
            basis += charges[p["charge"]]
            rate = general
            eligible = (
                state
                and state.get("served", 99) <= t
                and (
                    (
                        old_entry
                        and state["filed"] <= int(p["until"])
                        and state["served"] <= 4
                    )
                    or (not old_entry and day >= DATES[state["served"]] - 18)
                )
            )
            if deposits:
                basis += charges["international carriage"]
            else:
                if parcel in self.cross:
                    ref, issued = self.cross[parcel]
                    if issued <= t:
                        basis += self.amend[ref]
                basis += self.pool_share(op, t)
                novated = (
                    state
                    and state.get("elected", 99) <= t
                    and holder == p.get("transferee")
                    and contract == p.get("transfer_contract")
                    and plant == p.get("transfer_site")
                    and collect >= p.get("transfer_day", 10**6)
                )
                if eligible and (holder == p["holder"] or novated):
                    if f not in self.hearings:
                        if plant == p["works"] and component == p["old"]:
                            rate = old
                    elif "cut" in p:
                        legacy = build < p["cut"] or (
                            contract == p["protected"] and component == p["old"]
                        )
                        if legacy:
                            rate = old if plant == p["works"] else general
                        else:
                            tests = dict(
                                construction=component != p["old"],
                                installation=component != p["old"]
                                and collect >= p["cut"] + 4,
                                site=plant == p["successor"],
                            )
                            if (
                                tests[p["test"]]
                                and plant in (p["works"], p["successor"])
                                and day >= p["cut"]
                            ):
                                if state.get("elected", 99) <= t:
                                    rate = new
                            elif plant == p["works"] and component == p["old"]:
                                rate = old
                if mode == "latest" and f in self.hearings:
                    rate = new
                if mode == "sku" and state and state.get("served", 99) <= t:
                    rate = new if f in self.hearings else old
            surcharge = 0
            if self.stamps[self.entry[en][2]] == "PV-L":
                remitted = (
                    not deposits
                    and f in self.remission
                    and state
                    and state["filed"] <= int(p["until"])
                    and state.get("served", 99) <= 4
                    and state.get("elected", 99) <= 7
                    and holder == p["holder"]
                    and contract == p["protected"]
                )
                if not remitted:
                    surcharge = round_duty(
                        self.books["invoice"][inv][0][2], self.levy_rates[f]
                    )
            out[parcel] = round_duty(basis, rate) + surcharge
        return out
