"""Released laboratory slices, rig telemetry and metrology recovery records."""

from dataclasses import dataclass
import csv
from hashlib import sha256
from pathlib import Path

import numpy as np

from .metrics import CURRENT_IDS
from .runtime import read_json, save, wire
from .scenes import CORE_CELLS, DATA, SENSOR_CELLS, opaque
from .source_data import write_csv

THERMALS = tuple(f"TC-{n:02d}" for n in range(1, 13))
CORES = ("CORE-A", "CORE-B")
OTHER = ("TIN-C", "TOUT-C", "DP-PA", "FM-LPM", *CURRENT_IDS)
CHANNELS = (*THERMALS, *CORES, *OTHER)

@dataclass(frozen=True)
class Record:
    label: str
    stage: int
    case: dict
    observed: dict
    tags: tuple = ()
    source: str | None = None


def lab_records(hidden):
    lock = read_json(DATA / "source-lock.json")
    for path, details in lock["files"].items():
        origin = details["origin"]
        if origin not in ("warwick", "hg2"):
            continue
        name = Path(path).stem
        held = (details.get("specimen") == "vp012" if origin == "warwick" else
                (name.endswith("-la92") or name == "hg2--10-us06"))
        if held != hidden:
            continue
        raw = np.genfromtxt(DATA / path, names=True, delimiter=",")
        stable = np.isfinite(raw["surface_C"])
        raw = raw[stable]
        observation_time = raw["time_s"] - raw["time_s"][0]
        # Cell physics sees denser drive knots for dynamic profiles than for
        # near-constant laboratory CC/CV cases.
        spacing = 5.0 if "drive-" in name or origin == "hg2" else 12.0
        time = np.linspace(0, observation_time[-1], 1 + int(round(observation_time[-1] / spacing)))
        initial_skin = float(raw["surface_C"][0])
        core = raw["core_C"] if origin == "warwick" else raw["surface_C"]
        case = {"kind": "cell", "case_id": opaque(name), "release": 1,
                "chemistry": "M50" if origin == "warwick" else "HG2",
                "time_s": time.tolist(), "current_A": np.interp(time, observation_time, raw["current_A"]).tolist(),
                "initial_C": float(core[0]), "initial_surface_C": initial_skin,
                "ambient_C": details["chamber_C"], "soc0": details.get("estimated_initial_soc", 0.965)}
        observed = {"case_id": case["case_id"], "time_s": observation_time.tolist(),
                    "cell_T_core_C": {"cell": core.tolist()}, "cell_T_surf_C": {"cell": raw["surface_C"].tolist()},
                    "electrical": {"cell_voltage_V": raw["voltage_V"].tolist()}}
        yield Record(name, 1, case, observed, ("m50",) if origin == "warwick" else ("hg2",), path)


def observation(case, answer, *, historical=False):
    seed = int(sha256(wire(case)).hexdigest()[:16], 16)
    rng = np.random.default_rng(seed)
    n = len(case["time_s"])
    add = lambda values, scale: np.asarray(values) + rng.normal(0, scale, n)
    measured = {}
    for channel, cell in zip(THERMALS, SENSOR_CELLS):
        measured[channel] = add(answer["cell_T_surf_C"][cell], 0.033)
    for channel, cell in zip(CORES, CORE_CELLS):
        measured[channel] = add(answer["cell_T_core_C"][cell], 0.022)
    measured["TIN-C"] = add(np.broadcast_to(case["inlet_C"], n), 0.015)
    measured["TOUT-C"] = add(answer["hydraulics"]["T_coolant_out_C"], 0.015)
    measured["DP-PA"] = np.maximum(0, add(answer["hydraulics"]["delta_P_Pa"], 0.8))
    commanded = np.broadcast_to(case["flow_L_min"], n).astype(float)
    measured["FM-LPM"] = add(commanded, 0.0035)
    measured["FM-LPM"][commanded == 0] = 0
    for key in CURRENT_IDS:
        measured[key] = add(answer["electrical"]["branch_currents_S3_A"][key], 0.012)
    if historical:
        measured["TC-04"] += 1.35
        measured["TC-11"] += 1.35
        measured["FM-LPM"][commanded < 2.0] *= .92
    return {k: np.round(v, decimals=6).tolist() for k, v in measured.items()}


def historic_corrections(records):
    for record in records:
        if not record.case["kind"] == "pack" or record.stage >= 3:
            continue
        flow = np.broadcast_to(record.case["flow_L_min"], len(record.case["time_s"]))
        for index, time in enumerate(record.case["time_s"]):
            for sensor in ("TC-04", "TC-11", "FM-LPM"):
                value = record.observed[sensor][index]
                if sensor == "FM-LPM":
                    if not flow[index] < 2:
                        continue
                    revised = value / .92
                else:
                    revised = value - 1.35
                yield record.case["case_id"], time, sensor, value, revised


def public_measurements(record, root, *, split=True):
    top = root / record.label
    save(top / "case.json", record.case)
    if record.case["kind"] == "cell":
        fields = record.observed
        time = np.asarray(fields["time_s"])
        names = {"voltage_V": fields["electrical"]["cell_voltage_V"], "surface_C": fields["cell_T_surf_C"]["cell"]}
        if "m50" in record.tags:
            names["core_C"] = fields["cell_T_core_C"]["cell"]
        drive = np.interp(time, record.case["time_s"], record.case["current_A"])
        for label, values in names.items():
            write_csv(top / f"{label}.csv", ("time_s", label), zip(time, values))
        actual_source = DATA / record.source if record.source else None
        if actual_source:
            with actual_source.open() as source:
                rows = list(csv.DictReader(source))
            write_csv(top / "load.csv", ("time_s", "current_A"), ((row["time_s"], row["current_A"]) for row in rows))
        else:
            write_csv(top / "load.csv", ("time_s", "current_A"), zip(time, drive))
        return
    if split:
        for key, values in record.observed.items():
            write_csv(top / f"{key}.csv", ("time_s", key), zip(record.case["time_s"], values))
    else:
        write_csv(top / "signals.csv", ("time_s", *CHANNELS),
                  zip(record.case["time_s"], *(record.observed[key] for key in CHANNELS)))


def load_bank(folder, name):
    items = read_json(folder / name, max_bytes=55 * 1024 * 1024)
    return [Record(item["label"], item["stage"], item["case"], item["observed"],
                   tuple(item.get("tags", ())), item.get("source")) for item in items]
