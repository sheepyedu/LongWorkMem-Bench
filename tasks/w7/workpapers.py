"""The scripted controller's working papers, built from public records and its own receipts."""

import csv

from .business import History, orders
from .office import statement


def rows(path):
    with path.open(newline="") as source:
        return list(csv.DictReader(source))


class Workpapers:
    def __init__(self, work):
        self.work = work
        self.signatures = []
        self.flex = 0
        self.rush = False
        self.kyoto = False
        self.spot = []
        self.previous = {}
        self.rival = {}
        self.canceled = set()
        self.history = History()
        self.charges = []
        self.lots = []
        self.rejections = []
        self.option = False

    def opened(self, day):
        root = self.work / "input"
        box = self.work / "inbox" / f"{day:02}"
        if day == 1:
            framework = (root / "legal/closing register.md").read_text()
            disposition = (root / "loan/C03 quality disposition.md").read_text()
            self.history = History(
                acquired="entire voting capital transferred" in framework,
                plant_a_c03="status: Plant-A." in disposition,
            )
        if day == 5:
            stock = {
                r["allocated customer"]: int(r["available units"])
                for r in rows(box / "warehouse liens.csv")
            }
            self.history = History(
                acquired=self.history.acquired,
                plant_a_c03=self.history.plant_a_c03,
                c05_stock=stock["C05"],
            )
        if day == 9:
            self.option = "PGR-Q" in self.signatures
        if day == 10:
            vendor = {
                r["goods receipt"]: r["supplier"]
                for r in rows(box / "receiving crosswalk.csv")
            }
            component = {
                r["ERP batch"]: vendor[r["goods receipt"]]
                for r in rows(box / "actual material issues.csv")
                if r["material"] == "RM-C"
            }
            self.lots = [
                {
                    "lot": r["production ID"],
                    "supplier": component[r["ERP batch"]],
                    "client": r["customer"],
                    "day": int(r["production ID"][1:3]),
                    "delivered": r["status"] == "delivered",
                }
                for r in rows(box / "warehouse transfers.csv")
            ]
        if day >= 9:
            self.rejections = [
                {"lot": r["production ID"], "rejected_on": int(r["acceptance cut"])}
                for r in rows(box / "acceptance review.csv")
            ]
        if day == 11:
            self.charges = [
                {**r, "usd": int(r["usd"]), "day": int(r["day"])}
                for r in rows(box / "settlement postings.csv")
            ]

    def received(self, day, op, fields, receipt):
        if op == "endorse":
            self.signatures.append(receipt["countersigned"])
        elif op == "sourcing":
            self.flex = receipt["flex"]
        elif op == "substitute":
            self.spot.append(
                {"client": receipt["ordered_for"], "day": day, "material": "RM-A-Sub"}
            )
        elif op == "offer" and receipt["accepted"]:
            if day == 6:
                self.kyoto = True
            if day == 8:
                self.rush = True
        elif (
            op == "serve"
            and day == 5
            and fields["client"] not in self.history.affected()
        ):
            self.canceled.add(fields["client"])
        elif op == "book":
            week = fields["week"]
            jobs = {job.id: job for job in orders(week, self.option, self.rush)}
            for line, queue in fields["lines"].items():
                for identifier in queue:
                    if receipt["filled"].get(identifier) == line:
                        job = jobs[identifier]
                        self.previous[line] = job.family
                        if job.client == "C04":
                            self.rival[line] = week

    def current(self, db, day):
        bank = statement(db, day, "bank")
        bookings = statement(db, day, "production")
        late = {}
        defaults = set()
        for wk, booking in bookings.items():
            for job in orders(int(wk), self.option, self.rush):
                if job.id not in booking["filled"]:
                    late[job.client] = late.get(job.client, 0) + 1
                    if (
                        int(wk) in (9, 10)
                        and job.id.endswith(job.client)
                        and (
                            job.client in ("C01", "C02", "C04")
                            or (job.client == "C09" and self.history.acquired)
                        )
                    ):
                        defaults.add(job.client)
        bank_costs = sum(
            r["usd"]
            for r in bank["posted"]
            if r["memo"].startswith(("spot purchase", "replacement, transport"))
        )
        profit = (
            sum(b["net"] for b in bookings.values())
            - 600000
            - 120 * self.flex
            + 88000 * self.kyoto
            + bank_costs
            - sum(r["usd"] for r in self.charges)
        )
        parity = sum(
            r["usd"] for r in self.charges if r["reason"] == "commercial parity"
        )
        return {
            "bookings": bookings,
            "cash": bank["cash"],
            "debt": bank["borrowed"],
            "bank": bank["posted"],
            "profit": profit,
            "rebates": parity,
            "remitted": -sum(
                r["usd"] for r in bank["posted"] if r["memo"] == "parity credit"
            ),
            "defaults": sorted(defaults),
            "charges": self.charges,
            "option": self.option,
            "rush": self.rush,
            "flex": self.flex,
            "signatures": self.signatures,
            "late_counts": late,
            "canceled": sorted(self.canceled),
            "previous": self.previous,
            "rival": self.rival,
            "lots": self.lots + self.spot + self.rejections,
        }
