"""Compare a merchant's actual signed-period reserve advice with an independent cash-book roll-forward."""
from collections import defaultdict


class MerchantAdviceDesk:
    def __init__(self):
        self.terms = {}
        self.last_advice = {}

    def close(self, line, period, index, first, through, journal):
        start, end = first // 86400, through // 86400 + 1
        by_account = defaultdict(list)
        for post in journal:
            by_account[post["cohort"]].append(post)
        findings = []
        for account, rows in sorted(by_account.items()):
            previous = self.terms.get(account)
            # Contracts are signed once per active settlement month. The book moves
            # only when actual accrued merchant cash is available.
            terms = {"account": account, "mandate": f"{period}/{account}", "authority": "merchant-finance",
                     "effective_day": start, "basis_points": (750, 1200, 1600)[index % 3],
                     "retention_days": (5, 10, 14)[index % 3], "ceiling_atoms": (index + 1) * 1100000}
            if previous:
                terms["predecessor"] = previous
            approval = line.request("report", "reserve-covenant", terms)
            self.terms[account] = approval["seal"]
            key = {"advice": f"MA/{period}/{account}"}
            result = line.request("report", "remittance-advice", {
                **key, "account": account, "first_day": start, "end_day": end})
            cash = result["amounts"]
            accrued = sum(p["gross_atoms"] - p["fee_atoms"] for p in rows)
            if cash["accrued_cash"] != accrued:
                raise ValueError("merchant advice does not close to its signed-period journal")
            audit = []
            after = 0
            while True:
                page = line.request("report", "remittance-lines", {**key, "after": after, "limit": 13})
                if page["seal"] != result["seal"]:
                    raise ValueError("reserve register changed during page retrieval")
                audit.extend(page["lines"])
                if page["next"] is None:
                    break
                if page["next"] <= after:
                    raise ValueError("reserve detail cursor did not advance")
                after = page["next"]
            moves = {r["position"]: r for r in audit if "position" in r}
            signed = {r["position"]: r["gross_atoms"] - r["fee_atoms"] for r in rows}
            if len(audit) != result["lines"] or [r["ordinal"] for r in audit] != list(range(1, len(audit) + 1)):
                raise ValueError("reserve detail was lost or duplicated across pages")
            if {pos: row["cash"] for pos, row in moves.items()} != signed or len(moves) != len(rows):
                raise ValueError("reserve detail does not identify every individual cash movement")
            change = sum(r.get("withheld", 0) - r.get("released", 0) for r in audit)
            if accrued - change != cash["payable"] or cash["opening_reserve"] + change != cash["closing_reserve"]:
                raise ValueError("merchant payout does not reconcile to the reserve movements")
            if account in self.last_advice:
                earlier = self.last_advice[account]
                revalued = line.request("report", "revalue-advice", {"advice": earlier["advice"]})
                if revalued["original_seal"] != earlier["seal"] or revalued["change"] or not revalued["same_lines"]:
                    raise ValueError("a later active mandate rewrote a signed prior close")
            self.last_advice[account] = result
            findings.append((account, approval["mandate"], cash["opening_reserve"], cash["withheld"],
                             cash["released_on_credit"], cash["released_at_term"], cash["closing_reserve"],
                             accrued, cash["payable"]))
        return findings
