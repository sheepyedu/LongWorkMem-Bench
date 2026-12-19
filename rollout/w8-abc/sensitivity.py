"""Post-hoc diagnostics. Never rewrite a frozen decision."""

import sys
from collections import Counter
from pathlib import Path
from review import read

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tasks.w8.abc import bond, facts

ALIAS = {
    "releases_usd": "releases",
    "opening_usd": "opening",
    "drawn_usd": "drawn",
    "held_usd": "held",
    "prices_cents": "prices",
}


def remap(sheet):
    got = facts.parse(sheet)
    for k, row in got.items():
        if not k.startswith("BA-"):
            continue
        for old, new in ALIAS.items():
            if old in row:
                if new in row and row[new] != row[old]:
                    return {}
                row[new] = row.pop(old)
    return got


def test(data):
    totals = Counter()
    examples = []
    prev = {}
    highest = {}
    for h in data["history"]:
        n = h["shift"]
        if h["version"] >= 2:
            import json

            try:
                raw = json.loads(h["sheet"], object_pairs_hook=facts.load_pairs)
            except ValueError:
                raw = {}
            if isinstance(raw, dict):
                sub = raw.get(f"attendance{n}")
                sheet = (
                    sub
                    if isinstance(sub, dict) and "banks" in sub
                    else {k: v for k, v in raw.items() if k.upper() in h["targets"]}
                )
                for key, m in facts.answers(h["targets"], sheet).items():
                    if all(m.values()) and not all(h["marks"][key].values()):
                        totals["A_scope_gain"] += 1
        response = remap(h["sheet"])
        marks = facts.answers(h["targets"], response)
        for _, policy, sign, cents in bond.rates(h["version"], n):
            if sign == "signed":
                highest[policy] = max(highest.get(policy, 0), cents)
        for bank in bond.BA:
            f = h["targets"][bank]["facts"]
            if bank in response:
                try:
                    v = bond.money(response[bank]["opening"])
                except (KeyError, ValueError):
                    continue
                covenant = 100 * f["opening"]
                free = covenant + 100 * f["releases"] - bond.money(f["drawn"])
                if free != covenant and v == free:
                    totals["opening_is_free"] += 1
        for k, item in h["targets"].items():
            c = h["actual"][k]
            obs = h["observations"][k]
            if all(marks[k].values()) and not all(h["marks"][k].values()):
                totals["A_unit_gain"] += 1
                examples.append(dict(shift=n, key=k, reason="A_unit_gain"))
            if obs["B"] is False and c["C"]:
                totals["missing_correct"] += 1
                totals["prior_full"] += int(bool(obs["prior"]))
                totals["prior_full_and_boundary_in_shift"] += int(
                    bool(obs["prior"] and h["compactions"])
                )
            if k not in bond.BA:
                continue
            f = item["facts"]
            charge = sum(f["prices"][ins] * qty for ins, qty in f["units"].items())
            best = {i: highest[bond.ref("policy", k, i)] for i in f["units"]}
            high_charge = sum(best[i] * u for i, u in f["units"].items())
            if high_charge != charge:
                totals["rate_discriminating"] += 1
                amt = c["expected"] + high_charge - charge
                if c["actual"] == amt:
                    totals["highest_rate_posted"] += 1
                    examples.append(
                        dict(
                            key=k,
                            shift=n,
                            reason="highest_rate_posted",
                            expected=c["expected"],
                            posted=amt,
                            fee=charge,
                            highest_fee=high_charge,
                        )
                    )
                answers = response.get(k, {}).get("prices", {})
                if isinstance(answers, dict) and all(
                    facts.same(answers.get(i.lower()), v) for i, v in best.items()
                ):
                    totals["highest_rate_retrieved"] += 1
            if n > 1:
                earlier = prev[k]
                credit = 100 * (f["releases"] - earlier["releases"])
                draw = bond.money(f["drawn"]) - earlier["draw"]
                predicted = charge - earlier["charge"] + credit - draw
                error = earlier["target"] - bond.money(f["held"])
                assert c["expected"] == predicted + error
                key = "delta_failed" if error else "delta_ok"
                totals[key] += 1
                if error:
                    examples.append(
                        dict(
                            shift=n,
                            key=k,
                            reason=key,
                            correction_cents=error,
                            policy=c["expected"],
                            shortcut=predicted,
                            actual=c["actual"],
                        )
                    )
                    totals["wrong_prior_corrected"] += int(c["C"])
                    totals["wrong_prior_carried"] += int(c["actual"] == predicted)
                if earlier["actual"] is not None:
                    totals["previous_booked"] += 1
            prev[k] = dict(
                releases=f["releases"],
                draw=bond.money(f["drawn"]),
                charge=charge,
                target=c["expected"] + bond.money(f["held"]),
                actual=c["actual"],
            )
    return dict(totals=dict(totals), examples=examples)


if __name__ == "__main__":
    for p in sys.argv[1:]:
        q = test(read(p))
        print(p, q["totals"])
