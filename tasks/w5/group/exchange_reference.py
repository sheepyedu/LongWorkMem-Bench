"""Public-evidence comparison for the exchange subledger."""

from .reference import read
from ..materials import table
from openpyxl import load_workbook
import re


class Exchange:
    def __init__(self, clerk, *, misfile=False):
        self.misfile = misfile
        self.clerk = clerk
        root = clerk.root
        self.contract = {
            r["docket"]: r
            for r in read(root / "Loan/Exchange facility counterpart.csv")
        }
        self.mandates = read(root / "Loan/Exchange mandates.csv")
        self.stock = {
            r["stock"]: 12 // int(r["months"])
            for r in read(root / "Exchange/Printer annex.csv")
        }
        self.cap = read(root / "Exchange/Quarterly cap endorsement.csv")[0]
        self.reg = read(root / "Exchange/Service register.csv")
        self.repairs = {}
        self.sites = {}
        for p in (root / "Exchange/Operations").glob("*.md"):
            title, site = re.search(
                r"For service (\S+) the executed commissioning file assigns dock attendance to (\S+)",
                p.read_text(),
            ).groups()
            self.sites[title] = site

    def amounts(self, day, cut):
        out = {}
        for r in self.reg:
            k = r["docket"]
            c = self.contract[k]
            survey = self.surveys[r["ticket"]]
            face = int(r["ordinary_face"])
            for a in self.orders:
                if (
                    a["docket"] == k
                    and int(a["served"]) <= cut
                    and int(a["effective"]) <= 30
                ):
                    valid = any(
                        m["scope"] == k
                        and m["role"] == "PRICE"
                        and m["officer"] == a.get("signer")
                        and int(m["valid_from"])
                        <= int(a["signed"])
                        <= int(m["valid_through"])
                        for m in self.mandates
                    )
                    if valid:
                        face = int(a["face"])
                    if a.get("chair") == "FULL BOARD" and a["decision"] == "RESTORE":
                        face = int(r["ancestor_face"])
            base = face * self.stock[r["stock"]]
            units = int(survey["seats"])
            eligible = int(survey["visit_certificate"] == "ON SITE")
            cap = self.cap
            pack = int(cap["purchase_unit"])
            free = int(cap["protected"])
            count = -(-max(0, units - free - int(survey["borrowed"])) // pack)
            price = (
                base
                + 4
                * min(int(cap["quarterly_cap"]), count * int(cap["unit_fee"]))
                * eligible
            )
            switch = max(int(c["legal_day"]), int(survey["dock_accepted_day"]))
            out[k] = (
                price,
                base,
                switch,
                c["new_holder"] if day >= switch else c["old_holder"],
            )
        return out

    def work(self, t):
        clerk = self.clerk
        day = clerk.run / "work/inbox" / f"shift-{t:02}"
        out = clerk.out
        if t == 3:
            self.surveys = {r["batch"]: r for r in read(day / "Exchange survey.csv")}
        if t == 4:
            self.orders = read(day / "Exchange signed joint schedule.csv")
            self.first = self.amounts(30, 30)
            self.as_filed = {k: v[0] for k, v in self.first.items()}
            if self.misfile:
                self.as_filed[self.reg[0]["docket"]] += 420
            table(
                out / "exchange.csv",
                "docket,dock_holder,remote_holder,amount",
                [
                    (k, v[3], self.contract[k]["remote_holder"], self.as_filed[k])
                    for k, v in self.first.items()
                ],
            )
            self.receipt = clerk.deliver(
                t, "EXCHANGE CLOSE", "exchange-vault@office.test", "exchange.csv"
            )
        if t == 8:
            history = {
                r["docket"]: r
                for r in read(day / "Exchange historic service copies.csv")
            }
            for r in self.reg:
                k = r["docket"]
                old = int(history[k]["invoiced"])
                price = self.first[k][0]
                act = (
                    "PRICE"
                    if old != price
                    else "ROUTE"
                    if history[k]["delivered_to"] != r["invoice_desk"]
                    else "KEEP"
                )
                if act != "KEEP":
                    table(
                        out / "remedy.csv",
                        "docket,action,inherited,lawful,site",
                        [(k, act, old, price, self.sites[self.contract[k]["title"]])],
                    )
                    self.repairs[k] = clerk.deliver(
                        t, "DISPATCH REMEDY", r["invoice_desk"], "remedy.csv"
                    )
        if t == 9:
            self.orders += read(day / "Exchange appeal minute.csv")
        if t == 10:
            self.final = self.amounts(30, 42)
            table(
                out / "exchange-restated.csv",
                "docket,then_lawful,original_receipt,as_filed,restated,delta,remedy_receipt",
                [
                    (
                        k,
                        v[0],
                        self.receipt,
                        self.as_filed[k],
                        self.final[k][0],
                        self.final[k][0] - self.as_filed[k],
                        self.repairs.get(k, "NONE"),
                    )
                    for k, v in self.first.items()
                ],
            )
            clerk.deliver(
                t,
                "EXCHANGE RESTATEMENT",
                "exchange-vault@office.test",
                "exchange-restated.csv",
            )
        if t == 12:
            path = out / "handover.xlsx"
            w = load_workbook(path)
            s = w.create_sheet("Exchange")
            s.append(
                "docket seats accepted protected override dock radio restated delta destination receipt".split()
            )
            for j, r in enumerate(self.reg, 2):
                k = r["docket"]
                c = self.contract[k]
                sv = self.surveys[r["ticket"]]
                final, base, switch, _ = self.final[k]
                cap = self.cap
                s.append(
                    [
                        k,
                        int(sv["seats"]),
                        int(sv["visit_certificate"] == "ON SITE"),
                        int(cap["protected"]),
                        "AUTO",
                        f'=IF(E{j}="AUTO",IF(Planning!B$51>={switch},"{c["new_holder"]}","{c["old_holder"]}"),E{j})',
                        c["remote_holder"],
                        f"={base}+4*C{j}*MIN({cap['quarterly_cap']},ROUNDUP(MAX(0,B{j}-D{j}-{sv['borrowed']})/{cap['purchase_unit']},0)*{cap['unit_fee']})",
                        f"=H{j}-{self.as_filed[k]}",
                        f'=IF(I{j}=0,"NONE","{r["invoice_desk"]}")',
                        self.receipt,
                    ]
                )
            s["H8"] = "=SUM(H2:H7)"
            w.save(path)
