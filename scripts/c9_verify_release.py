"""Verify the C9 release measurements and model score without starting Docker or a model."""
from argparse import ArgumentParser
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tasks.c9.host.edition_proof import collect
from tasks.c9.host.qualification import errors
from tasks.c9.host.release import file_sha
from tasks.c9.host.verify_awards import check
from tasks.c9.host.improvement import compare


def verify(root):
    material = root / "desk/materials"
    plan = root / "serial-windowed-plan"
    cert = json.loads((plan / "acceptance.json").read_bytes())
    scale_file = plan / cert["frozen_scale"]
    recomputed = collect(material, scale_file, plan / cert["control_runs"], plan / cert["fault_runs"], plan)
    if cert != recomputed or errors(cert, material):
        raise ValueError("Edition evidence does not support the published certificate")
    trial = root / "observed/deepseek"
    score = check(trial, json.loads(scale_file.read_bytes()), material)
    starter = json.loads((plan / cert["starter_receipts"] / "scores.json").read_bytes())
    expected = compare(score, starter, file_sha(scale_file))
    recorded = json.loads((trial / "improvement.json").read_bytes())
    if any(recorded.get(k) != value for k, value in expected.items()):
        raise ValueError("Published improvement differs from the two verified awards")
    print(f"Verified {len(cert['controls'])} controls, {len(cert['mutation_matrix'])} fault families, "
          f"{len(score['items'])} submission units. Score {score['score']:.2f}/100.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("edition", type=Path)
    verify(parser.parse_args().edition.resolve())
