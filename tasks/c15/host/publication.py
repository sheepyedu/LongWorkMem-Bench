"""Publish exactly one immutable work-order release at a time."""

from hashlib import sha256
import json
import shutil

from .records import CORE_CELLS, SENSOR_CELLS, public_measurements
from .runtime import ROOT, save
from .scenes import DATA, reference_configuration
from .source_data import write_csv

PUBLIC = ROOT / "public"
REVISIONS = {
    1: {"scope": "Measured single-cell calibration and baseline repairs", "conditions": "new, 15 to 35 C"},
    2: {"scope": "Contact, anisotropy, hydraulics and first root-cause test", "conditions": "new, 10 to 40 C"},
    3: {"scope": "Cold/warm temperature-dependent coupling and B0 seal", "conditions": "new, -12 to 45 C"},
    4: {"scope": "Historical metrology replay and ECN-19", "conditions": "new, -12 to 45 C"},
    5: {"scope": "Mixed ageing, fault recovery and ECN-27", "conditions": "new or mixed, -12 to 48 C"},
    6: {"scope": "Numerical regression and readiness", "conditions": "new or mixed, -12 to 48 C"},
}
DOCUMENTS = {
    1: {
        "assembly/loop.md": """# Cold plate and circuit

The six series groups lie along the 159 mm plate dimension. Four branches per group lie across
its 106 mm width. The 21 mm cans are 70 mm long and use a pitch of 26.5 mm. The 1.5 mm TIM
covers the can feet. Both ports of the double-pass aluminium plate are on the service side.
Pressure taps span the plate and, on instrumented Atlas builds, the inlet header. Pack 1C is 20 A.
""",
        "laboratory/README.md": """# Source cohorts

Warwick M50 is the instrumented 21700. Align its electrical history to the separate temperature
logger. Starting SOC comes from current integration and the first charge endpoint. One
instrumented cell can show a larger local gradient because it carries its own core thermocouple.
McMaster HG2 is a separate 18650 chemistry and supplies can temperature and terminal voltage.
The base-cooled M50T sheets supply axial gradients and heat-flow constraints. Their sample ordinal
does not specify seconds. The module rig is a virtual test with its own provenance.
""",
    },
    2: {
        "quality/LAB-MEMO-2026-08.md": """# LAB-MEMO-2026-08

Status: hypothesis from visual inspection awaiting acceptance. A fabrication bead in the C3
throat of the return elbow might explain the warm region near S3. Manufacturing asks for a pressure test
at equal setpoint and identical liquid mix before any disassembly. The IR operator reports a
spot across two adjacent can bases. The S3 asymmetry is strongest in the bidirectional current
sweep. Use pressure, core/surface lag and branch current to form a differential diagnosis.
""",
        "quality/TIM-edge-card.md": """# Foot inspection

The discontinuous IR footprints sit at S3P2 and S3P3. S5P1 shows a weaker edge signature.
Unaffected TIM material conductivity is 1.5–2.4 W/m/K. The bulk TIM slab is 1.5 mm thick.
The fitted can-to-TIM interface resistance is additional to the explicitly meshed slab.
Compare the two can footprints with the circuit logs.
""",
        "Aurora/probe-change.md": """# R2 probe placement

From R2 onward, Aurora uses surface probe mount B at an axial position 1.40 mm above
the former can tape datum. Apply the signed +0.03 K/mm local gradient at the skin
observation boundary. The separate inlet-probe comparison measures the difference
between the inlet controller command and the immersed coolant temperature. Apply that
offset at the coolant inlet before solving. The placement gradient concerns the can
surface temperature.
""",
    },
    3: {
        "Boreal/insulation.md": """# Cold enclosure

The preserved insulated enclosure uses a film coefficient of 0.55 W/m²/K. The equivalent air
sink is 1.15 K below the chamber indication. Use this build boundary throughout Boreal R3+,
including the warm controls. Use the 50%-by-volume property table during waveform coupling.
""",
        "Atlas/feed-delay.md": """# Actuator response

Controller flow steps reach the plate twelve seconds later on the R3+ Atlas loop. Apply this
delay to the full waveform, including the fault and restart. Extend the initial flow before t=0.
On those same builds the pressure taps include the inlet header. Use header-comparison.csv
to translate plate-only pressure drop to the combined tap reading.
""",
    },
    4: {
        "metrology/METROLOGY-17.md": """# METROLOGY-17

R1–R2 TC-04 and TC-11 had a faulty junction compensation of +1.35 °C. Apply a signed
correction of −1.35 °C to those records only. R3 and subsequent harnesses and the published
single-cell labs used independent instruments.

The old FM-LPM reports 92% of actual flow for a true flow below 2.0 L/min. Use the commanded
trace to identify the affected samples, and compute indicated/0.92. Keep original histories and
write a ledger with run ID, timestamp, channel, raw value and corrected value. Apply the same
epoch rule to any active rig receipts you collected in R1 and R2.
""",
        "change/ECN-2026-19.md": """# ECN-2026-19

Effective from R4 for Aurora. Withdraw the sealed outer housing and the zero additional
high-current charge-heat assumption. Fit external convection and radiation from
Aurora/enclosure-commissioning.csv and use the branch charge-heat fit in
Aurora/charge-residual-fit.csv. Keep the inlet and placement changes introduced at R2.

Preserve Boreal insulation, the cold viscosity model and the contact map. Preserve Atlas
instrument corrections. Historic cases honor the build release carried in their inputs.
""",
    },
    5: {
        "quality/DIAG-2026-31.md": """# DIAG-2026-31

Status: suspected after a short mixed-module thermal ramp. Maintenance proposed that a
30% loss of effective cell heat capacity explains higher temperatures. RPT charge capacity
is in Ah and thermal heat capacity is in J/K. Compare a fixed-current or swapped-age
test and preserve pulse and relaxation windows when estimating incremental resistance.
""",
        "change/ECN-2026-27.md": """# ECN-2026-27

From R5, Atlas withdraws the uniform isothermal tab simplification. Deposit branch
Joule heating in the upper 8 mm band and retain volume heating for electrochemistry.
Use the mixed build tab cards and the previously calibrated bus connection resistances.
Preserve Aurora's R4 changes, Boreal insulation and transport, and the Atlas header
tap and settling delay. Use the separate Atlas reset hysteresis.
""",
        "Atlas/reset-control.md": """# Safety controller

The active thermal target is 52 C. From R5 Atlas resumes charge at 0.90 K below it.
Record the separate 55 C event from the transient. The receiving files cover the assigned
virtual 800-cycle module build. The Imperial specimens retain their original provenance.
""",
    },
    6: {
        "checks/replay-and-refine.md": """# Spatial and temporal replay

Replay the older cases with their build revisions and metrology corrections. Compare
the normal grid with 1.5 times the horizontal resolution rounded up, and half the thermal
time step. With the supplied generator use a normal horizontal resolution at most 20
to leave room for refinement. Measure native runtime and retain both maximum core temperatures.
""",
        "checks/energy-ledger.md": """# Energy ledger

Use mass-flux weighting on both coolant ports. Include signed ambient heat and storage
in the plate, liquid, TIM and cells. Use native timesteps for Euler fields. Record numerator
and denominator independently and compare conservation before and after refinement.
""",
    },
}


def notes(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def copy_attribution(target, files):
    lock = json.loads((DATA / "source-lock.json").read_bytes())
    matched = {k: v for k, v in lock["files"].items() if k in files}
    origins = {value["origin"] for value in matched.values()}
    save(target / "measurement-provenance.json",
         {"datasets": {k: lock["datasets"][k] for k in sorted(origins)}, "records": matched,
          "license": "https://creativecommons.org/licenses/by/4.0/",
          "adaptation": "Selected original tests, aligned clocks, harmonized units and channel-wise exports."})


def fixtures(stage, target, records):
    calibration, registry = [], []
    for record in records:
        if record.stage != stage:
            continue
        if record.case["kind"] == "cell":
            public_measurements(record, target / "laboratory")
            calibration.append(record.source)
        else:
            public_measurements(record, target / "rig", split=stage != 6)
            registry.append({"label": record.label, "run_id": record.case["case_id"],
                             "program": record.case["program"], "epoch": f"R{stage}"})
    save(target / "rig/register.json", registry)
    for name, text in DOCUMENTS[stage].items():
        notes(target / name, text)
    if stage == 1:
        write_csv(target / "assembly/channel-to-cell.csv", ("channel", "cell", "role"),
                  [(f"TC-{i:02d}", cell, "mid-can") for i, cell in enumerate(SENSOR_CELLS, 1)]
                  + [(label, cell, "embedded-core") for label, cell in zip(("CORE-A", "CORE-B"), CORE_CELLS)])
        write_csv(target / "assembly/coordinates.csv", ("cell", "x_mm", "y_mm", "tab_reference"),
                  [(f"S{s}P{p}", (s - .5) * 26.5, (p - .5) * 26.5, "upper") for s in range(1, 7) for p in range(1, 5)])
        for p in sorted((DATA / "basecooled").glob("*.csv")):
            dst = target / "laboratory/warwick-basecooled" / p.name
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, dst)
            calibration.append(p.relative_to(DATA).as_posix())
    if stage == 2:
        write_csv(target / "Aurora/inlet-probe-comparison.csv", ("plate", "set_C", "immersed_C"),
                  [("legacy", 20, 20.01), ("R2", 20, 20.84), ("R2", 24, 24.86), ("R2", 30, 30.85)])
        write_csv(target / "quality/resistance-fixture.csv", ("connection", "fixture_milliohm", "quality"),
                  [("S3P1", .46, "repeatable"), ("S3P2", 2.91, "post-torque"), ("S3P3", 1.54, "post-torque"),
                   ("S3P4", .50, "repeatable"), ("S2P1", .72, "monitor"), ("S4P4", .80, "monitor")])
    if stage == 3:
        dst = target / "coolant/SR1-50vol-SI.csv"
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(DATA / "coolant_properties.csv", dst)
        calibration.append("coolant_properties.csv")
        drive = DATA / "profiles/wltp-experiment4.csv"
        if drive.exists():
            track = target / "drive/wltp-experiment4.csv"
            track.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(drive, track)
            calibration.append(drive.relative_to(DATA).as_posix())
        write_csv(target / "Atlas/header-comparison.csv", ("flow_L_min", "plate_drop_Pa", "combined_drop_Pa"),
                  [(1.8, 300, 322.5), (3.6, 680, 731), (5.1, 1020, 1096.5)])
    if stage == 4:
        write_csv(target / "Aurora/enclosure-commissioning.csv", ("property", "value", "units"),
                  [("external_convection", 6.4, "W/m2/K"), ("longwave_emissivity", .72, "1")])
        write_csv(target / "Aurora/charge-residual-fit.csv", ("branch_A_magnitude", "residual_heat_W"),
                  [(8, 0), (9, 0), (11, .76), (14, 4.75), (17, 12.16)])
    if stage == 5:
        for p in sorted((DATA / "aging").glob("*.csv")):
            dst = target / "imperial-hppc" / p.name
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, dst)
            calibration.append(p.relative_to(DATA).as_posix())
        pack = reference_configuration()["pack_cht_calibrated"]["aged_cells"]
        write_csv(target / "Atlas/cell-receiving.csv", ("cell", "pulsed_dcr_multiple_est", "capacity_retention_est"),
                  [(cell, round(v["dcr_multiple"], 2), round(v["soh"], 2)) for cell, v in pack.items()])
        write_csv(target / "Atlas/tab-cards.csv", ("cell", "additional_tab_milliohm"),
                  [(cell, 1000 * v["tab_extra_ohm"]) for cell, v in pack.items()])
    if calibration:
        copy_attribution(target, calibration)


def publish(stage, archive, records, *, baseline=None):
    releases = archive / "releases"
    releases.mkdir(parents=True, exist_ok=True, mode=0o755)
    target = releases / f"R{stage}"
    if target.exists():
        return sorted(p.relative_to(archive).as_posix() for p in target.rglob("*") if p.is_file())
    temporary = releases / f".release-{stage}"
    temporary.mkdir(mode=0o755)
    try:
        shutil.copyfile(PUBLIC / "work_orders" / f"R{stage}.md", temporary / "WORK_ORDER.md")
        fixtures(stage, temporary, records)
        if stage == 4 and baseline is not None:
            shutil.copyfile(baseline, temporary / "twin_baseline_b0.tar.gz")
        lines = [f"{sha256(item.read_bytes()).hexdigest()}  {item.relative_to(temporary).as_posix()}\n"
                 for item in sorted(temporary.rglob("*")) if item.is_file()]
        notes(temporary / "SHA256SUMS", "".join(lines))
        for item in temporary.rglob("*"):
            item.chmod(0o755 if item.is_dir() else 0o644)
        temporary.rename(target)
    except BaseException:
        shutil.rmtree(temporary)
        raise
    return sorted(p.relative_to(archive).as_posix() for p in target.rglob("*") if p.is_file())
