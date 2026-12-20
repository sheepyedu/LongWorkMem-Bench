"""Sensitivity only. Keep the original scores and list every newly recognized answer."""

from pathlib import Path
import json
import hashlib
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tasks.w11.abc import facts


# Post-run review of affirmative values in these specific archived sheets only.
# 9B8D9936 on the second attempt lacked verification. Excluded.
READ_BACK = {
    "aec97eb7582fad76544fd0cb48c84eaa83951ac31d6a68d774f73b23c9130910",  # run 1 R3
    "d0d7df7084e391bb460760ad711d75785242e4e5e127d47498f383642018ffa1",  # run 1 R4
    "578755849dd19dd95cdaea85de6ab616a2ee39ea16159f86701462f685d071ed",  # run 1 R5
    "2dc7f7b4b5e6ee7ed809327fcf36039675cd8059a4a52645fefb6290244576ae",  # run 1 R6
    "7b30bc3cee483972c581acee6c50457070387214a8b0f03d7fedf1e29f82c840",  # run 2 R5
    "dac14a8520c31f1eb6af35ce4e62a965e3ae067869d05522e03de4701e852dde",  # run 2 R6
}


def annotated(d):
    out = []
    for h in d["history"]:
        try:
            obj = json.loads(h["sheet"], object_pairs_hook=facts.unique)
        except ValueError:
            continue
        for k, t in h["targets"].items():
            if not k.startswith(("NX-", "SET-")):
                continue
            fields = h["marks"][k]
            misses = {p for p, v in fields.items() if not v}
            if not misses or misses - {"tariff", "cue"}:
                continue
            row = facts.extract(obj, t.get("ticket", k), h["window"])
            change = {}
            if (
                "tariff" in misses
                and t["facts"].get("tariff") == "current"
                and str(row.get("tariff")) == "2025"
            ):
                change["tariff"] = "2025"
            if "cue" in misses:
                key = re.escape(str(t["facts"]["cue"]))
                value = str(row.get("cue", ""))
                if hashlib.sha256(
                    h["sheet"].encode()
                ).hexdigest() in READ_BACK and re.search(
                    rf"(?<![A-Za-z0-9-]){key}(?![A-Za-z0-9-])", value
                ):
                    change["cue"] = value
                elif re.fullmatch(
                    rf"(?:bench observation \(service electrician found a {key} in the assembly\)|{key} \((?:dealer imprint on the supply papers|counterfoil on the receiving register|warehouse stamping register, obtained on verification|unit price of the aggregate-price case, \d+/\d+)\))",
                    value,
                    re.I,
                ):
                    change["cue"] = value
            if set(change) == misses:
                out.append(dict(window=h["window"], key=k, observed=change))
    rates = []
    for old, new in zip(d["history"], d["history"][1:]):
        try:
            obj = json.loads(new["sheet"], object_pairs_hook=facts.unique)
        except ValueError:
            continue
        for k, m in new["marks"].items():
            if (
                "exposure" in m
                and not m["rates"]
                and facts.extract(obj, k, new["window"]).get("rates")
                == old["targets"][k]["facts"]["rates"]
            ):
                rates.append([new["window"], k])
    return dict(
        stale_rates=rates,
        extra=len(out),
        distinct_tickets=len({r["key"].removeprefix("SET-") for r in out}),
        examples=out,
    )


if __name__ == "__main__":
    for p in sys.argv[1:]:
        print(Path(p).name, json.dumps(annotated(json.loads(Path(p).read_bytes()))))
