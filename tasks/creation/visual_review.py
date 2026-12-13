"""Create a blind visual review receipt or compare paired receipts."""

import argparse
from importlib import import_module
import json
from math import isfinite
from pathlib import Path
from statistics import StatisticsError, correlation, mean

from .desk import file_digest, read, write

RUBRICS = {
    "d6": {
        "silhouette": "Compare the four neutral views to the first frame, Kiki's original sheet. Check proportions, layered ears and full S-tail.",
        "details": "Look for the flower pupils, chest emblem, cuffs, sole patterns and articulated mechanical joints.",
        "palette": "Check white shell, graphite, coral and sky-cyan placement against the sheet and readability of the energized accents.",
        "pose": "Check the final two hero views for expressive lift, balance and clipping.",
        "presentation": "Judge readable lighting, coherent forms and framing across all views.",
    },
    "d16": {
        "anatomy": "Compare the full figure, arms, hands, short hair and face with the supplied sheet.",
        "costume": "Look for the paired off-shoulder sleeves, four lacings, double hem and strapped heels.",
        "accessories": "Compare the three crimson rosettes, layered bows, wing tips and paired silver pendants.",
        "finishes": "Contrast patent shoes and cloth while preserving the ice palette.",
        "pose": "Assess hand contact and graceful two-sided lift in the last two views.",
        "presentation": "Look for clear full views without sheet borders or distractions.",
    },
    "g1": {
        "legibility": "Distinguish defenders, actors, energy and stage state.",
        "layout": "Read the board, controls and action feedback without visual obstruction.",
        "interaction_feedback": "Identify visible feedback for actions and resulting state changes.",
        "presentation": "Maintain a coherent visual identity across the supplied stages.",
    },
    "d7": {
        "character": "Compare face, hair buns and crown to the supplied first sheet.",
        "costume": "Compare the open back, waist ornaments, six petals, bow and shoes to the detail panel. The ballroom revision removes the cape and neck bell.",
        "volume": "Inspect coherent skirt depth and layered silhouettes across views.",
        "materials": "Judge ice, fluffy trim, gold and fabric against the reference.",
        "pose": "Check knee bend, balance, lifted skirt and expression in the curtsy.",
        "presentation": "Check light, readability and framing across all six deliveries.",
    },
    "2d-to-3d": {
        "character": "Recognize Little Red Riding Hood and assess the appeal of the final sheet.",
        "craft": "Assess natural line quality, pressure, fills and shading.",
        "likeness": "Compare front and rear renders with the artist’s own turnaround.",
    },
    "3d": {
        "anatomy": "Preserve believable feline anatomy and breed traits from multiple angles.",
        "style": "Maintain the commissioned art style consistently around the model.",
        "materials": "Use visually distinct, coherent coat, facial and accessory materials.",
        "pose": "Express the commissioned pose with balanced contacts and posture.",
        "silhouette": "Maintain coherent volume and a readable silhouette at every angle.",
        "presentation": "Deliver an evenly readable model with composed lighting and framing.",
    },
}
SCALE = "Rate each criterion from 1 (absent or severely defective) to 5 (consistently meets the brief)."


def score_review(task, judge_id, judge, frames):
    if not judge_id.strip() or not 2 <= len(frames) <= 32:
        raise ValueError("Supply a judge identity and 2 to 32 ordered frames")
    frames = [path.resolve(strict=True) for path in frames]
    if len(set(frames)) != len(frames) or any(path.suffix.lower() not in (".png", ".jpg", ".jpeg") for path in frames):
        raise ValueError("Use distinct PNG or JPEG visual evidence")
    if task == "d6":
        from tasks.d.d6.references import SHA
        if len(frames) != 7 or file_digest(frames[0]) != SHA:
            raise ValueError("Supply D14.png followed by four neutral and two hero images")
    rubric = "2d-to-3d" if task == "d9" else task if task in RUBRICS else "3d"
    criteria = RUBRICS[rubric]
    module, name = judge.split(":", 1)
    evaluator = getattr(import_module(module), name)
    hashes = [file_digest(frame) for frame in frames]
    scores = evaluator(tuple(frames), dict(criteria), SCALE)
    if (not isinstance(scores, dict) or scores.keys() != criteria.keys() or any(
        type(value) not in (int, float) or not isfinite(value) or not 1 <= value <= 5
        for value in scores.values()
    )):
        raise ValueError("Review must return one numeric score from 1 to 5 for each criterion")
    if [file_digest(frame) for frame in frames] != hashes:
        raise ValueError("Frames changed during the review")
    return dict(judge=judge_id, rubric=f"{rubric}-blind/1", scores=scores,
                frame_sha256=hashes, mean=mean(scores.values()))


def agreement(pairs):
    scores = [[], []]
    for left, right in pairs:
        receipts = [read(Path(left)), read(Path(right))]
        if not receipts[0]["frame_sha256"] or any(
            receipts[0][key] != receipts[1][key] for key in ("frame_sha256", "rubric")
        ):
            raise ValueError("Each judge/panel pair must review identical ordered frames and rubric")
        for values, receipt in zip(scores, receipts, strict=True):
            values.append(mean(receipt["scores"].values()))
    try:
        pearson = correlation(*scores)
    except StatisticsError:
        pearson = None
    return {"paired_samples": len(pairs), "pearson_r": pearson}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="command", required=True)
    review = subcommands.add_parser("review")
    review.add_argument("--task", required=True, choices=("g1", "d1", "d2", "d6", "d7", "d16", "d9", "2d-to-3d"))
    review.add_argument("--judge", required=True, help="Operator-supplied module:callable")
    review.add_argument("--judge-id", required=True)
    review.add_argument("--out", required=True, type=Path)
    review.add_argument("frames", nargs="+", type=Path)
    calibrate = subcommands.add_parser("calibrate")
    calibrate.add_argument("pairs", type=Path, help="JSON list of [judge receipt, panel receipt] paths")
    args = parser.parse_args()
    if args.command == "review":
        result = score_review(args.task, args.judge_id, args.judge, args.frames)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        write(args.out, result)
    else:
        result = agreement(read(args.pairs))
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
