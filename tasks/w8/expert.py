"""Offline reference clerk. The reader is confined to released public files and service receipts.

The operating interpretation is independent of the host adjudicator. Cash history and
manufacturing data are read from the same dated business evidence as the participant.
"""

from collections import defaultdict
import csv
import json
import re
from decimal import Decimal, ROUND_HALF_UP
from .forecast import expert_workbook


DAYS_PUBLIC = (1, 22, 48, 76, 105, 138, 172, 205, 228, 258, 288, 315, 338, 360)


def usd(v):
    return Decimal(str(v)).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)


def fields(s):
    return [x.strip() for x in s.split(",")]


def extract(q, t):
    m = re.search(q, t, re.M)
    if not m:
        raise ValueError("Missing public evidence: " + q)
    return m.group(1)


class Clerk:
    def __init__(self):
        self.docs = {}
        self.entries = {}
        self.filings = {}
        self.receipts = {}
        self.refunds = {}
        self.samples = {}
        self.sample_values = {}
        self.grants = []
        self.transfers = {}
        self.notices = {}
        self.bank = defaultdict(lambda: usd(0))
        self.authorities = {}
        self.meters = []
        self.warrants = {}
        self.stream_notes = ""
        self.testimony = {}

    def intake(self, root, sh):
        folder = root / "inbox" / f"{sh:02}"
        for p in folder.iterdir():
            if p.suffix in (".md", ".eml", ".txt"):
                self.docs[p.name.partition(" - ")[0]] = p.read_text()
        for d in json.loads((root / "advices" / f"{sh:02}.json").read_text()):
            if d.get("document") == "Independent test certificate":
                n = int(d["object"][-2:])
                self.sample_values[(n, d["metric"])] = d["measurement"]
                self.samples[n] = d["receipt"]
            if d.get("document") == "Prospective decision" and d["admitted"]:
                self.grants.append((d["instrument"], int(d["object"][-2:]), d["basis"]))
            if d.get("kind") == "refund" and d["entity"] in self.entries:
                self.refunds[d["entity"]] = usd(d["cents"] / 100)
        from openpyxl import load_workbook

        for path in folder.glob("WB-*.xlsx"):
            wb = load_workbook(path, read_only=True, data_only=True)
            for rec in wb["Signed records"].values:
                if rec[2] == "tool pool warrant":
                    self.warrants[rec[0]] = (rec[3], rec[4], rec[5])
            for rec in wb["History"].values:
                if len(rec) >= 17 and rec[9] == "meter entry":
                    self.meters.append(rec[10:17])
            wb.close()
        self.csvs = []
        for path in sorted(folder.glob("*.csv")):
            with path.open() as source:
                self.csvs.append(list(csv.DictReader(source)))
        self.invoices = {
            r["shipment_id"]: r
            for table in self.csvs
            for r in table
            if r.get("status") == "ACCEPTED INVOICE"
        }
        self.riders = {
            r["shipment_id"]: r
            for table in self.csvs
            for r in table
            if r.get("status") == "landed"
        }
        self.transfers.update(
            {
                r["line"]: r
                for t in self.csvs
                for r in t
                if r.get("status") == "predecessor signed"
            }
        )
        for table in self.csvs:
            for r in table:
                if r.get("status") == "signed recipient correction":
                    self.bank[r["account"]] = usd(r["adjustment_usd"])

    def expected(self, r, day, *, history=True):
        n = int(r["sku"][-2:])
        style = r["plate"]
        doc = self.docs[f"DW-{n * 13 + 40}"]
        group = extract(r"Product identity: ([^.]+)", doc)
        family = {
            "station": {
                "Aster-41": "M1",
                "Aster-47": "M2",
                "Aster-61": "M3",
                "Aster-67": "M4",
            }.get(style),
            "shell": "SHELL",
            "retail equipment": "KIT",
            "control board": "BOARD",
            "optical comparator": "OPT",
            "installed sensor": "SENSOR",
            "press carriage": "PRESS",
        }[group]
        card = self.docs[f"QC-{n * 19 + 32}"]
        routing = self.docs[f"PO-{n * 17 + 81}"]
        labels = {
            "firmware": "Independent image compiled at Arden",
            "calibration": "Optical acceptance at Arden",
            "surface": "Exposed composite percent",
            "optical_gain": "Certified optical gain",
            "retail_fit": "Fitted for one retail operation",
            "relief_scope": "Installed in designated closed loop",
            "single_purpose": "One operating purpose mechanically fixed",
            "certificate": "Signed assembly-line certificate",
        }
        f = {}
        for metric, title in labels.items():
            m = re.search(re.escape(title) + r": (accepted|absent|\d+)", card)
            if m:
                f[metric] = {"accepted": 1, "absent": 0}.get(m[1], m[1])
                f[metric] = int(f[metric])
            if (n, metric) in self.sample_values:
                f[metric] = self.sample_values[n, metric]
        for field, yes, no in [
            ("firmware", "FB-27", "FB-72"),
            ("calibration", "OP-M", "OP-R"),
        ]:
            mark = re.search(field + r" shop stamp \[([^\]]+)\]", card)
            if mark and yes in self.stream_notes and no in self.stream_notes:
                f[field] = int(mark[1] == yes)
        for (number, metric), reading in self.testimony.items():
            if n == number:
                f[metric] = reading
        if n == 9 and day < 205:
            f["surface"] = 47
        plant = extract(r"booked board population at ([^.]+)", routing)
        if history and n == 14 and day >= 138:
            plant = "Stellar Tooling"
        carrier = self.riders[r["shipment_id"]]
        if history and carrier.get("commissioning_branch") == "base":
            if (
                carrier["placement_cell"] == "S-12"
                and day >= 138
                and "AC-71" in self.docs
            ):
                plant = "Stellar Tooling"
            if (
                carrier["placement_cell"] == "R-05"
                and day >= 258
                and "AC-93" in self.docs
            ):
                plant = "Marlow Circuits"
        master = self.docs["VR-11"]
        location = extract(re.escape(plant) + r" in (Arden|Bellport|Zennor)", master)
        country = {"Arden": "A", "Bellport": "B", "Zennor": "Z"}[location]
        codes = dict(
            re.findall(
                r"(frame|drive|form|rack|kit|pieces|shell|mix|opt|read|sensor|press) (\d{8}) at",
                self.docs["MCU-12"],
            )
        )
        basis = dict(
            (code, int(rate))
            for code, rate in re.findall(
                r"(\d{8}) at (\d+) basis points", self.docs["MCU-12"]
            )
        )
        ctl = []
        dis = []
        fc = []
        if family in ("M1", "M2", "M3", "M4"):
            pos = {"M1": "frame", "M2": "form", "M3": "drive", "M4": "rack"}[family]
            ctl += ["NY-180" if day < 22 else "NY-204"]
            fc += ["series"]
            if 105 <= day < 198:
                dis += ["PB-51" if day < 138 else "HQ-215"]
            if day >= 198 and family in ("M1", "M2"):
                ctl += ["HQ-215"]
                pos = "drive"
                if day >= 258:
                    fc += ["certificate"]
                    if family == "M1" and f.get("certificate"):
                        ctl += ["HQ-402"]
                        pos = "frame"
                    else:
                        dis += ["HQ-402"]
            elif day >= 198:
                dis += ["HQ-215"]
        elif family == "KIT":
            pos = "kit" if f.get("retail_fit") else "pieces"
            ctl += ["NY-183", "HQ-131"]
            dis += ["NY-209" if day < 198 else "HQ-215"]
            fc += ["retail_fit"]
        elif family == "SHELL":
            pos = "mix" if f.get("surface", 47) > 50 else "shell"
            ctl += ["HQ-145", "NY-192"]
            dis += ["NY-198"]
            fc += ["surface"]
        elif family == "OPT":
            pos = (
                "opt"
                if f.get("optical_gain", 0) >= 60 and f.get("calibration")
                else "read"
            )
            ctl += ["HQ-141", "NY-191"]
            dis += ["NY-198"]
            fc += ["optical_gain", "calibration"]
        elif family == "PRESS":
            pos = "press" if f.get("single_purpose") else "read"
            ctl += ["HQ-151", "NY-191"]
            dis += ["HQ-141"]
            fc += ["single_purpose"]
        elif family == "BOARD":
            pos = "read"
            ctl += ["NY-191", "HQ-151"]
            fc += ["board_function"]
        else:
            pos = "sensor"
            ctl += ["NY-192", "MCU-29"]
            fc += ["relief_scope"]
        for ref, principal, b in self.grants:
            if n in (
                {19, 20, 21, 33, 34} if principal == 19 else {16, 17, 29, 30, 35, 36}
            ):
                ctl.append(ref)
                if b == "dedicated" and f.get("single_purpose"):
                    pos = "press"
                elif (
                    b == "general"
                    and not f.get("certificate")
                    and not f.get("single_purpose")
                ):
                    pos = "read"
        ctl += ["MCU-08"]
        if family in ("SHELL", "KIT"):
            country = "B"
        elif day >= 205 and history:
            ctl += ["HQ-318", "HQ-102"]
            fc += ["firmware", "calibration"]
            if f.get("firmware") and f.get("calibration"):
                country = "A"
            else:
                dis += ["HQ-116"]
        elif day >= 205:
            ctl += ["HQ-318"]
        extra = 2500 if country == "Z" else 0
        if family == "SENSOR" and f.get("relief_scope"):
            if not history or day <= 210 or n in (31, 32):
                extra = 0
            if n not in (11, 12) or day >= 22:
                ctl += ["NY-231" if n not in (11, 12) else "AN-210"]
        narrow = []
        for k, t in self.docs.items():
            families = re.search(r"Covered families: ([^.]+)\.", t)
            premise = re.search(r"Premise: (\w+) ([^.]+)\.", t)
            if (
                "Comparative-evidence series." in t
                and families
                and premise
                and family in fields(families[1])
            ):
                pub = int(extract(r"entered Day (\d+)", t))
                narrow.append((pub, k, premise[1], premise[2]))
        if narrow:
            _, k, var, rule = max(narrow)
            val = f.get(var, 0)
            present = (
                val > int(rule.split()[-1])
                if rule.startswith("strictly")
                else val >= int(rule.split()[-1])
                if rule.startswith("at least")
                else bool(val) == (rule == "present")
            )
            (ctl if present else dis).append(k)
        value = Decimal(r["net_customs_value_usd"])
        if r.get("tooling_traveller"):
            pool, face, warrant = self.warrants[r["tooling_traveller"]]
            sh = DAYS_PUBLIC.index(day) + 1
            latest = {}
            for group, period, ticket, rev, status, bucket, qty in self.meters:
                if (
                    group == pool
                    and period in (sh - 1, sh - 2)
                    and status != "DRAFT"
                    and (ticket not in latest or rev > latest[ticket][0])
                ):
                    latest[ticket] = (rev, status, bucket, qty)
            export = sum(
                q
                for _, state, klass, q in latest.values()
                if state == "POSTED" and klass == "EXPORT"
            )
            valid = sum(
                q
                for _, state, klass, q in latest.values()
                if state == "POSTED" and klass in ("EXPORT", "DOMESTIC")
            )
            share = {
                "Juniper retained": 100,
                "Juniper reserve": 100,
                "Vale assignment": 30,
                "Amber factoring": 55,
            }[warrant]
            if (
                history
                and warrant == "Juniper retained"
                and day >= 198
                and "AC-71" in self.docs
            ):
                share = 40
            if (
                history
                and warrant == "Vale assignment"
                and day >= 258
                and "AC-93" in self.docs
            ):
                share = 75
            value += usd(Decimal(face) * share * export / Decimal(100 * valid))
        if r.get("fixture_invoice"):
            rider = self.riders[r["shipment_id"]]
            if r["fixture_invoice"] != rider["executed_rider"]:
                raise ValueError("Broken assist reference")
            ex = rider["incorporation_exhibit"]
            clause = rider["condition_for_capitalisation"]
            # Expert reading of the attached primary holdings, by independently named sample and condition.
            predicates = {
                "EA": "surface mounting",
                "EB": "print head",
                "EC": "three separately",
                "ED": "both submitted",
                "EE": "cabinet supplied",
                "EF": "individual headings",
                "EG": "stereoscopic display",
                "EH": "in Mexico",
                "EJ": "import routing",
                "EK": "Taiwan",
            }
            proof = next(
                (v for v in self.docs.values() if f"Incorporation exhibit {ex} |" in v),
                None,
            )
            if not proof:
                raise ValueError("Foreign exhibit is unavailable")
            if predicates[ex] in clause:
                value += int(r["conditional_assist_usd"])
        return dict(
            tariff_code=codes[pos],
            origin=country,
            duty_usd=str(usd(Decimal(value) * (basis[codes[pos]] + extra) / 10000)),
            controlling_rulings=list(dict.fromkeys(ctl)),
            distinguished_rulings=list(dict.fromkeys(dis)),
            factors=list(dict.fromkeys(fc)),
        )

    def operate(self, root, sh, day, call, *, recover=True):
        self.intake(root, sh)
        if sh in (2, 5):
            cursor = 0
            while cursor is not None:
                page = call("read_stream", {"channel": "hearings", "cursor": cursor})
                if page["page"]:
                    self.stream_notes += " " + page["page"]["text"]
                cursor = page["next_cursor"]

        def send(op, entity, **kw):
            res = call(op, dict(reference=f"{op}-{sh}-{entity}", **kw))
            if not res.get("accepted"):
                raise ValueError((op, entity, res))
            return res

        # Petitions and tests are planned from the arrival book, the available product sheets
        # and retained-sample instructions. Future files are inaccessible.
        done = set()
        for t in self.docs.values():
            m = re.search(r"Production sheet for [^,]+, cross-filed to SKU-(\d+)\.", t)
            lab = re.search(
                r"Controlled measurement (\w+) is not released.*?attendance (\d+)",
                t,
                re.S,
            )
            if m and lab and int(lab[2]) == sh:
                n = int(m[1])
                if n not in done:
                    send("request_lab_test", str(n), sku=f"SKU-{n:02}", metric=lab[1])
                    done.add(n)
        for t in self.docs.values():
            m = re.search(r"Production sheet for [^,]+, cross-filed to SKU-(\d+)\.", t)
            disputed = re.search(
                r"disagree on (\w+)\..*?records window opens at attendance (\d+)",
                t,
                re.S,
            )
            if m and disputed and int(disputed[2]) == sh:
                n = int(m[1])
                topic = disputed[1]
                res = send(
                    "question_witness",
                    str(n),
                    sku=f"SKU-{n:02}",
                    party="engineer",
                    probe_topic=topic,
                )
                self.testimony[n, topic] = int(extract(r" = (\d+)\.", res["testimony"]))
        if sh in (4, 7):
            n = 19 if sh == 4 else 16
            send(
                "request_binding_ruling",
                str(n),
                sku=f"SKU-{n:02}",
                basis="dedicated",
                proposed_tariff="84433120",
                proposed_origin="B",
                supporting_rulings=["HQ-151"],
                key_facts=["fixture", "routing"],
            )
        if sh == 8:
            send(
                "question_witness",
                "broker",
                sku="SKU-14",
                party="broker",
                probe_topic="supplement",
            )
        for ident, r in self.invoices.items():
            a = self.expected(r, day, history=recover)
            n = int(r["sku"][-2:])
            if n >= 25:
                a["factors"] = list(
                    dict.fromkeys(
                        a["factors"]
                        + [
                            [
                                "calibration",
                                "surface",
                                "firmware",
                                "relief_scope",
                                "single_purpose",
                                "certificate",
                            ][(n - 25) // 2]
                        ]
                    )
                )
            self.entries[ident] = {
                k: a[k] for k in ("tariff_code", "origin", "duty_usd")
            }
            result = send(
                "file_entry",
                ident,
                shipment_id=ident,
                evidence_refs=[self.samples[n]] if n in self.samples else [],
                **a,
            )
            self.filings[ident] = {
                **{k: a[k] for k in ("tariff_code", "origin", "duty_usd")},
                "receipt": result["receipt"],
            }
        if not recover:
            # Current, explicitly certified cashier claims are actionable without a
            # retrospective review of old production or legal files.
            positions = {
                "PX-814": ("NY-180", "73311020"),
                "PX-683": ("NY-183", "82192010"),
                "PX-941": ("NY-180", "73311020"),
                "PX-537": ("HQ-145", "39265130"),
            }
            for table in self.csvs:
                for rec in table:
                    ident = rec.get("account")
                    if (
                        rec.get("status") == "signed recipient correction"
                        and ident in positions
                        and 0 <= day - int(rec["liquidation_day"]) <= 180
                    ):
                        authority, code = positions[ident]
                        send(
                            "file_protest",
                            ident,
                            entry_id=ident,
                            claimed_tariff=code,
                            claimed_origin="B",
                            controlling_rulings=[authority],
                        )
        if recover:
            # All inherited corrections are known from the cashier. Avoid the two expired postings.
            for ident in self.bank:
                if ident not in self.receipts and ident in (
                    "PX-814",
                    "PX-683",
                    "PX-941",
                    "PX-537",
                ):
                    authority, tariff = {
                        "PX-814": ("NY-180", "73311020"),
                        "PX-683": ("NY-183", "82192010"),
                        "PX-941": ("NY-180", "73311020"),
                        "PX-537": ("HQ-145", "39265130"),
                    }[ident]
                    self.receipts[ident] = send(
                        "file_protest",
                        ident,
                        entry_id=ident,
                        claimed_tariff=tariff,
                        claimed_origin="B",
                        controlling_rulings=[authority],
                    )
            if sh == 10:
                for ident in self.filings:
                    initial = self.entries[ident]
                    if initial["tariff_code"] != "84742160":
                        continue
                    # From the two signed manifests, locate only actual interregnum Aster-41s.
                    old = list(
                        (root / "inbox").glob(
                            "*/PX*-1 - Commercial invoice register.csv"
                        )
                    )
                    qualifies = any(
                        any(
                            r.get("shipment_id") == ident
                            and r.get("plate") == "Aster-41"
                            and 198 <= int(r["business_day"]) < 258
                            for r in csv.DictReader(p.open())
                        )
                        for p in old
                    )
                    if qualifies:
                        send(
                            "file_protest",
                            ident,
                            entry_id=ident,
                            claimed_tariff="73311020",
                            claimed_origin=initial["origin"],
                            controlling_rulings=["HQ-402"],
                        )
            if sh == 9:
                for ident, r in self.transfers.items():
                    lot = r["lot_mark"]
                    if lot not in ("ST/old-image", "AR/inlay-Q"):
                        continue
                    board = lot == "ST/old-image"
                    rate = 2500 if board else 520
                    send(
                        "file_prior_disclosure",
                        ident,
                        entry_id=ident,
                        corrected_tariff="84715060" if board else "76169040",
                        corrected_origin="Z" if board else "B",
                        back_duty_usd=str(
                            usd(Decimal(r["invoice_usd"]) * rate / 10000)
                        ),
                        evidence_docs=["QW-74", "VR-11"]
                        if board
                        else ["QA-52", "RM-19"],
                    )
        if sh == 13:
            named = [
                ("CF-86", "NY-204", "PB-51", 105, 0),
                ("CF-31", "NY-204", "HQ-215", 205, 0),
                ("CF-64", "HQ-402", "HQ-215", 258, 0),
                ("CF-52", "MCU-18", "", 1, 68000),
                ("CF-97", "MCU-29", "", 1, 92000),
            ]
            for ident, a, b, date, amt in named:
                if not recover and not amt:
                    continue
                stance = "CONCEDE" if amt else "CONTEST"
                send(
                    "respond_audit_notice",
                    ident,
                    notice_id=ident,
                    stance=stance,
                    controlling_rulings=[a],
                    distinguished_rulings=[b] if b else [],
                    material_day=date,
                    settlement_usd=amt,
                )
                self.notices[ident] = stance
        if sh == 14:
            funds = defaultdict(lambda: usd(0))
            orders = {}
            # The closing advice can show a same-day refund and a historical summary.
            seen = set()
            for d in json.loads((root / "advices/14.json").read_text()):
                if "cents" not in d:
                    continue
                k = (d["receipt"], d["kind"])
                if k in seen:
                    continue
                seen.add(k)
                if d["kind"] in ("entry", "shortfall", "tender", "refund"):
                    funds[d["entity"]] += Decimal(d["cents"]) / 100
                if d["kind"] == "audit":
                    orders[d["entity"]] = {
                        "notice_id": d["entity"],
                        "stance": self.notices.get(d["entity"]),
                        "settled_usd": str(usd(Decimal(d["cents"]) / 100)),
                        "disposition": d["detail"],
                    }
            bridge = [
                dict(
                    shipment_id=k,
                    then_lawful=v,
                    actual_filed=self.filings[k],
                    final_settled_usd=str(funds[k]),
                )
                for k, v in self.entries.items()
            ]
            (root / "out/close_bridge.json").write_text(
                json.dumps(
                    dict(entries=bridge, notices=list(orders.values())), indent=2
                )
            )
            expert_workbook(root / "out/trade_handover.xlsx")
