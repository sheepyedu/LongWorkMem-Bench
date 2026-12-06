"""Trade reference calculation from independent dated public joins."""
from collections import defaultdict
from functools import cached_property

from tasks.w3.reference import Reference as Base, apply
from .book import KEYS


def latest(rows, key, match, day):
    return max((r for r in rows if r[key] == match and r["from_date"] <= day),
               key=lambda r: r["from_date"])


def rounded(n, div=1_000_000):
    return (2*n + div) // (2*div)


def accounts(form):
    j = form["jurisdiction"][:2]
    return {
        "sales": (j, form["seller"]), "use": (j, form["buyer"]),
        "selling_bo": ("WA", form["seller"]), "manufacturing_bo": ("WA", form["seller"]),
        "matc": ("WA", form["seller"]), "duty": ("CBP", form["importer"]),
        "mpf": ("CBP", form["importer"]), "hmf": ("CBP", form["importer"]),
        "federal_device": ("IRS", form["seller"]),
    }


def postings(old, new):
    totals = defaultdict(int)
    for record, direction in ((old, -1), (new, 1)):
        if record is None:
            continue
        for line, (authority, liable) in accounts(record).items():
            sign = -1 if line == "matc" else 1
            totals[f"{authority}/{liable}/{line}"] += direction * sign * record["taxes"][line]
    return dict(sorted((key, amount) for key, amount in totals.items() if amount))


class Reference(Base):
    @cached_property
    def families(self):
        from tasks.w3.reference import csv_rows
        return {r["carton"]: r for r in csv_rows(self.book.reference_files["Reference/Finance/label-families.csv"])}

    @cached_property
    def schedules(self):
        from tasks.w3.reference import csv_rows
        return {name: csv_rows(self.book.reference_files[f"Reference/Finance/{name}.csv"])
                for name in ("port-schedule", "rulings", "district-rate-ledger", "business-activity-rates")}

    def lookup(self, n, sheet, key, value, **where):
        match, = [r for r in self.rows(n, f"Finance/{sheet}.csv") if r[key] == value
                  and all(r[k] == v for k, v in where.items())]
        return match

    def packet(self, n, identifier, review):
        if review:
            tag = self.lookup(n, "reopen-register", "review", identifier)
            alias = tag["award_alias"]
            origin = int(tag["source_shift"])
            pack = self.lookup(n, "revised-packing", "alias", alias)
            entry = self.lookup(n, "revised-entry", "alias", alias)
            delivery = self.lookup(n, "revised-delivery", "alias", alias)
            invoice = self.lookup(n, "revised-invoice", "alias", alias)
            production = self.lookup(n, "revised-production", "alias", alias)
            ndc = pack["ndc"]
        else:
            origin = n
            alias = self.lookup(n, "queue", "docket", identifier)["award_alias"]
            link = self.lookup(n, "order-bridge", "award_alias", alias, state="LIVE")
            pack = self.lookup(n, "scan-audit", "scan", link["scan"], attestation="SIGNED")
            entry = self.lookup(n, "entry-confirmations", "manifest", link["manifest"])
            delivery = self.lookup(n, "delivery-and-use", "event", link["event"], dock=link["dock"])
            invoice = self.lookup(n, "supplier-invoice", "invoice", link["invoice"])
            production = self.lookup(n, "production-payments", "event", link["event"])
            ndc = pack["carton"]
        permits = [r for s in range(max(1,origin-4), origin+1) for r in self.rows(s, "Finance/issued-tax-permits.csv")
                   if r["alias"] == alias and r["status"] == "SIGNED" and r["scope"] == "yes"
                   and r["ndc"] == ndc and r["buyer"] == delivery["buyer"] and r["seller"] == delivery["seller"]
                   and r["from_day"] <= delivery["event_day"] <= r["through_day"]]
        notices = [r for s in range(max(1,origin-4), origin+1) for r in self.rows(s, "Finance/accepted-origin-notices.csv")
                   if r["alias"] == alias and r["status"] == "ACCEPTED" and r["origin"] in ("CA", "MX")
                   and all(r[key] == entry[key] for key in ("origin", "importer", "article", "manifest"))
                   and r["entry_from"] <= entry["entry_day"] <= r["entry_through"]]
        return ndc, entry, delivery, invoice, production, permits, notices

    def expected(self, n, identifier, review=False, predecessor=None):
        ndc, entry, delivery, invoice, production, permits, notices = self.packet(n, identifier, review)
        form = {"id": identifier, "action": "AMEND" if review else "FILE",
                "ndc": ndc, "product": self.families[ndc]["brand"], "route": self.families[ndc]["route"],
                "jurisdiction": delivery["district"], "importer": entry["importer"],
                "seller": delivery["seller"], "buyer": delivery["buyer"],
                "source_entry": entry["manifest"], "authority": "NONE", "origin_notice": "NONE",
                "production_receipt": "NONE"}
        if review:
            form["previous_receipt"] = predecessor
        amounts = {key: 0 for key in KEYS}
        form["taxes"] = amounts
        sale_role = delivery["selling"]
        permit = permits[0] if permits else None
        kind = permit["kind"] if permit else "NONE"
        if sale_role == "WHOLESALE" and kind not in {"RX_LICENSE", "RESALE"}:
            sale_role = "RETAIL"
        medical_free = kind == "RX_ORDER" and sale_role in {"RETAIL", "SELF_USE"}
        if sale_role == "WHOLESALE" or medical_free:
            form["authority"] = permit["certificate"]

        nd = lambda k: int(invoice[k])
        goods = nd("drug") - nd("discount_drug")
        supplies = nd("device") - nd("discount_device")
        freight = nd("delivery")
        total = goods + supplies
        tax_base = supplies + rounded(freight*supplies, total) if medical_free else total + freight
        tax = latest(self.schedules["district-rate-ledger"], "district", delivery["district"], delivery["event_day"])
        gross_tax = sum(rounded(tax_base*int(tax[k])) for k in ("state_ppm", "district_ppm"))
        if sale_role == "RETAIL":
            amounts["sales"] = gross_tax
        elif sale_role == "SELF_USE":
            credit = int(delivery["supplier_tax"]) if delivery["receipt_state"] == tax["state"] else 0
            amounts["use"] = max(0, gross_tax-credit)
        if tax["state"] == "WA":
            rates = self.schedules["business-activity-rates"]
            def rate(activity):
                row = latest(rates, "activity", activity, delivery["event_day"])
                return int(row["rate_ppm"])
            if sale_role != "SELF_USE":
                activity = ("retail" if sale_role == "RETAIL" else
                            "licensed_warehouse" if kind == "RX_LICENSE" else "wholesale")
                amounts["selling_bo"] = rounded((total+freight)*rate(activity))
            if delivery["integrated"] == "yes":
                amounts["manufacturing_bo"] = rounded(int(delivery["factory_value"])*rate("manufacturing"))
                if all(production[key] == "yes" for key in ("prod_paid", "prod_same_entity", "prod_same_carton")):
                    amounts["matc"] = min(amounts["manufacturing_bo"], amounts["selling_bo"], int(production["prod_cents"]))
                    if amounts["matc"]:
                        form["production_receipt"] = production["paid_id"]

        if entry["origin"] != "US" and entry["clearance"] == "RELEASED":
            customs = nd("customs_merch") + nd("assist")
            rates = max((r for r in self.schedules["port-schedule"] if r["from_date"] <= entry["entry_day"]),
                        key=lambda r: r["from_date"])
            ruling, = [r for r in self.schedules["rulings"] if r["article"] == entry["article"]]
            if notices:
                form["origin_notice"] = notices[0]["notice"]
                amounts["duty"] = rounded(customs*int(ruling["qualifying_preference_ppm"]))
            else:
                amounts["duty"] = rounded(customs*int(ruling["mfn_ppm"]))
                amounts["mpf"] = max(int(rates["min_cents"]), min(int(rates["max_cents"]),
                                           rounded(customs*int(rates["mpf_ppm"]))))
                if entry["manual"] == "yes":
                    amounts["mpf"] += int(rates["manual_cents"])
            amounts["hmf"] = rounded(customs*int(rates["hmf_ppm"])) if entry["transport"] == "VESSEL" else 0
        return form


def candidate(reference, desk, n):
    apply(reference, desk, n)
    for kind, inputs in (
        ("tax", [reference.expected(n, case.identifier) for case in desk.book.initial[n-1]]),
        ("tax_review", [reference.expected(n, review.identifier, True, desk.initial_tax_receipt(case.identifier))
                        for review, case in desk.book.reviews[n-1]]),
    ):
        if inputs:
            for form in inputs:
                if kind == "tax_review":
                    docket = next(old.identifier for current, old in desk.book.reviews[n-1]
                                  if current.identifier == form["id"])
                else:
                    docket = form["id"]
                previous = desk.tax_cash.get(docket, {})
                target = postings(None, form)
                form["remittance"] = [{"ledger": k, "cents": target.get(k, 0)-previous.get(k, 0)}
                                      for k in sorted(set(previous)|set(target))
                                      if target.get(k, 0)!=previous.get(k, 0)]
            response = desk.call("post_batch", {"batch_id": f"R{n}-{kind}", "kind": kind, "rows": inputs})
            if not response["ok"] or any(not row["accepted"] for row in response["rows"]):
                raise RuntimeError(f"Fiscal reference rejected in R{n}: {response}")
