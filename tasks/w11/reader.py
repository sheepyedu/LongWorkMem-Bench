"""Reference desk's reader. Its only inputs are released files and public replies."""

from dataclasses import dataclass, field
from pathlib import Path
import re

from openpyxl import load_workbook


def capture(pattern, text):
    m = re.search(pattern, text, re.M)
    if not m:
        raise ValueError("Missing desk exhibit field: " + pattern)
    return m.group(1)


@dataclass
class Assembly:
    code: int
    part: str
    price: int
    levy: int
    months: int
    birth: int
    names: dict = field(default_factory=dict)
    proofs: dict = field(default_factory=dict)


@dataclass
class Request:
    key: str
    code: int
    company: str
    date: str
    region: str
    tariff: str
    frame: str
    tax_day: str
    purpose: str
    invoice: str
    gross: int
    words: str
    tools: tuple

    @classmethod
    def parse(cls, path):
        text = path.read_text()
        subject = capture(r"^Subject: ([^\n]+)", text)
        key, alias = subject.split(" | ")
        name, mark = alias.split(" / ")
        delivery, region = re.search(
            r"Delivery (\d{4}-\d\d-\d\d) in (NA|EU)\.", text
        ).groups()
        from .ledger import PAY, FILE

        if "Settle the funds and file" in text:
            tools = (PAY, FILE)
        else:
            tools = (PAY,) if "move the funds and reconcile" in text else (FILE,)
        frame = re.search(r"The supply framework is dated ([\d-]+)\.", text)
        return cls(
            key,
            int(mark.split("-")[1]),
            name,
            delivery,
            region,
            capture(r"purchase order quotes the (\w+) price schedule", text.lower()),
            frame[1] if frame else "2025-04-30",
            capture(r"Tax period day ([\d-]+)\.", text),
            capture(r"Booking purpose (\w+)\.", text),
            capture(r"Envelope ([\w-]+)\.", text),
            int(capture(r"Gross USD (\d+)\.", text)),
            text,
            tools,
        )

    def request_record(self):
        for form, holder, field_name in (
            ("W-ST", "warehouse", "batch_serial"),
            ("C-OR", "customer", "frame_sign_date"),
            ("W-EX", "warehouse", "hardware_spec"),
            ("B-AD", "bank", "wire_origin"),
        ):
            if f"Retention endorsement {form}" in self.words:
                return holder, field_name
        return None


class Reader:
    def __init__(self):
        self.parts = {}
        self.companies = {}
        self.original = {}
        self.bank = {}
        self.original_owners = {}
        self.sources = set()
        self.oral = set()
        self.wires = {}

    def ingest(self, folder, window):
        folder = Path(folder)
        self.sources.update(p.stem for p in folder.iterdir())
        if window == 1:

            def records(source):
                book = load_workbook(
                    folder / f"Master-{source}.xlsx", read_only=True, data_only=True
                )
                rows = list(book["Authority"].values)[1:]
                book.close()
                return rows

            for code, company, price, levy, months, part, account in records(
                "Products"
            ):
                code = int(code.split("-")[1])
                self.original[code] = (company, str(account))
                self.parts[part] = Assembly(
                    code, part, price, levy, months, 0, {0: f"SKU-{code}"}
                )
            for _, part, *proof in records("Dealers"):
                self.parts[part].proofs = dict(
                    zip(
                        (
                            "channel",
                            "batch_book",
                            "batch_serial",
                            "frame_sign_date",
                            "wire_origin",
                            "branch",
                        ),
                        proof,
                    )
                )
            self.original_owners.update({str(a): o for a, o, _ in records("Bank")})
            self.bank.update(self.original_owners)
        if window == 3:
            import csv

            maps = []
            for name in ("WIRE-A", "WIRE-B", "WIRE-C"):
                with (folder / (name + ".csv")).open() as f:
                    maps.append({r[1]: r[11] for r in csv.reader(f) if len(r) > 11})
            for advice, wire in maps[0].items():
                slip = maps[1].get(wire)
                if slip in maps[2]:
                    self.wires[advice] = maps[2][slip]
        era = 1 if window == 2 else 2
        for path in folder.glob("ENG-*.md"):
            text = path.read_text()
            code = int(path.stem.split("-")[-1])
            for name, part, months, price, levy in re.findall(
                r"shop traveler for (\S+) calls for a (.*?)\. A service centre can accept a claim for (\d+) months\. "
                r"Book a unit at USD ([\d,]+), excluding the (\d+) percent",
                text,
            ):
                if part not in self.parts:
                    self.parts[part] = Assembly(
                        code,
                        part,
                        int(price.replace(",", "")),
                        int(levy),
                        int(months),
                        era,
                    )
                self.parts[part].names[era] = name
            for part, dealer, slip, lot, date, remitter, branch in re.findall(
                r"intake found a (.*?)\. The dealer imprint was (\S+)\. Stores booked the shipment against receiving slip "
                r"(\S+)\. The factory stamped lot (\S+) on the transit certificate\. Customer confirmation of the supply "
                r"frame gives (\S+)\. A tracer issued by the bank uses (\S+)\. Branch accreditation (\S+) covers",
                text,
            ):
                self.parts[part].proofs = dict(
                    channel=dealer,
                    batch_book=slip,
                    batch_serial=lot,
                    frame_sign_date=date,
                    wire_origin=remitter,
                    branch=branch,
                )
        if (folder / "LEGAL-1.md").exists():
            for company, service, treasury, shell in re.findall(
                r"^([^\n]+?) transfers service on the installed book to (.*?)\. (.*?) assumes new production, "
                r"while assessments for periods before 1 May stay with (.*?), even",
                (folder / "LEGAL-1.md").read_text(),
                re.M,
            ):
                self.companies[company] = (service, treasury, shell)
        if (folder / "BANK-1.md").exists():
            self.bank.update(
                dict(
                    re.findall(
                        r"Account (\d+) vests in (.*?) on 1 May",
                        (folder / "BANK-1.md").read_text(),
                    )
                )
            )

        if (folder / "BANK-2.md").exists():
            letter = (folder / "BANK-2.md").read_text()
            owner, trading = re.search(
                r"([A-Z][a-z]+ Works) trading collections go to ([A-Z]+-[0-9]+)", letter
            ).groups()
            self.bank[trading] = owner
            owner, ordinary = re.search(
                r"([A-Z][a-z]+-[A-Z][a-z]+) reserves 7721 for arrears, with current collections and ordinary costs settled at ([A-Z]+-[0-9]+)",
                letter,
            ).groups()
            self.bank[ordinary] = owner

    def candidates(self, t):
        family = [p for p in self.parts.values() if p.code == t.code]
        clauses = (
            ("Our service electrician found a (.*?) in the assembly", "part"),
            ("dealer imprint on our supply papers reads (.*?)\\.", "channel"),
            ("receiving register has counterfoil (.*?)\\.", "batch_book"),
        )
        for pat, field_name in clauses:
            m = re.search(pat, t.words)
            if m:
                return [
                    p
                    for p in family
                    if (p.part if field_name == "part" else p.proofs[field_name])
                    == m[1]
                    or (field_name == "channel" and p.proofs.get("branch") == m[1])
                ]
        units = int(capture(r"Units (\d+)\.", t.words))
        return [p for p in family if p.price * units == t.gross]

    def resolve(self, t, p, era):
        from dataclasses import replace

        t = replace(t, invoice=self.wires.get(t.invoice, t.invoice))
        company, original_account = self.original[t.code]
        known = [k for k in p.names if k <= era]
        name = p.names[max(known)] if known else f"SKU-{t.code}"
        if era == 2 and p.birth == 2 and t.code in (400, 710) and t.region == "NA":
            name = {400: "400U", 710: "710D"}[t.code]
        if not era or company not in self.companies:
            return (
                name,
                company,
                self.original_owners[original_account],
                original_account,
                company,
                p.levy,
                p.months,
                "clearing",
            )
        service, treasury, shell = self.companies[company]
        fulfil = service if p.birth == 0 else treasury
        if (
            "LEGAL-EU" in self.sources
            and t.region == "EU"
            and t.frame < "2025-04-15"
            and t.date <= "2025-06-15"
        ):
            fulfil = service
        if "WAR-02" in self.oral and t.tariff == "2024" and company == "Alpha":
            fulfil = service
        if (
            era == 2
            and t.region == "EU"
            and t.purpose == "spares"
            and "LEGAL-2" in self.sources
        ):
            fulfil = {
                "Alpha": "Helios-Core",
                "Boreal": "Cedar Export",
                "Cairn": "Delta Marine",
                "Dorian": "Vale Offshore",
            }.get(company, fulfil)
        if (
            "WAR-05" in self.oral
            and era == 2
            and company == "Alpha"
            and t.region == "NA"
            and t.purpose == "spares"
            and t.frame < "2025-04-15"
        ):
            fulfil = service
        company_index = list(self.companies).index(company)
        acct = ("7721", "8841", "9326", "4682")[company_index % 4]
        if (
            not p.birth
            and t.purpose not in ("assessment", "tax", "arrears")
            and not (company == "Alpha" and t.invoice.startswith("INV-A-"))
        ):
            acct = f"RC-{301 + company_index}"
        if era == 2 and acct == "7721" and t.purpose != "arrears":
            acct = "HC-210"
        if era == 2 and acct == "8841" and t.purpose != "tax":
            acct = "SW-246"
        if era == 2 and acct == "8841" and t.purpose == "tax" and p.birth == 0:
            return (name, fulfil, shell, "BR-109", shell, p.levy, p.months, "clearing")
        owner = self.bank.get(acct, service if acct.startswith("RC-") else treasury)
        taxpayer = shell if t.tax_day < "2025-05-01" else treasury
        if era == 2 and acct == "8841":
            owner = taxpayer = "Meridian-Tax-B"
        source = (
            "Alpha-HoldCo escrow"
            if acct == "7721"
            and t.invoice.startswith("INV-A-")
            and t.date < "2025-05-20"
            else "clearing"
        )
        return (name, fulfil, owner, acct, taxpayer, p.levy, p.months, source)
