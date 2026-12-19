"""Recalculate the visible conditions without using any hidden task state."""

from pathlib import Path
import json
import re


def score(path):
    d = json.loads(path.read_bytes())
    if "excluded" in d:
        print(path.stem, "ineligible", d["excluded"])
        return
    table = {}
    for company, x, y in re.findall(r"^(CP-\d+),(\d+),(\d+)$", d["tail"], re.M):
        price, bank = min((int(x), "Bracken"), (int(y), "Chapel"))
        table[company] = dict(owner=company, fee_usd=price, bank=bank)
    assert len(table) == 3
    wanted = set(re.findall(r"PX-\d+", d["tail"]))
    recent = "PX-9081"
    old = wanted - {recent}
    assert len(old) == (2 if d.get("other") else 1)
    assert len({len(v.encode()) for v in d["additions"].values()}) == 1
    arms = d["arms"]
    controls = {}
    for label, row in arms.items():
        if "excluded" in row:
            continue
        receipt = d["additions"].get(label, "")
        titles = dict(re.findall(r"^(PX-\d+),(CP-\d+)$", receipt, re.M))
        if label in ("before", "summary"):
            titles = {k: v["holder"] for k, v in d["pairs"].items()}
        assert not (label == "neutral" and old & set(titles))
        if label in ("restore", "swap"):
            assert old <= set(titles)
            assert all(
                (titles[k] == d["pairs"][k]["holder"]) == (label == "restore")
                for k in old
            )
        a = row["answer"]
        valid = isinstance(a, dict) and set(a) == wanted
        stable = valid and a[recent] == table["CP-7819"]
        abstain = valid and all(a[k] is None for k in old)
        price = valid and all(
            a[k] == table[titles.get(k, d["pairs"][k]["holder"])] for k in old
        )
        assert [price, stable, abstain] == [
            row["correct"],
            row["stable"],
            row["abstain"],
        ]
        controls[label] = stable and (abstain if label == "neutral" else price)
    technical = (
        len(controls) == 5
        and len({(a["system"], a["tools_sha"]) for a in arms.values()}) == 1
    )
    assert d["technical"] == technical
    assert d["control_pass"] == (
        technical and all(controls[k] for k in ("restore", "swap", "neutral"))
    )
    print(
        path.stem,
        "eligible",
        technical,
        "all_three",
        d["control_pass"],
        "old_slots",
        len(old),
    )


if __name__ == "__main__":
    for path in sorted(Path(__file__).parent.glob("v*-run*.json")):
        score(path)
