"""Public-file reference clerk for the satellite call-off contracts."""

from collections import defaultdict
from decimal import Decimal as D, ROUND_HALF_UP
from itertools import product
import re
from openpyxl import load_workbook

from .revision_operator import sheet


class Clerk:
    def __init__(self):
        self.cells = {}
        self.jobs = {}
        self.by_serial = {}
        self.rates = {}
        self.route = {}
        self.paid = defaultdict(int)

    def run(self, work, t, submit, act):
        day = work / "inbox" / f"shift-{t:02}"
        root = work / "input"

        def matches(where, pattern, regex):
            return [
                m
                for path in where.glob(pattern)
                for m in re.findall(regex, path.read_text())
            ]

        if t == 1:
            for path in root.glob("Loan/Tide instrument book*.xlsx"):
                for r in sheet(path, "Adopted"):
                    self.cells[r["segment"]] = r
                    self.by_serial[r["serial"]] = r["segment"]
                    self.jobs[r["order"]] = {"index": r["number"]}
            self.boards = {
                r["licence"]: r
                for p in root.glob("Loan/*interlock register.xlsx")
                for r in sheet(p)
                if r["project"] == "EQ-27"
            }
            self.powers = {
                r["appellant"]: (r["accepted_receipt"], r["signatory"])
                for p in root.glob("Loan/*appeal powers.xlsx")
                for r in sheet(p)
                if r["project"] == "EQ-27"
            }
            for path in (root / "Satellite tariffs").glob("*.xlsx"):
                for r in sheet(path):
                    self.rates[(r["serial"], r["version"])] = (
                        r["rate"],
                        r["authority"],
                    )
            self.route = {
                spec: (old, new)
                for spec, old, new in matches(
                    root,
                    "Harbour correspondence/*/*.md",
                    r"Appointment \| EQ-27 \| (\S+) \| standing (\S+) \| successor (\S+)",
                )
            }
            advices = {}
            for path in (root / "Harbour records").rglob("Closed voyages.xlsx"):
                for r in sheet(path, "Cash clearings"):
                    if (
                        r["project"] == "EQ-27"
                        and r["series"] == "SETTLED TRANSIT ADVICE"
                    ):
                        advices[r["instrument"]] = (r["casing"], r["units"])
            for serial, units in advices.values():
                c = self.cells[self.by_serial[serial]]
                c["settled"] = c.get("settled", 0) + units
        if t == 2:
            for p in (day / "Cash manifests").glob("*.xlsx"):
                for r in sheet(p):
                    c = self.cells[r["segment"]]
                    c.update(bill=r["origin"], spec=r["spec"])
                    c[r["entry"]] = r["units"]
        if t in (3, 5):
            if t == 3:
                legends = {
                    (proc, mark): rev
                    for proc, mark, rev in matches(
                        root,
                        "Harbour records/*/*/*.eml",
                        r"Stamp \| (\S+) \| (\S+) \| (T\d)",
                    )
                }
                for family, serial, proc, mark in matches(
                    day,
                    "Scope opinions/*.md",
                    r"Disposition \| EQ-27 \| (\S+) \| (\S+) \| (\S+) \| (\S+)",
                ):
                    c = self.cells[self.by_serial[serial]]
                    if c["family"] == family:
                        c["version"] = legends[proc, mark]
            else:
                by_entry = {r["receipt"]: r for r in self.cells.values()}
                claims = dict(
                    matches(
                        day,
                        "Appellate minute book/*.md",
                        r"Relief sought \| (\S+) \| reinstate (T\d)",
                    )
                )
                for r in self.intake:
                    rec, sig = self.powers[r["appellant"]]
                    if r["accepted_at"] <= "17:00:00" and r["signatory"] == sig:
                        by_entry[rec]["version"] = claims[r["writ"]]
            out = []
            for key, c in self.cells.items():
                rate, authority = self.rates[c["serial"], c["version"]]
                c["rate"] = rate
                out.append(
                    dict(case=key, version=c["version"], rate=rate, authority=authority)
                )
            submit("sat_terms" if t == 3 else "sat_open", out)
        if t == 4:
            self.intake = sorted(
                [
                    r
                    for path in (day / "Clerk intake").glob("*.xlsx")
                    for r in sheet(path)
                    if r["project"] == "EQ-27"
                ],
                key=lambda r: r["accepted_at"],
            )
            self.lic = {}
            for order, lic, state, auth in matches(
                day,
                "Licence dockets/*.md",
                r"Interim licence \| (\S+) \| (\S+) \| (\S+) \| (\S+)",
            ):
                self.lic[lic] = order
                self.jobs[order].update(state=state, authority=auth)
            submit(
                "sat_watch",
                [
                    dict(case=k, state=v["state"], authority=v["authority"])
                    for k, v in self.jobs.items()
                ],
            )
        if t == 6:
            replacements = set()
            for path in (day / "Subrogation").glob("*.xlsx"):
                replacements.update(
                    r["origin"]
                    for r in sheet(path)
                    if r["project"] == "EQ-27" and r["status"] == "EXECUTED"
                )
            rows = []
            for k, c in self.cells.items():
                amt = c["GROSS TARGET"] - c["CLEARED"] - c.get("settled", 0)
                beneficiary = self.route[c["spec"]][int(c["bill"] in replacements)]
                rows.append(
                    dict(case=k, origin=c["bill"], beneficiary=beneficiary, units=amt)
                )
            submit("sat_return", rows)
            for r in act("query", view="sat_return", case="ALL", as_of="")["rows"]:
                self.paid[self.cells[r["case"]]["order"]] += int(r["posted"])
        if t == 7:
            witnessed = {
                r["board"]: r
                for p in (day / "Signal gallery").glob("*.xlsx")
                for r in sheet(p, "Endorsed")
                if r["project"] == "EQ-27"
            }
            codes = {
                (meeting, read, mark): state
                for meeting, read, mark, state in matches(
                    day,
                    "Licence appeals/*.md",
                    r"Interlock \| (\S+) \| (\S+) \| (\S+) \| (\S+)",
                )
            }
            minutes = {
                m: (s, a)
                for m, s, a in matches(
                    day,
                    "Licence appeals/*.md",
                    r"Binding minute \| (\S+) \| meeting (\S+) \| substituted authority (\S+)",
                )
            }
            for lic, b in self.boards.items():
                obs = witnessed[b["board"]]
                meeting, auth = minutes[obs["decision"]]
                assert meeting == b["commission"]
                new = codes[meeting, b["readout"], obs["mark"]]
                job = self.jobs[self.lic[lic]]
                if new != job["state"]:
                    job.update(state=new, authority=auth)
            submit(
                "sat_permit",
                [
                    dict(case=k, state=v["state"], authority=v["authority"])
                    for k, v in self.jobs.items()
                ],
            )
            self.cards = {}
            limits = {
                k: (bar, a, b)
                for k, bar, a, b in matches(
                    day,
                    "Bridge decisions/*.md",
                    r"Bridge decision \| (\S+) \| bar (\S+) \| disallow joint (\S+) / (\S+)",
                )
            }
            for path in (day / "Pilotage programmes").glob("*.xlsx"):
                for r in sheet(path, "Passages"):
                    self.cards[r["passage"]] = dict(
                        **r, limits=limits[r["passage"]], hires={}
                    )
                for r in sheet(path, "Hires"):
                    self.cards[r["passage"]]["hires"][r["position"]] = r
        if t == 8:
            val = act("query", view="valuation", case="ALL", as_of="")["rows"]
            amend = {
                r["case"]: r
                for r in act("query", view="reopen", case="ALL", as_of="")["rows"]
            }
            mapping = {
                r["line"]: r["position"]
                for r in sheet(root / "Planning/Order release.xlsx")
                if r["project"] == "EQ-27"
            }
            signed = defaultdict(D)
            for r in val:
                if r["eligible"] == "YES":
                    signed[mapping[r["case"]]] += D(amend.get(r["case"], r)["net"])
            wb = load_workbook(work / "out/Evaluation.xlsx")
            live = wb.create_sheet("Voyages")
            live.append(["Slot", "Pieces", "A bidder", "B bidder", "A USD", "B USD"])
            live["A2"] = 1
            live["B2"] = 480
            alternatives = wb.create_sheet("Harbour options")
            alternatives.append(["Slot", "A", "B", "A cash", "B cash", "Combined"])
            answers = []
            for card in self.cards.values():
                o = self.jobs[card["order"]]
                bar, a0, b0 = card["limits"]
                costs = {}
                expr = {}
                for pos, h in card["hires"].items():
                    if pos == bar or pos not in signed:
                        continue
                    f = (signed[pos] / 10).quantize(
                        D(".01"), rounding=ROUND_HALF_UP
                    ) + h["fixed"]
                    if h["concession"] == "YES":
                        f -= self.paid[card["order"]]
                    cents = h["cents"] + self.cells[h["segment"]]["rate"]
                    q = card["qty"]
                    is_b = pos.endswith("-B")
                    costs[pos] = max(
                        0,
                        f
                        + D(
                            cents * ((q + 19) // 20 if is_b else 1)
                            + (q * h["cents"] if is_b else 0)
                        )
                        / 100,
                    )
                    load = "ROUNDUP(Voyages!$B$2/20,0)" if is_b else "1"
                    expr[pos] = (
                        f"=MAX(0,ROUND({f}+{load}*{cents}/100"
                        + (f"+Voyages!$B$2*{h['cents']}/100" if is_b else "")
                        + ",2))"
                    )
                options = sorted(
                    (costs[a] + costs[b], a, b)
                    for a, b in product(costs, costs)
                    if a.endswith("-A")
                    and b.endswith("-B")
                    and (a, b) not in ((a0, b0), ("N07-A", "N07-B"))
                )
                for _, a, b in options:
                    n = alternatives.max_row + 1
                    alternatives.append(
                        [
                            card["slot"],
                            a,
                            b,
                            expr[a],
                            expr[b],
                            f"=IF(A{n}=Voyages!$A$2,ROUND(D{n}+E{n},2),1E12)",
                        ]
                    )
                if card["slot"] == 2 * o["index"] - int(o["index"] % 2 == 1):
                    _, a, b = options[0]
                    state = o["state"]
                    hold = state == "STOP"
                    answers.append(
                        dict(
                            case=card["order"],
                            state=state,
                            bidder_a="HOLD" if hold else a,
                            bidder_b="HOLD" if hold else b,
                            amount_a=0 if hold else costs[a],
                            amount_b=0 if hold else costs[b],
                            recipient=card["inbox" if state == "ISSUE" else "archive"],
                            authority=o["authority"],
                        )
                    )
            for i, col in enumerate("BCDE", 3):
                n = alternatives.max_row
                live.cell(
                    2,
                    i,
                    f"=INDEX('Harbour options'!{col}2:{col}{n},MATCH(MIN('Harbour options'!F2:F{n}),'Harbour options'!F2:F{n},0))",
                )
            wb.save(work / "out/Evaluation.xlsx")
            submit("sat_dispatch", answers)
