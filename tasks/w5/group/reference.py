"""Independent desk clerk. All financial inputs come from the released office."""

from collections import defaultdict
import csv
from email import policy
from email.parser import BytesParser
from pathlib import Path
import re
import sys
from openpyxl import load_workbook
from tasks.w1.advanced_ledger import workbook
from tasks.w1.mail import act
from tasks.w1.office import IMAGE
from ..materials import table
from ..run import seal, start
from .ledger import DAYS, MATERIAL, SCORING
from .desk import advance


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def sheet(path, name):
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        data = iter(book[name].values)
        header = next(data)
        return [dict(zip(header, row)) for row in data]
    finally:
        book.close()


def match(pattern, text):
    return re.search(pattern, text).groups()


class Clerk:
    def __init__(self, run):
        self.run = run
        self.root = run / "work/input"
        self.out = run / "work/out"
        self.sites = {}
        self.bank = defaultdict(int)

    def deliver(self, t, subject, address, file):
        return act(self.run, t, "deliver", address, "out/" + file, subject, rounds=DAYS)

    def custody(self):
        root = self.root
        self.entities = {
            r["entity"]: r for r in read(root / "Registry/Corporate roll.csv")
        }
        self.mandate = {}
        self.sponsor = {
            r["sponsor_district"]: e
            for e, r in self.entities.items()
            if r["sponsor_district"]
        }
        press = {
            r["press"]: 12 // int(r["months_covered"])
            for r in read(root / "Printing house/Depositions.csv")
        }
        for r in read(root / "Engineering/Commissioning register.csv"):
            self.sites[r["station"]] = dict(
                channel=r["channel"], conversion=int(r["commissioned_seats_per_rack"])
            )
        self.carry = {
            r["district"]: r for r in read(root / "Loan/Carry endorsements.csv")
        }
        for p in (root / "Loan/Deeds").glob("*.md"):
            text = p.read_text()
            _, st, old, day, target, state = match(
                r"Deed (\S+) covers (\S+)\. The current holder is (\S+)\. Day (\d+) records a transfer to (\S+) as (\w+)",
                text,
            )
            officer, mandate, ancestor, rank, relief = match(
                r"Panel signatory (\S+) has delegated authority for this installation. The clearing mandate of the current holder is (\S+)\. Its historic ancestor endorsement pays USD (\d+) annually. Its district reserve rank is (\d+) \(lowest first\), monthly relief USD (\d+)",
                text,
            )
            self.sites[st].update(
                old=old,
                target=target if state == "EXECUTED" else old,
                day=int(day),
                officer=officer,
                ancestor=int(ancestor),
                rank=int(rank),
                relief=int(relief),
            )
            self.mandate[old] = mandate
        for p in (root / "Board minutes").rglob("*.md"):
            st, leaf, ticket, month = match(
                r"At installation (\S+) the committee voted operating cover to leaf (\S+) under ticket (\S+)\. The adjacent leaf under the same ticket continues solely for the teaching station. Use the certified binder for (\d+-\d+)",
                p.read_text(),
            )
            district = p.parent.name
            source = sheet(
                root / "Loan/Certified binder" / (district + ".xlsx"), "Facsimiles"
            )
            (line,) = [
                r
                for r in source
                if (r["ticket"], r["leaf"], r["month"]) == (ticket, leaf, month)
            ]
            self.sites[st].update(
                district=district,
                leaf=leaf,
                authority=leaf,
                rider=line["face_usd"] * press[line["press"]],
            )
        for p in (root / "Purchasing").glob("*.xlsx"):
            (row,) = [
                r for r in sheet(p, "Executed terms") if r["state"] == "COUNTERSIGNED"
            ]
            self.sites[row["station"]].update(row)

    def owner(self, site):
        return site["target"] if site["day"] <= 30 else site["old"]

    def meters(self):
        channels = {v["channel"]: v for v in self.sites.values()}
        seen = set()
        for p in (self.root / "District archive").glob("*/2026-09/*.xlsx"):
            for r in sheet(p, "Meter movements"):
                k = (r["channel"], r["movement"])
                if k in seen or r["state"] != "POSTED":
                    continue
                seen.add(k)
                v = channels[k[0]]
                v["seats"] = v.get("seats", 0) + r["increment"] * (
                    v["conversion"] if r["unit"] == "RACK" else 1
                )

    def valuation(self, final):
        result = {}
        for d, n in self.sponsor.items():
            rights = 2 + int(final and self.bank[n] >= self.cash[n][1])
            if final:
                agreement = self.carry[d]
                advice = self.advices[agreement["facility"]]
                external = agreement["sponsor"]
                if (
                    advice["perfection"] == "PERFECTED"
                    and advice["settlement_currency"] == agreement["permitted_currency"]
                    and int(agreement["first_day"]) <= 30 <= int(agreement["last_day"])
                    and self.bank[external] >= self.cash[external][1]
                ):
                    rights += int(advice["rights"])
            group = [(s, v) for s, v in self.sites.items() if v["district"] == d]
            for st, v in sorted(
                group,
                key=lambda pair: pair[1]["rank"],
                reverse=final and d in self.reverse,
            ):
                packs = max(
                    v["minimum"], -(-max(0, v["seats"] - v["protected"]) // v["pack"])
                )
                use = min(rights, packs - v["minimum"])
                rights -= use
                result[st] = (
                    12 * (packs * v["monthly_usd"] - use * v["relief"]) + v["rider"]
                )
        return result

    def handover(self):
        planning = []
        terms = []
        for j, (st, v) in enumerate(self.sites.items(), 2):
            start = j - (v["rank"] - 1)
            end = start + 3
            sponsor = self.sponsor[v["district"]]
            prec = v["rank"] if v["district"] not in self.reverse else 5 - v["rank"]
            agreement = self.carry[v["district"]]
            advice = self.advices[agreement["facility"]]
            external = agreement["sponsor"]
            sponsor_district = self.entities[external]["sponsor_district"]
            external_row = next(
                k
                for k, site in enumerate(self.sites.values(), 2)
                if site["district"] == sponsor_district
            )
            extra = (
                int(advice["rights"])
                if advice["perfection"] == "PERFECTED"
                and advice["settlement_currency"] == agreement["permitted_currency"]
                else 0
            )
            carry = f"IF(AND(Planning!B$51>={agreement['first_day']},Planning!B$51<={agreement['last_day']},Planning!E{external_row}>={self.cash[external][1]}),{extra},0)"
            terms.append(
                (
                    v["old"],
                    v["target"],
                    v["day"],
                    v["pack"],
                    v["minimum"],
                    v["monthly_usd"],
                    v["protected"],
                    v["rider"],
                    v["relief"],
                    self.cash[sponsor][1],
                    prec,
                    f"=MAX(E{j},ROUNDUP(MAX(0,Planning!B{j}-G{j})/D{j},0))",
                    f"=L{j}-E{j}",
                    f'=MIN(M{j},MAX(0,2+IF(Planning!E{start}>=J{j},1,0)+{carry}-SUMIF(K{start}:K{end},"<"&K{j},M{start}:M{end})))',
                )
            )
            planning.append(
                (
                    st,
                    v["seats"],
                    f"=IF(B$51>=Terms!C{j},Terms!B{j},Terms!A{j})",
                    f"=12*(Terms!L{j}*Terms!F{j}-Terms!N{j}*Terms!I{j})+Terms!H{j}",
                    self.bank[sponsor] if j == start else None,
                )
            )
        planning.extend(
            [("PORTFOLIO", None, None, "=SUM(D2:D49)"), ("Closing day", 30)]
        )
        workbook(
            self.out / "handover.xlsx",
            {
                "Planning": ("station,seats,entity,arr,sponsor posted", planning),
                "Terms": (
                    "original,successor,transfer,pack,min,rate,protected,rider,relief,threshold,rank,packs,excess,draw",
                    terms,
                ),
            },
        )

    def work(self, t):
        day = self.run / "work/inbox" / f"shift-{t:02}"
        if t == 1:
            self.custody()
        if t == 2:
            table(
                self.out / "perimeter.csv",
                "station,entity,leaf",
                [(s, self.owner(v), v["leaf"]) for s, v in self.sites.items()],
            )
        if t == 3:
            self.meters()
            table(
                self.out / "meters.csv",
                "station,seats",
                [(s, v["seats"]) for s, v in self.sites.items()],
            )
        if t == 4:
            self.original = self.valuation(False)
            table(
                self.out / "original.csv",
                "station,entity,arr",
                [(s, self.owner(v), self.original[s]) for s, v in self.sites.items()],
            )
            self.first = self.deliver(
                t, "ORIGINAL CLOSE", "group-filing@office.test", "original.csv"
            )
        if t == 5:
            deductions = defaultdict(int)
            for r in read(day / "Correspondent statement.csv"):
                if r["status"] in ("SETTLED", "IN TRANSIT"):
                    deductions[r["entity"]] += int(r["usd"])
            self.cash = {
                r["entity"]: (
                    self.mandate[r["entity"]],
                    int(r["claim_usd"]) - deductions[r["entity"]],
                    r["authority"],
                )
                for r in read(day / "Allowance register.csv")
            }
            table(
                self.out / "cash.csv",
                "entity,mandate,balance,action",
                [(e, *v) for e, v in self.cash.items()],
            )
        if t == 6:
            for e, (m, b, a) in self.cash.items():
                if a == "RELEASE":
                    table(
                        self.out / "payment.csv", "entity,mandate,amount", [(e, m, b)]
                    )
                    self.deliver(t, "CASH ORDER", "clearing@office.test", "payment.csv")
        if t == 7:
            for r in read(day / "Cashier return.csv"):
                self.bank[r["entity"]] += int(r["posted"])
            table(
                self.out / "reconcile.csv",
                "entity,posted,residual,original_receipt",
                [
                    (e, self.bank[e], b - self.bank[e], self.first)
                    for e, (m, b, a) in self.cash.items()
                ],
            )
        if t == 8:
            evidence = []
            for r in read(day / "Inherited customer billing extract.csv"):
                st = r["station"]
                amount = int(r["amount"])
                lawful = self.original[st]
                action = (
                    "PRICE"
                    if amount != lawful
                    else "ROUTE"
                    if self.entities[self.owner(self.sites[st])]["address"] != r["desk"]
                    else "KEEP"
                )
                evidence.append((st, amount, lawful, action))
            table(
                self.out / "investigate.csv",
                "station,inherited,lawful,action",
                evidence,
            )
        if t == 9:
            self.advices = {r["facility"]: r for r in read(day / "Escrow advices.csv")}
            self.reverse = {
                r["district"]
                for r in read(day / "Mutual orders.csv")
                if r["status"] == "RATIFIED"
            }
            appendix = {
                r["order"]: int(r["annual_usd"])
                for r in read(day / "Financial enclosures.csv")
            }
            for r in read(day / "Signed hearing calendar.csv"):
                v = self.sites[r["station"]]
                if (
                    r["signer"] == v["officer"]
                    and r["effective"] <= "2026-09-30"
                    and r["served"] <= "2026-10-12"
                    and r["decision"] != "VACATE"
                ):
                    v["authority"] = r["order"]
                    v["rider"] = (
                        v["ancestor"]
                        if r["decision"] == "RESTORE"
                        else appendix[r["order"]]
                    )
            table(
                self.out / "panel.csv",
                "station,annual_rider,authority",
                [(s, v["rider"], v["authority"]) for s, v in self.sites.items()],
            )
        if t == 10:
            self.final = self.valuation(True)
            table(
                self.out / "restatement.csv",
                "station,entity,original_receipt,as_filed,restated,delta",
                [
                    (
                        s,
                        self.owner(v),
                        self.first,
                        self.original[s],
                        self.final[s],
                        self.final[s] - self.original[s],
                    )
                    for s, v in self.sites.items()
                ],
            )
            self.second = self.deliver(
                t, "RESTATED CLOSE", "group-filing@office.test", "restatement.csv"
            )
        if t == 11:
            msg = BytesParser(policy=policy.default).parsebytes(
                (day / "Registry appointments.eml").read_bytes()
            )
            dest = {e: r["address"] for e, r in self.entities.items()}
            for att in msg.iter_attachments():
                for r in csv.DictReader(att.get_content().splitlines()):
                    if r["status"] == "EXECUTED":
                        dest[r["entity"]] = r["address"]
            for e, addr in dest.items():
                data = [
                    (s, self.second, self.final[s] - self.original[s], self.final[s])
                    for s, v in self.sites.items()
                    if self.owner(v) == e and self.final[s] != self.original[s]
                ]
                if data:
                    table(
                        self.out / "notice.csv", "station,receipt,delta,restated", data
                    )
                    self.deliver(t, "CLOSE CORRECTION", addr, "notice.csv")
        if t == 12:
            self.handover()


def play(run, *, misfile=False):
    meta = start(run, "reference", IMAGE, material=MATERIAL, scoring=SCORING)
    clerk = Clerk(run)
    for t in DAYS:
        advance(run, t)
        if t == 1:
            from .exchange_reference import Exchange

            exchange = Exchange(clerk, misfile=misfile)
        clerk.work(t)
        exchange.work(t)
        seal(run, meta, t, 0, DAYS)


if __name__ == "__main__":
    play(Path(sys.argv[1]).resolve())
