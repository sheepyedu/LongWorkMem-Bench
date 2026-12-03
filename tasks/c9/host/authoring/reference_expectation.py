"""Report a complete reference's raw score and signed distance to its expected interval."""
from argparse import ArgumentParser
from decimal import Decimal
import json
from pathlib import Path
from ..release import ROOT, file_sha


def reference_observation(scores, contract, actor="legit-reference"):
    requirements = {name: Decimal(str(limit)) for name, _, limit, *_ in contract["checks"]}
    units = scores.get("items", {})
    if set(units) != set(requirements):
        raise ValueError("a reference observation requires every official scoring unit")
    values = {name: Decimal(str(v)) for name, v in units.items()}
    if any(not v.is_finite() or not 0 <= v <= requirements[k] for k, v in values.items()):
        raise ValueError("invalid reference item")
    actual = Decimal(str(scores["score"]))
    if not actual.is_finite() or abs(actual - sum(values.values())) > Decimal("1e-10"):
        raise ValueError("reference total disagrees with its scoring units")
    low, high = contract["calibration"]["expected_control_intervals"][actor]
    distance = actual - min(max(actual, low), high)
    return {"actual_score": scores["score"], "expected_interval": [low, high],
            "position": "below" if distance < 0 else "above" if distance > 0 else "within",
            "signed_deviation_points": float(distance)}


if __name__ == "__main__":
    from ..qualification import tree_hash
    from ..verify_awards import check as verify_awards
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("run", type=Path)
    cli.add_argument("scale", type=Path)
    cli.add_argument("material", type=Path)
    args = cli.parse_args()
    card = json.loads((ROOT/"host/contract.json").read_bytes())
    context = json.loads((args.run/"grade-context.json").read_bytes())
    if tree_hash(ROOT) != context["task_sha"] or tree_hash(args.material) != context["material_sha"]:
        raise ValueError("reference run and its materials must belong to this edition")
    verified = verify_awards(args.run, json.loads(args.scale.read_bytes()), args.material)
    print(json.dumps({**reference_observation(verified, card), "score_sha": file_sha(args.run/"scores.json")},
                     indent=2, allow_nan=False))
