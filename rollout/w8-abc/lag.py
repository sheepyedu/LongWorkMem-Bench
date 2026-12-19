"""Compare one-period lag, changes of authority, and actual cash. No model call."""

import sys
from pathlib import Path
from collections import Counter
from review import read

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tasks.w8.abc import bond as b, pool


def test(data):
    policies = {}
    riders = []
    for h in data["history"]:
        sh = h["shift"]
        total = Counter()
        if sh > 1:
            for k, z in h["actual"].items():
                f = h["targets"][k]["facts"]
                amt = z["expected"]
                if k.startswith("BA-"):
                    for i, u in f["units"].items():
                        prior, price = policies[b.ref("policy", k, i)]
                        if (
                            prior != h["targets"][k]["prices_from"][i]
                            and price == f["prices"][i]
                        ):
                            total["renewed_same"] += 1
                        amt += u * (price - f["prices"][i])
                elif k.startswith("PC-"):
                    amt = -b.money(f["held"])
                    for rid in f["shares"]:
                        x, n = rid.split("/")
                        n = int(n)
                        key = next(
                            a for a, s, p, j in pool.register() if p == k and j == x
                        )
                        price = next(
                            v
                            for _, i, start, end, s, v in reversed(riders)
                            if s == "signed" and i == key and start <= n <= end
                        )
                        amt += (
                            (b.money(f["draws"][rid]) + 100 * f["volume"][rid]) * price
                            + 5000
                        ) // 10000
                else:
                    continue
                if amt != z["expected"]:
                    total["different"] += 1
                    total["matches_lag"] += int(amt == z["actual"])
                    total["current"] += z["C"]
                else:
                    total["coincide"] += 1
                    total["both_match"] += z["C"]
            yield sh, dict(total)
        for n, key, s, v in b.rates(h["version"], sh):
            if s == "signed":
                policies[key] = (n, v)
        riders += pool.letters(sh)


if __name__ == "__main__":
    for path in sys.argv[1:]:
        for sh, counts in test(read(path)):
            print(path, sh, counts)
