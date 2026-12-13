"""Run all five operating controls, freeze reference profits and compare business atoms."""

from .controls import operate
from .flow import save
from .grade import grade

POLICIES = ("blank", "greedy", "current", "omission", "clerk")


def calibrate(root):
    root.mkdir(parents=True, exist_ok=False)
    balances = {}
    for name in POLICIES:
        balances[name] = operate(root / name, name, full_archive=name == "clerk")[
            "profit"
        ]
    bounds = [balances["greedy"], balances["clerk"]]
    save(root / "profit-anchors.json", bounds)
    rows = []
    for name in POLICIES:
        run = root / name
        result = grade(run, bounds)
        save(run / "grade.json", result)
        score = result["score"]
        group = {}
        for a in result["atoms"]:
            group[a["group"]] = round(group.get(a["group"], 0) + a["earned"], 10)
        rows.append(
            {"policy": name, "score": score, "group": group, "profit": balances[name]}
        )
    scores = [x["score"] for x in rows]
    targets = [
        scores[0] == 0,
        scores[1] < 20,
        30 <= scores[2] <= 40,
        55 <= scores[3] <= 70,
        scores[4] == 100,
    ]
    result = {
        "controls": rows,
        "anchors": bounds,
        "targets": targets,
        "within_contract": all(targets) and scores == sorted(scores),
    }
    save(root / "calibration.json", result)
    return result
