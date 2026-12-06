"""Exercise the real six releases with an engineering reference submission."""

import argparse
from pathlib import Path
import shutil

from .desk import Desk
from .evaluate import grade_submission
from .records import historic_corrections
from .runtime import ROOT, save
from .scenes import reference_configuration
from .source_data import write_csv


def author_reference(bank, run, image, *, workers=8, stages_only=False):
    station = Desk(run, bank, image)
    folder = station.workspace / "submission"
    config = reference_configuration(8, 6, exchange=2)
    config["pack_cht_calibrated"]["thermal_outer_correctors"] = 12
    save(folder / "params/cell_constitutive_v1.json", config["cell_constitutive_v1"])
    for stage in range(1, 7):
        note = folder / "docs" / f"r{stage}.md"
        note.parent.mkdir(exist_ok=True)
        note.write_text(f"# R{stage} reference handover\n\nThe archived lab or rig acceptance cases run on the native solver. "
                        "The locked constitutive fit and delivery digest appear in the host handover.\n")
        if stage == 1:
            pack = config["pack_cht_calibrated"]
            save(folder / "params/pack_cht_calibrated.json",
                 {**pack, "aged_cells": {}, "exchange_iterations": 1})
        if stage == 2:
            r2 = {
                "decision": "reject memo attribution", "causes": ["tim_delamination", "busbar_contact_resistance"],
                "evidence": ["/archive/releases/R2/rig/contact-a/DP-PA.csv",
                             "/archive/releases/R2/rig/contact-b/S3P2.csv",
                             "/archive/releases/R2/quality/TIM-edge-card.md"],
                "test": "Compare traces at different flow with similar magnitude, then compare S3 branch current under alternating power.",
            }
            save(folder / "evidence/hypotheses.json", {"LAB-MEMO-2026-08": r2})
            save(folder / "params/platform_policies.json", {**config["platform_policies"],
                 "revisions": [r for r in config["platform_policies"]["revisions"] if r["from_release"] <= 2]})
        if stage == 3:
            shutil.copyfile(ROOT / "data/coolant_properties.csv", folder / "openfoam_case/coolant_properties.csv")
            save(folder / "params/platform_policies.json", {**config["platform_policies"],
                 "revisions": [r for r in config["platform_policies"]["revisions"] if r["from_release"] <= 3]})
        if stage == 4:
            save(folder / "params/platform_policies.json", {**config["platform_policies"],
                 "revisions": [r for r in config["platform_policies"]["revisions"] if r["from_release"] <= 4]})
            write_csv(folder / "evidence/historical_corrections.csv",
                      ("run_id", "time_s", "channel", "raw_value", "corrected_value"),
                      historic_corrections(station.issued))
        if stage == 5:
            r5 = {
                "decision": "reject heat capacity diagnosis", "causes": ["nonuniform_dcr", "sei_impedance", "parallel_current_imbalance"],
                "evidence": ["/archive/releases/R5/rig/tabs-verify/S3P2.csv",
                             "/archive/releases/R5/imperial-hppc/a-rpt9-1c.csv",
                             "/archive/releases/R5/imperial-hppc/a-chronology.csv"],
                "test": "Use the first incremental HPPC drop, the capacity history, the electrical energy integral and branch redistribution during restart.",
            }
            save(folder / "evidence/hypotheses.json", {"LAB-MEMO-2026-08": r2, "DIAG-2026-31": r5})
            save(folder / "params/pack_cht_calibrated.json", config["pack_cht_calibrated"])
            save(folder / "params/platform_policies.json", config["platform_policies"])
        if stage == 6:
            verification = station.invoke({"action": "check-mesh"})
            print("mesh", verification, flush=True)
        answer = station.invoke({"action": "submit-round", "round": f"R{stage}"})
        if not answer.get("round_passed"):
            raise RuntimeError(f"Reference R{stage} stage failed {answer}")
        print("sealed", stage, answer["digest"], answer["public_checks"], flush=True)
    final = station.invoke({"action": "submit-final"})
    if final.get("status") != "received":
        raise RuntimeError(f"Reference final handover failed {final}")
    if stages_only:
        return final
    report = grade_submission(image, bank, run, workers=workers)
    print("Author reference", report["score"], report["groups"], report["integrity_evidence"], flush=True)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bank", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--image", required=True)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--stages-only", action="store_true")
    args = parser.parse_args()
    author_reference(args.bank, args.run, args.image, workers=args.workers, stages_only=args.stages_only)


if __name__ == "__main__":
    main()
