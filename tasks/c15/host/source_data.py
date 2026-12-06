"""Freeze measured slices from the named, licensed source members.

Use the root of selected, decompressed originals as ``--sources``. Public and
held-out channel assignments are made separately by the host when assembling releases.
"""

import argparse
import csv
from hashlib import file_digest
import json
from pathlib import Path
import re

import numpy as np

from .scenes import DATA

RECORDS = {
    "warwick": {"title": "Raw and processed data from LG Chem INR21700-M50 cells",
                "authors": "Begum Gulsoy and James Marco, University of Warwick",
                "doi": "10.17632/bf6fksxpp2.2", "license": "CC BY 4.0",
                "url": "https://data.mendeley.com/datasets/bf6fksxpp2/2",
                "archive_sha256": "973ccb4fc2ba171f57d71090c8b9de942fba9274cb88abb8115786e4601c0844"},
    "hg2": {"title": "LG 18650HG2 Li-ion Battery Data",
            "authors": "Phillip Kollmeyer, Carlos Vidal, Mina Naguib and Michael Skells",
            "doi": "10.17632/cp3473x7xv.3", "license": "CC BY 4.0",
            "url": "https://data.mendeley.com/datasets/cp3473x7xv/3"},
    "aging": {"title": "LG M50T battery degradation dataset",
              "authors": "Naomi Kirkaldy and colleagues, Imperial College London",
              "doi": "10.5281/zenodo.10637534", "license": "CC BY 4.0",
              "url": "https://zenodo.org/records/10637534",
              "archive_md5": "99083707bc7a24e72d9865abac19ce50"},
    "basecooled": {"title": "Data for a study of the effects of battery cell cooling modalities",
                   "doi": "10.5281/zenodo.6421061", "license": "CC BY 4.0",
                   "url": "https://zenodo.org/records/6421061",
                   "archive_md5": "6c447759755ea0d184050c49e4a2687a"},
    "glycol": {"title": "Engineering and Operating Guide for DOWTHERM SR-1",
               "authors": "Dow Chemical Company", "tables": [11, 15, 19, 23],
               "url": "https://www.magnumsolvent.com/productdata/Product%20Literature/Heat%20Transfer%20Fluids/Engineering%20%26%20Operating%20Guide%20-%20DOWTHERM%20SR-1.pdf"},
}
CHANNELS = ("time_s", "current_A", "voltage_V", "surface_C", "core_C")


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def write_csv(path, columns, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as dest:
        writer = csv.writer(dest, lineterminator="\n")
        writer.writerow(columns)
        for row in rows:
            writer.writerow([format(float(item), ".9g") if isinstance(item, (float, np.floating)) else item
                             for item in row])


def seconds(raw):
    h, m, s = raw.split(":")
    return 3600 * int(h) + 60 * int(m) + float(s)


def hg2(path):
    samples = []
    with path.open(encoding="utf-8-sig", errors="strict", newline="") as source:
        columns = next(row for row in source if row.startswith("Time Stamp,")).strip().split(",")
        reader = csv.DictReader(source, fieldnames=columns)
        units = next(reader)
        if (units["Current"], units["Voltage"], units["Temperature"]) != ("[A]", "[V]", "[C]"):
            raise ValueError(f"Unexpected source units in {path.name}")
        first = None
        for row in reader:
            if row["Status"] != "TABLE" or not all(row[key] for key in ("Prog Time", "Current", "Voltage", "Temperature")):
                continue
            first = seconds(row["Prog Time"]) if first is None else first
            elapsed = seconds(row["Prog Time"]) - first
            if elapsed > 370:
                break
            samples.append((elapsed, -float(row["Current"]), float(row["Voltage"]), float(row["Temperature"])))
    return np.asarray(samples)


def first_per_bin(raw, step, limit):
    """Retain actual rows. The selected bin timestamp can differ from its edge."""
    raw = raw[np.isfinite(raw).all(axis=1)]
    raw = raw[np.argsort(raw[:, 0], kind="stable")]
    raw[:, 0] -= raw[0, 0]
    raw = raw[raw[:, 0] <= limit]
    _, indices = np.unique(np.floor((raw[:, 0] + 1e-9) / step), return_index=True)
    return raw[indices]


def dow_row(text, temp):
    rows = [line.split() for line in text.splitlines() if re.match(rf"\s*{temp}\s+\d", line)]
    if len(rows) != 1:
        raise ValueError(f"Invalid Dow table row {temp}")
    # Frozen subzero rows omit the invalid, lower-concentration columns.
    # Counting from 90% at the right leaves the 50%-by-volume column fixed.
    return float(rows[0][-5])


def glycol(pdf, output):
    from pypdf import PdfReader

    pages = PdfReader(pdf).pages
    order = ((19, "Densities", 1), (23, "Viscosities", .001),
             (31, "Specific Heat", 1000), (27, "Thermal Conductivity", 1))
    extracts = [(pages[page - 1].extract_text(extraction_mode="layout"), label, scale)
                for page, label, scale in order]
    for text, label, _ in extracts:
        if label not in text.splitlines()[0] or "SR-1" not in text[:250]:
            raise ValueError(f"Unexpected thermal property table {label}")
    rows = [(t, *(dow_row(text, t) * scale for text, _, scale in extracts)) for t in range(-20, 81, 5)]
    write_csv(output, ("temperature_C", "rho_kg_m3", "mu_Pa_s", "cp_J_kgK", "k_W_mK"), rows)


def ageing_member(path, output):
    label = re.search(r"cell ([A-H])", path.name)[1].lower()
    with path.open(newline="", encoding="utf-8-sig") as source:
        rows = csv.DictReader(source)
        if "Processed Data" in path.name:
            keep = ("Ageing Sets", "Ageing Cycles", "Age set av. temperature [°C]", "0.1s Resistance [Ohms]",
                    "C/10 Capacity [mA h]", "SoH", "LAM PE", "LAM NE_tot", "LLI")
            write_csv(output / f"{label}-chronology.csv", keep, ([row[key] for key in keep] for row in rows))
            return
        rate = re.search(r"Pulse (\S+) discharge", path.name)[1].lower().replace(".", "p")
        rpt = re.search(r" - (RPT\d+) - ", path.name)[1].lower()
        # Include the first pulse, first rest, and subsequent pulse onset.
        data = []
        start = None
        for item in rows:
            stamp = float(item["Time (s)"])
            start = stamp if start is None else start
            if stamp - start > 400:
                break
            data.append((stamp, -float(item["Current (mA)"]) / 1000, float(item["Voltage (V)"]),
                         float(item["Temperature (degC)"])))
        write_csv(output / f"{label}-{rpt}-{rate}.csv", CHANNELS[:-1], first_per_bin(np.array(data), 0.5, 400))


def basecooled_member(path, output):
    import h5py

    with h5py.File(path) as mat:
        ds = mat["data"]
        names = ["".join(chr(ch) for ch in mat[ref][...].ravel()) for ref in ds["celltemplabels"][...].ravel()]
        limits = ds["SS_T"][...].T
        steady = np.column_stack([limits, ds["Qnet"][...].ravel(), ds["SS_delT"][...].ravel()])
        write_csv(output / f"{path.stem.removeprefix('basecooled_')}-steady.csv",
                  ("logger_junction_C", "pos_clamp_C", "hot_top_C", "can_positive_C", "can_middle_C",
                   "can_negative_C", "cold_bottom_C", "neg_clamp_C", "tab_positive_C", "fin_cold_C",
                   "fin_hot_C", "tab_negative_cold_C", "tab_negative_hot_C", "insulating_fin_C", "ins_C",
                   "heat_net_W", "hot_cold_difference_C"), steady)
        sequence = ds["celltemps"]
        if sequence.shape[0] != len(names):
            raise ValueError("Unexpected thermal channel count")
        idx = np.arange(0, sequence.shape[1], 800)
        write_csv(output / f"{path.stem.removeprefix('basecooled_')}-selected.csv",
                  ("logger_sample", *names), np.column_stack([idx, sequence[:, idx].T]))


def warwick_windows(path):
    import h5py

    def label(node):
        return "".join(chr(code) for code in node[...].ravel())

    with h5py.File(path) as mat:
        mcos = mat["#subsystem#/MCOS"]
        columns = mat[mcos[0, 12]][...].ravel()
        names = [label(mat[ref]) for ref in mat[mcos[0, 17]][...].ravel()]
        expected = ("Step", "ProgTime", "Voltage_V_", "Current_A_", "Capacity_Ah_", "Time", "SurfTemp_C_", "CoreTemp_C_")
        indexes = {name: names.index(name) for name in expected}
        for specimen, name in enumerate(mat[mcos[0, 2]][...].ravel()):
            specimen_id = label(mat[name]).lower()

            def node(channel):
                return mat[mat[columns[indexes[channel]]][0, specimen]]

            elapsed = node("ProgTime")[0, ...]
            validate = (np.diff(elapsed[::100]) > 0).all()
            if not validate:
                raise ValueError(f"Unexpected electrical time ordering in {specimen_id}")
            step = node("Step")[0, ::1000]
            switch = np.flatnonzero(np.diff(step) != 0) + 1
            drive_start = round(float(elapsed[switch[2] * 1000]))
            soc_time = elapsed[::100]
            raw_amps = node("Current_A_")[0, ::100] / 1000
            net_Ah = np.concatenate(([0.0], np.cumsum(np.diff(soc_time) * (raw_amps[1:] + raw_amps[:-1]) / 7200)))
            charge_end = float(net_Ah[switch[1] * 10])
            for window, start in {"cc-start": 0, "cc-warm": 5100, "cv-end": 10400,
                                  "drive-a": drive_start + 18, "drive-b": drive_start + 650,
                                  "drive-c": drive_start + 1450, "recovery": drive_start + 2700}.items():
                thermal_index = np.arange(start * 10, (start + 480) * 10 + 1, 10)
                clock = node("Time")
                for offset in thermal_index[::120]:
                    mm, ss = label(mat[clock[0, offset]]).split(":")
                    second = (60 * int(mm) + float(ss)) % 3600
                    if abs((offset / 10) % 3600 - second) > 0.15:
                        raise ValueError(f"Temperature logger clock mismatch in {specimen_id} at {offset}")
                upper = np.searchsorted(elapsed, thermal_index / 10).clip(max=elapsed.size - 1)
                lower = np.maximum(0, upper - 1)
                knots = np.unique(np.concatenate([lower, upper]))
                if np.max(elapsed[upper] - elapsed[lower]) > 6:
                    raise ValueError(f"Electrical log gap in {specimen_id} {window}")
                capacity = float(np.interp(start, soc_time, net_Ah))
                soc = float(np.clip(0.99 - (charge_end - capacity) / 5.0, .05, .97))
                raw_current = np.interp(thermal_index / 10, elapsed[knots], node("Current_A_")[0, knots])
                # The workbook label calls this A. Confirm the export's actual
                # scale using the charge plateau and incremental capacity in mAh.
                if abs(float(node("Current_A_")[0, np.searchsorted(elapsed, 120)])) < 1000:
                    raise ValueError(f"Unexpected current scale in {specimen_id}")
                values = np.column_stack([thermal_index / 10 - start, -raw_current / 1000,
                                          np.interp(thermal_index / 10, elapsed[knots], node("Voltage_V_")[0, knots]),
                                          node("SurfTemp_C_")[0, thermal_index], node("CoreTemp_C_")[0, thermal_index]])
                yield f"warwick-{specimen_id}-{window}", values, {"specimen": specimen_id, "window": window,
                       "elapsed_start_s": start, "chamber_C": 25.0, "estimated_initial_soc": soc}


def record_entry(entries, source, product, output, meta):
    entries[product.relative_to(output).as_posix()] = {**meta, "source_member": source.name,
                                                       "source_sha256": digest(source), "sha256": digest(product)}


def freeze(sources, output=DATA):
    entries = {}
    output.mkdir(parents=True, exist_ok=True)
    warwick = sources / "LoadProfile_dataTable.mat"
    if warwick.is_file():
        checksum = digest(warwick)
        for name, raw, meta in warwick_windows(warwick):
            dest = output / "measured" / (name + ".csv")
            write_csv(dest, CHANNELS, raw)
            entries[dest.relative_to(output).as_posix()] = {**meta, "origin": "warwick", "source_member": warwick.name,
                "source_sha256": checksum, "sha256": digest(dest),
                "processing": "Original 0.1 s thermocouple logger at 1 s cadence, linear electrical clock join, raw mA to discharge-positive A"}
    for source in sorted(sources.glob("hg2_*.csv")):
        match = re.fullmatch(r"hg2_(n?\d+)degC_(\d+)_(LA92|US06|UDDS)\.csv", source.name)
        ambient = int(match[1].replace("n", "-"))
        name = f"hg2-{ambient}-{match[3].lower()}"
        dest = output / "measured" / f"{name}.csv"
        write_csv(dest, CHANNELS[:-1], first_per_bin(hg2(source), 1.0, 360))
        record_entry(entries, source, dest, output, {"origin": "hg2", "chamber_C": ambient,
                     "measurement_id": match[2], "processing": "First original TABLE row per 1 s, discharge sign positive"})
    for source in sorted(sources.glob("aging_Expt 4*.csv")):
        folder = output / "aging"
        previous = set(folder.glob("*.csv"))
        ageing_member(source, folder)
        added = set(folder.glob("*.csv")) - previous
        if not added:
            # The files are deterministic and this function also supports an existing output tree.
            name = re.search(r"cell ([A-H])", source.name)[1].lower()
            name += ("-chronology" if "Processed Data" in source.name else
                     "-" + re.search(r" - (RPT\d+) - ", source.name)[1].lower() + "-" +
                     re.search(r"Pulse (\S+) discharge", source.name)[1].lower().replace(".", "p"))
            added = {folder / (name + ".csv")}
        record_entry(entries, source, added.pop(), output, {"origin": "aging", "processing": "Selected original rows and columns, mA converted to A"})
    for source in sorted(sources.glob("basecooled_*.mat")):
        destination = output / "basecooled"
        basecooled_member(source, destination)
        for product in destination.glob(source.stem.removeprefix("basecooled_") + "-*.csv"):
            record_entry(entries, source, product, output, {"origin": "basecooled", "processing": "Selected logger samples and original steady-state MATLAB fields"})
    source = sources / "aging_Expt_4_DriveCycle.txt"
    if source.is_file():
        raw = np.loadtxt(source)
        target = output / "profiles/wltp-experiment4.csv"
        write_csv(target, ("time_s", "current_A"), zip(raw[:1801, 0], -raw[:1801, 1]))
        record_entry(entries, source, target, output, {"origin": "aging",
                     "processing": "First WLTP loop from the publisher's applied current script, positive discharge"})
    glycol_pdf = sources.parent / "thermal-property-pdf.raw"
    dest = output / "coolant_properties.csv"
    glycol(glycol_pdf, dest)
    record_entry(entries, glycol_pdf, dest, output, {"origin": "glycol", "processing": "Tables 11/15/19/23, 50% by volume, SI conversions"})
    (output / "source-lock.json").write_text(json.dumps({"datasets": RECORDS, "files": entries}, indent=2, sort_keys=True) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=DATA)
    args = parser.parse_args()
    freeze(args.sources, args.out)


if __name__ == "__main__":
    main()
