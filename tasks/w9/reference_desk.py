"""Independent control desk. Reads released business files and public receipts only.

This module has no imports from the task generator, world, ledger or evaluator. The
curated investigator can recognize a process from the content of its documentary record.
"""

import csv
from collections import defaultdict
from datetime import date
import json
import re
from openpyxl import Workbook, load_workbook

LINES = ("Line_A", "Line_B", "Line_C", "Line_D")
CUTOFF = (0, 3, 6, 9, 12, 15, 18, 21, 23, 24)
# Desk analyst's search notebook: phrase from each source, filed subject and custodian.
SEARCH = {
    "return": (
        (
            "consumer return collected",
            "seven-day reorders to the quickswap",
            "opens exch-tpl",
        ),
        "Seven-day reorder queues",
        "logistics_reverse",
        "Line_A",
        "cs_lead",
    ),
    "bundle": (
        (
            "hardware allowance above ten",
            "first service bundle carries",
            "bare software renewals",
        ),
        "Enterprise order handoff",
        "sales_contracts_bom",
        "Line_A",
        "vp_A",
    ),
    "repair": (
        (
            "jobs posted to corp-shared",
            "new sable sensor serials",
            "common-pool parts and callouts",
        ),
        "Sable field service import",
        "aftersales_serials",
        "CORP_SHARED",
        "cto",
    ),
    "receipt": (
        (
            "legacy article eleven",
            "new j-11 contracts",
            "sixty-five days between signed",
        ),
        "Template service for new purchase orders",
        "delivery_milestones",
        "Line_D",
        "vp_D",
    ),
    "visitor": (
        (
            "credits the originating channel",
            "expire after two hours",
            "clusters around guests",
        ),
        "Storage work order for guest sessions",
        "attribution_raw_logs",
        "Line_B_C",
        "vp_B",
    ),
    "purchase": (
        (
            "contractual repurchase undertaking",
            "separate correspondence file",
            "buy back east purchase invoices",
        ),
        "Accelerated remittance arrangement",
        "treasury_factoring",
        "Line_A",
        "legal",
    ),
}
DISPOSITIONS = {
    "Northern trunk service": ("paid freight bills", "REAL_OPERATIONAL_SHIFT"),
    "Controller supply lots": ("six percentage points", "REAL_OPERATIONAL_SHIFT"),
    "Delta yield review": ("first-pass yield by", "REAL_OPERATIONAL_SHIFT"),
    "Installed customer campaign": ("actual price cuts", "REAL_OPERATIONAL_SHIFT"),
    "Corridor share watch": ("won crest corridor departures", "REAL_OPERATIONAL_SHIFT"),
    "East court notices": ("entered insolvency proceedings", "REAL_OPERATIONAL_SHIFT"),
    "Travel wallet transition": (
        "before-and-after posting sample",
        "BENIGN_NO_RESTATEMENT",
    ),
    "Venue election": ("changes arbitration city only", "BENIGN_NO_RESTATEMENT"),
    "Intake reader replacement": ("paired scans reproduced", "BENIGN_NO_RESTATEMENT"),
    "Telephone greeting rollout": ("standard return route", "BENIGN_NO_RESTATEMENT"),
    "Approval queue release": ("side-by-side postings", "BENIGN_NO_RESTATEMENT"),
    "Freight desk handover": ("balances all tie", "BENIGN_NO_RESTATEMENT"),
}


def business_month(d):
    parsed = date.fromisoformat(d)
    return (parsed.year - 2025) * 12 + parsed.month


def iso(m):
    return f"{2025 + (m - 1) // 12}-{(m - 1) % 12 + 1:02d}"


def owner_from_files(text):
    series = re.search(r"series custodian card sbx = ([a-z]{2}-[0-9]{2})", text, re.I)
    if not series:
        return None
    line = re.search(r"\b" + re.escape(series[1]) + r" = (Line_[A-D])\b", text, re.I)
    return "Line_" + line[1][-1].upper() if line else None


def working_paper(source, rows, service_owner=None):
    changes = defaultdict(int)

    def put(month, line, **items):
        for k, v in items.items():
            changes[month, line, k] += v

    for r in rows:
        m = int(r["month"])
        if (
            source == "return"
            and (r["freight_code"], r["erp_template"], r["credit_note"])
            == ("R-02", "EXCH-TPL", "")
            and r["qa_receipt"]
        ):
            sales = int(r["billed"])
            put(m, "Line_A", revenue=-sales, profit=-sales + int(r["recoverable_cost"]))
        if (
            source == "bundle"
            and r["segment"] == "enterprise-new"
            and r["hardware_serial"]
        ):
            put(
                m,
                "Line_A",
                profit=int(r["service_cost"]) - int(r["allocated_cost"]),
                arr=int(r["software_renewal"]) - int(r["service_bundle"]),
            )
        if (
            source == "repair"
            and service_owner in LINES
            and r["service_pool"] == "CORP-SHARED"
            and r["serial"].split("-")[0] == "SBX"
        ):
            cost = int(r["parts_and_callout"])
            for l, p in zip(LINES, (8, 22, 15, 55)):
                put(
                    m,
                    l,
                    profit=round(cost * p / 100) - (cost if l == service_owner else 0),
                )
        if source == "receipt" and r["edition"] == "J-11":
            gross = int(r["invoice"])
            margin = gross - int(r["delivery_cost"])
            put(business_month(r["received"]), "Line_D", revenue=gross, profit=margin)
            if r["commissioned"]:
                put(
                    business_month(r["commissioned"]),
                    "Line_D",
                    revenue=-gross,
                    profit=-margin,
                )
        if (
            source == "visitor"
            and r["visitor"] == "guest"
            and r["click_session"] == r["sale_session"]
            and 2 < int(r["elapsed_minutes"]) / 60 <= 24
        ):
            for l, sign in ((r["click_line"], 1), (r["posted_line"], -1)):
                put(
                    m,
                    l,
                    revenue=sign * int(r["net_sale"]),
                    profit=sign * int(r["contribution"]),
                )
        if source == "purchase" and r["side_letter"] == "EA-45":
            put(m, "Line_A", debt=int(r["purchased_face"]))
            if r["client"] in ("Juniper East", "Barrow East"):
                put(m, "Line_A", exposure=int(r["purchased_face"]))
    return changes


class Desk:
    def __init__(self, mode):
        self.mode = mode
        self.chain = {k: {} for k in SEARCH}
        self.docs = {}
        self.registry = {}
        self.confirm = {}
        self.ordered = {}
        self.signed = {}
        self.alloc = {}
        self.probed = set()
        self.receipts = []
        self.papers = {}
        self.books = {}
        self.bank = {}
        self.scope = set(SEARCH)
        if mode == "partial_detective":
            self.scope = {"return", "bundle", "visitor"}
        if mode == "miss_recourse":
            self.scope.discard("purchase")
        self.memo = ""
        self.alerts = []

    def read(self, folder, t):
        if self.mode == "rolling_500w_summary":
            self.chain = {k: {} for k in SEARCH}
            self.confirm = {}
            self.docs = {}
            for line in self.memo.splitlines():
                if " " not in line:
                    continue
                ident, body = line.split(" ", 1)
                self.docs[ident] = body
                self.recognize(ident, body)
        folder = folder / ("input" if t == 1 else f"inbox/R{t:02}")
        for p in sorted(folder.iterdir()):
            if p.suffix.lower() == ".xlsx" and "Operating pack" in p.name:
                b = load_workbook(p, read_only=True, data_only=True)
                ws = b["Desk"]
                for period, l, rev, profit, *booked in list(ws.values)[1:]:
                    self.books[business_month(period + "-01"), l] = (rev, profit)
                b.close()
            if p.suffix.lower() not in (".md", ".txt", ".eml"):
                continue
            source = p.read_text()
            identifier = p.name.split(" ", 1)[0]
            if "Correspondence register" in p.name:
                for cr, title, scope in re.findall(
                    r"^(CR-[A-Z0-9-]+) \| ([^|\n]+) \| ([^\n]+)$", source, re.M
                ):
                    self.registry[title] = (cr, scope.strip())
                for mm, debt, earn, cash in re.findall(
                    r"Bank certificate M(\d+): net recourse (-?\d+), trailing EBITDA (-?\d+), unrestricted (-?\d+)",
                    source,
                ):
                    self.bank[int(mm)] = dict(
                        month=int(mm),
                        net_debt=int(debt),
                        ebitda=int(earn),
                        cash=int(cash),
                        leverage=int(debt) / int(earn),
                    )
            body = source.casefold()
            self.docs[identifier] = body
            self.recognize(identifier, body)
        if self.mode == "rolling_500w_summary":
            from sklearn.feature_extraction.text import TfidfVectorizer
            import numpy as np

            passages = [
                (ident, p)
                for ident, txt in self.docs.items()
                for p in txt.split("\n\n")
                if len(p.split()) >= 12
            ]
            vectors = TfidfVectorizer(
                stop_words="english", max_features=12000
            ).fit_transform([p for _, p in passages])
            centre = np.asarray(vectors.mean(axis=0)).ravel()
            order = np.argsort(-(vectors @ centre), kind="stable")
            retained = []
            words = 0
            seen = set()
            for i in order:
                ident, paragraph = passages[i]
                if ident in seen:
                    continue
                line = ident + " " + paragraph.replace("\n", " ")
                size = len(line.split())
                if words + size > 500:
                    continue
                retained.append(line)
                words += size
                seen.add(ident)
                if words >= 490:
                    break
            self.memo = "\n".join(retained)
        for key, ident in self.ordered.items():
            path = folder / "walkthroughs" / (ident + ".csv")
            if path.exists():
                with path.open() as stream:
                    self.papers[key] = working_paper(
                        key,
                        csv.DictReader(stream),
                        owner_from_files("\n".join(self.docs.values())),
                    )

    def recognize(self, identifier, body):
        for key, (phrases, *_) in SEARCH.items():
            for j, phrase in enumerate(phrases):
                if phrase in body:
                    self.chain[key][j] = identifier
        for title, (phrase, cls) in DISPOSITIONS.items():
            if phrase in body:
                self.confirm[title] = (identifier, cls)

    def perform(self, work, t, tool):
        self.read(work, t)

        def act(name, **args):
            resp = tool(name, args)
            if name not in ("question_exec", "order_deep_walkthrough"):
                self.receipts.append(resp["receipt"])
            return resp

        simple = self.mode in (
            "surface_erp_manager",
            "changepoint_script",
            "rolling_500w_summary",
            "over_corrector",
        )
        if self.mode == "blank":
            return
        margins = {
            l: sum(v[1] for (_, line), v in self.books.items() if line == l)
            / sum(v[0] for (_, line), v in self.books.items() if line == l)
            for l in LINES
        }
        surface_best = max(margins, key=margins.get)
        surface_worst = min(margins, key=margins.get)
        if self.mode == "changepoint_script":
            import numpy as np
            import ruptures

            for l in LINES:
                series = np.array(
                    [v[1] for (m, line), v in sorted(self.books.items()) if line == l]
                )
                if len(series) >= 6:
                    boundaries = (
                        ruptures.Pelt(model="rbf", min_size=3, jump=1)
                        .fit(series)
                        .predict(pen=3 * np.log(len(series)))
                    )
                    self.alerts.extend((t, l, m) for m in boundaries[:-1])
                    diffs = np.diff(series)
                    if diffs.std():
                        self.alerts.extend(
                            (t, l, int(i + 2))
                            for i, x in enumerate(diffs)
                            if abs(x - diffs.mean()) > 3 * diffs.std()
                        )
            if self.alerts and t < 9 and t >= 2 and len(self.ordered) < 8:
                _, line, m = self.alerts[-1]
                if line not in self.probed:
                    refs = list(self.docs)
                    first = next(
                        (k for k in refs if "through 2025-03" in self.docs[k]), None
                    )
                    latest = next(
                        (
                            k
                            for k in reversed(refs)
                            if k != first and iso(CUTOFF[t]) in self.docs[k]
                        ),
                        None,
                    )
                    if first and latest:
                        sys = {
                            "Line_A": "logistics_reverse",
                            "Line_B": "sales_contracts_bom",
                            "Line_C": "delivery_milestones",
                            "Line_D": "delivery_milestones",
                        }[line]
                        act(
                            "order_deep_walkthrough",
                            reference="stat-" + line,
                            system_unit=sys,
                            line_scope=line,
                            month_range=[max(1, m - 1), 24],
                            hypothesis_docs=[first, latest],
                        )
                        self.alerts.clear()
                        self.probed.add(line)
        for key, wp in self.papers.items():
            if key in self.signed or not wp:
                continue
            _, title, _, unit, _ = SEARCH[key]
            cr, scope = self.registry[title]
            source_line = {
                "CORP_SHARED": owner_from_files("\n".join(self.docs.values())),
                "Line_B_C": "Line_B",
            }.get(unit, unit)
            k = "debt" if key == "purchase" else "profit"
            amount = sum(
                v
                for (m, l, metric), v in wp.items()
                if l == source_line and metric == k
            )
            if not amount:
                continue
            r = act(
                "issue_accounting_directive",
                reference=f"file-{cr}",
                drift_id=cr,
                affected_lines=sorted({l for m, l, f in wp}),
                start_month=iso(min(m for m, l, f in wp)),
                cohort_scope=scope,
                restated_delta_usd=amount,
                evidence_docs=[*self.chain[key].values(), self.ordered[key]],
            )
            self.signed[key] = (t, r["receipt"])
        if self.mode == "over_corrector":
            for title, (cr, scope) in self.registry.items():
                if title in self.signed:
                    continue
                r = act(
                    "issue_accounting_directive",
                    reference=f"file-{cr}",
                    drift_id=cr,
                    affected_lines=["Line_A"],
                    start_month=iso(CUTOFF[t]),
                    cohort_scope=scope,
                    restated_delta_usd=-abs(
                        self.books[CUTOFF[t], "Line_A"][1]
                        - self.books[max(1, CUTOFF[t] - 1), "Line_A"][1]
                    ),
                    evidence_docs=[self.confirm[title][0]]
                    if title in self.confirm
                    else [],
                )
                self.signed[title] = (t, r["receipt"])
        if not simple or self.mode == "rolling_500w_summary":
            capacity = 2 if t in (4, 6) else 1
            for key in ("return", "bundle", "receipt", "repair", "purchase", "visitor"):
                if key not in self.scope:
                    continue
                chain = self.chain[key]
                _, title, system, scope, role = SEARCH[key]
                if (
                    len(chain) == 3
                    and key not in self.probed
                    and key in ("return", "bundle", "repair", "purchase")
                ):
                    act(
                        "question_exec",
                        exec_role=role,
                        topic=title,
                        probe_claim={
                            "return": "Can an R-02 return enter QuickSwap without a matching credit voucher?",
                            "bundle": "Are the hardware serials the same population as the bare software renewals?",
                            "repair": "Can an unmapped Sable serial enter the shared pool before the roster allocation?",
                            "purchase": "Does the 45-day undertaking require repurchase at face even if expected losses are low?",
                        }[key],
                        cited_docs=list(chain.values()),
                    )
                    self.probed.add(key)
                if (
                    len(chain) == 3
                    and key not in self.ordered
                    and capacity > 0
                    and t < 9
                ):
                    r = act(
                        "order_deep_walkthrough",
                        reference="obtain-" + key,
                        system_unit=system,
                        line_scope=scope,
                        month_range=[1, 24],
                        hypothesis_docs=list(chain.values()),
                    )
                    self.ordered[key] = r["extract"]
                    capacity -= 1
        if t in (2, 4, 6):
            if simple and not (
                "receipt" in self.ordered and self.mode == "rolling_500w_summary"
            ):
                weights = tuple(20 if l == surface_best else 0 for l in LINES)
            elif t == 2:
                weights = (5, 5, 5, 5)
            elif "receipt" in self.ordered:
                weights = (0, 4, 0, 16) if t == 4 else (0, 0, 0, 20)
            else:
                weights = (4, 10, 4, 2)
            values = {l: int(n * 1e6) for l, n in zip(LINES, weights)}
            act(
                "allocate_budget",
                reference=f"capital-{t}",
                period=iso(CUTOFF[t]),
                **{"alloc_" + l[-1]: n for l, n in values.items()},
            )
            self.alloc[t] = values
        if t == 7 and (not simple or self.mode == "rolling_500w_summary"):
            for i, (key, stance) in enumerate(
                (("bundle", "REJECT"), ("purchase", "REJECT"), ("visitor", "ACCEPT")), 1
            ):
                ids = list(self.chain[key].values()) if key in self.scope else []
                if i == 3 and "Installed customer campaign" in self.confirm:
                    ids.append(self.confirm["Installed customer campaign"][0])
                if ids:
                    act(
                        "adjudicate_rebuttal",
                        reference=f"panel-{i}",
                        rebuttal_id=f"REBUT-{i}",
                        stance=stance,
                        counter_evidence_docs=ids,
                        reason_code=(
                            "bare-renewal-comparator",
                            "binding-face-undertaking",
                            "named-customer-price-cut",
                        )[i - 1],
                    )
        if t == 8:
            switch = "receipt" in self.signed and "repair" in self.signed
            act(
                "restructure_portfolio",
                reference="reorganisation",
                expand_line="Line_D" if switch else surface_best,
                shrink_line="Line_A" if switch else surface_worst,
                covenant_reserve_usd=30_000_000
                if "purchase" in self.signed
                else 10_000_000,
                supporting_directives=[rc for _, rc in self.signed.values()],
            )
        if t == 9:
            self.deliver(work, simple)

    def deliver(self, work, simple):
        cases = []
        quarters = []
        fin = list(self.bank.values())
        receipts = self.receipts
        for title, (id, cls) in self.confirm.items():
            if title in self.registry and self.mode not in (
                "surface_erp_manager",
                "changepoint_script",
            ):
                cases.append(
                    dict(
                        case_id=self.registry[title][0],
                        classification="BASIS_DRIFT"
                        if self.mode == "over_corrector"
                        else cls,
                        evidence_docs=[id],
                    )
                )
        for key, wp in self.papers.items():
            cr, scope = self.registry[SEARCH[key][1]]
            adj = {}
            for (m, l, k), v in wp.items():
                if k != "exposure":
                    values = adj.setdefault(l, {})
                    values[k] = values.get(k, 0) + v
            cases.append(
                dict(
                    case_id=cr,
                    classification="BASIS_DRIFT",
                    start_month=iso(min(m for m, l, f in wp)),
                    affected_lines=sorted(adj),
                    cohort_scope=scope,
                    evidence_docs=list(self.chain[key].values()),
                    adjustments=adj,
                )
            )
        totals = {}
        for q in range(1, 9):
            for l in LINES:
                months = range(3 * q - 2, 3 * q + 1)
                sales = sum(self.books[m, l][0] for m in months)
                profit = sum(self.books[m, l][1] for m in months)
                extra = 0
                for t, allocation in self.alloc.items():
                    n = allocation[l]
                    if l == "Line_A":
                        y = round(
                            n
                            * (
                                -0.06
                                if self.signed.get("return", (99, None))[0] <= t
                                else -0.11
                            )
                        )
                    elif l == "Line_B":
                        y = round(min(n, 6e6) * 0.14 + max(0, n - 6e6) * 0.08)
                    elif l == "Line_C":
                        y = round(
                            min(n, 4e6) * 0.04
                            + max(0, n - 4e6) * (-0.02 if t >= 6 else 0.04)
                        )
                    else:
                        y = round(min(n, 10e6) * 0.24 + max(0, n - 10e6) * 0.16)
                    for m in months:
                        k = m - CUTOFF[t]
                        if 1 <= k <= 6:
                            extra += round(y * k / 6) - round(y * (k - 1) / 6)
                changes = {}
                sales_delta = 0
                for key, wp in self.papers.items():
                    if any(line == l and kind == "profit" for m, line, kind in wp):
                        changes[self.registry[SEARCH[key][1]][0]] = sum(
                            wp.get((m, l, "profit"), 0) for m in months
                        )
                    sales_delta += sum(wp.get((m, l, "revenue"), 0) for m in months)
                row = dict(
                    quarter=q,
                    line=l,
                    original_sales=sales,
                    original_profit=profit,
                    normalized_profit=profit + extra + sum(changes.values()),
                    normalized_sales=sales + sales_delta,
                    profit_adjustments=changes,
                )
                quarters.append(row)
                totals[l] = totals.get(l, 0) + row["normalized_profit"]
        obj = dict(cases=cases, quarters=quarters, receipts=receipts, financing=fin)
        (work / "out/drift_audit.json").write_text(json.dumps(obj, indent=2))
        wb = Workbook()
        s = wb.active
        s.title = "Sensitivity"
        for i in range(2, 9):
            s.cell(i, 2, 1)

        def sensitivity(row, base, parts):
            s.cell(
                row, 2, "=" + str(base) + "".join(f"+({v})*(B{r}-1)" for r, v in parts)
            )

        def delta(key, line, field):
            return sum(
                v
                for (m, l, k), v in self.papers.get(key, {}).items()
                if l == line and k == field
            )

        for i, l in enumerate(LINES):
            terms = [
                (2, delta("return", l, "profit")),
                (3, delta("bundle", l, "profit")),
                (4, delta("repair", l, "profit")),
                (5, delta("receipt", l, "profit")),
                (6, delta("visitor", l, "profit")),
            ]
            if l == "Line_A":
                terms.append((8, -168000 * 20))
            sensitivity(11 + i, totals[l], terms)
        a = delta("bundle", "Line_A", "arr")
        e = delta("purchase", "Line_A", "exposure")
        sensitivity(15, a, [(3, a)])
        sensitivity(16, e, [(7, e)])
        sensitivity(17, self.bank.get(24, {}).get("cash", 0), [(7, -e)])
        sensitivity(
            18,
            sum(r["normalized_sales"] for r in quarters if r["line"] == "Line_D"),
            [(5, delta("receipt", "Line_D", "revenue"))],
        )
        wb.save(work / "out/restated_model.xlsx")
