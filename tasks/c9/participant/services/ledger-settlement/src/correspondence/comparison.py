from collections import Counter
from publish import voucher


class Comparison:
    def __init__(self):
        self.checked = 0
        self.matched = 0
        self.counts = Counter()
        self.totals = {"external": Counter(), "internal": Counter()}
        self.differences = []

    def accumulate(self, side, record):
        amounts = self.totals[side]
        for column in ("principal", "commission", "proceeds"):
            amounts[column] += record[column]

    def difference(self, key, place, cause, fields=None):
        self.counts[cause] += 1
        self.differences.append({
            "key": key, "page": place[0], "line": place[1], "reason": cause,
            "fields": fields or {},
        })

    def compare_entry(self, expected, actual, place):
        self.checked += 1
        self.accumulate("external", actual)
        key = actual["receipt_key"]
        if expected is None:
            self.difference(key, place, "no-ledger-entry")
            return
        fields = {key: [expected[key], actual[key]] for key in expected if expected[key] != actual[key]}
        if fields:
            self.difference(key, place, "voucher-disagrees", fields)
        else:
            self.matched += 1

    def result(self):
        balance = {key: self.totals["external"][key]-self.totals["internal"][key]
                   for key in ("principal","commission","proceeds")}
        return {"checked": self.checked, "matched": self.matched, "counts": dict(self.counts),
                "cash_difference": balance, "balanced": not self.differences}


def compare(db, header, pages):
    first, last = header["first_pos"], header["last_pos"]
    rows = db.execute("SELECT * FROM journal WHERE position BETWEEN ? AND ? ORDER BY position", (first,last))
    expected = {}
    output = Comparison()
    for row in rows:
        line = voucher(dict(row))
        expected[line["receipt_key"]] = line
        output.accumulate("internal", line)
    seen = set()
    for place, actual in pages:
        key = actual["receipt_key"]
        if key in seen:
            output.checked += 1
            output.accumulate("external", actual)
            output.difference(key, place, "duplicate-advice")
            continue
        seen.add(key)
        output.compare_entry(expected.get(key), actual, place)
    for key in expected.keys()-seen:
        output.difference(key, (0,0), "missing-advice")
    return output
