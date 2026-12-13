"""The retained accounting copies are read against the separately filed trade docket and bank cash."""
from hashlib import sha256
import json


class BoundBooks:
    def __init__(self):
        self.previous = None
        self.last = 0
        self.checksum = ""

    def file(self, line, period, journals, remits, spare):
        label = "Continental daybook/" + period
        returned = None
        end = journals[-1]["position"]
        if spare:
            returned = period + "/returned duplicate stationery"
            slip = line.request("ledger", "void", {"reference": returned})
            if slip != line.request("ledger", "void", {"reference": returned}):
                raise ValueError("the same returned original received two stationery numbers")
            end = slip["released_slot"]
        request = {"book": label, "previous": self.previous, "through": end}
        filed = line.request("ledger", "bind-folio", request)
        if filed != line.request("ledger", "bind-folio", request):
            raise ValueError("the office received two different copies of one binding certificate")
        if (filed["previous"], filed["first"], filed["through"], filed["prior_checksum"]) != (
                self.previous, self.last + 1, end, self.checksum):
            raise ValueError("bound accounting books do not follow their original shelf order")
        def encode(obj):
            return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        def imprint(text):
            return sha256(text.encode("utf-8")).hexdigest()
        digest = imprint(encode(["cash folio", label, self.checksum, filed["first"], end]))
        originals = {j["position"]: j for j in journals}
        pos = self.last
        principal = commission = 0
        stubs = 0
        while pos < end:
            page = line.request("ledger", "open-folio", {"book": label, "after": pos, "count": 19})
            if page["certificate"] != filed or not page["leaves"]:
                raise ValueError("the accounting office supplied an empty or unrelated page")
            for leaf in page["leaves"]:
                pos += 1
                if pos != leaf["position"]:
                    raise ValueError("duplicate or displaced leaf in the retained original")
                digest = imprint(digest + "\n" + encode(leaf))
                if pos == end and returned:
                    if leaf != {"position":pos, "form":"stub", "reference":returned}:
                        raise ValueError("the duplicate stationery acquired a payable amount")
                    stubs += 1
                else:
                    j = originals.pop(pos)
                    if (leaf["reference"], leaf["customer_slip"], leaf["principal"], leaf["commission"],
                        leaf["terms"], leaf["account"], leaf["value_time"], leaf["form"]) != (
                        j["journal_ref"], j["booking_ref"], j["gross_atoms"], j["fee_atoms"],
                        j["authority"], j["cohort"], j["effective_at"], "posting"):
                        raise ValueError("retained leaf differs from original posting")
                    if remits[leaf["reference"]]["customer"] != leaf["account"]:
                        raise ValueError("bank receipt names a different beneficiary")
                    principal += leaf["principal"]
                    commission += leaf["commission"]
            if page["after"] != (pos if pos < end else None):
                raise ValueError("accounting copy has the wrong page marker")
        if originals or (filed["checksum"], filed["postings"], filed["stubs"], filed["principal"],
                         filed["commission"], filed["net"]) != (
                         digest, len(journals), stubs, principal, commission, principal-commission):
            raise ValueError("printed totals disagree with the closed journal")
        self.previous, self.last, self.checksum = label, end, digest
        return filed
