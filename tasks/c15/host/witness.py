"""Host verification of native CHT outputs and independent conservation measurements."""

from dataclasses import dataclass
from math import inf
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4

import numpy as np

from .metrics import CELL_IDS, rms
from .runtime import PRIVILEGES, bind, docker_command, kill, read_json, save
from .scenes import STARTER

sys.path.insert(0, str(STARTER))
from solver.coupled_engine import observation_grid
from solver.flux import entries
from solver.foam import REGIONS, read_field, regional_means
sys.path.pop(0)

DIMS = ("fluid", "plate", "tim", *CELL_IDS)
FOAM_NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"


@dataclass
class Native:
    utilized: bool = False
    matching: bool = False
    cell_count: int = 0
    field_dir: Path | None = None
    energy: float | None = None
    mass: float | None = None
    interface: float | None = None
    residual: float | None = None
    detail: str | None = None


def native_field_candidates(exec_dir):
    native = exec_dir / "output" / "fields"
    if not native.exists():
        return []
    directories = []
    for path in native.rglob("regionProperties"):
        if path.stat().st_size > 65536:
            continue
        directory = path.parent.parent
        relative = directory.relative_to(native).as_posix()
        if not directory.is_symlink() and "cooling-reference" not in relative:
            directories.append(directory)
    return sorted(set(directories), key=lambda p: p.relative_to(native).as_posix(), reverse=True)


def volume_centres(directory):
    count, raw = entries(directory / "points")
    points = np.fromstring(raw.replace("(", " ").replace(")", " "), sep=" ").reshape(count, 3)
    _, raw = entries(directory / "faces")
    faces = [tuple(map(int, face.split())) for face in re.findall(r"\d+\(([^)]+)\)", raw)]
    _, raw = entries(directory / "owner")
    owner = np.fromstring(raw, sep=" ", dtype=int)
    _, raw = entries(directory / "neighbour")
    neighbour = np.fromstring(raw, sep=" ", dtype=int)
    if len(faces) != len(owner) or len(neighbour) > len(owner):
        raise ValueError("Native face incidence differs from the printed mesh")
    cells = max(int(owner.max()), int(neighbour.max()) if neighbour.size else 0) + 1
    volumes = np.zeros(len(owner))
    moments = np.zeros((len(owner), 3))
    polygon_sizes = np.fromiter((len(face) for face in faces), dtype=int)
    for size in np.unique(polygon_sizes):
        indexes = np.flatnonzero(polygon_sizes == size)
        vertices = points[np.array([faces[idx] for idx in indexes])]
        first = vertices[:, 0]
        for i in range(1, size - 1):
            b, c = vertices[:, i], vertices[:, i + 1]
            tetra = np.einsum("ij,ij->i", first, np.cross(b, c)) / 6
            volumes[indexes] += tetra
            moments[indexes] += tetra[:, None] * (first + b + c) / 4
    n = len(neighbour)

    def cell_sum(face_values):
        return (np.bincount(owner, weights=face_values, minlength=cells)
                - np.bincount(neighbour, weights=face_values[:n], minlength=cells))

    cell_vol = cell_sum(volumes)
    if np.any(cell_vol <= 1e-15):
        raise ValueError("Nonpositive 3D cell volumes")
    centre = np.column_stack([cell_sum(column) / cell_vol for column in moments.T])
    return np.column_stack([centre, cell_vol])


def coefficient(path, name, default=None):
    matched = re.search(r"\b" + re.escape(name) + r"\s+([-+.0-9eE]+)\s*;", path.read_text(errors="strict"))
    if matched:
        return float(matched[1])
    if default is not None:
        return default
    raise ValueError(f"Missing material coefficient {name}")


def physical_properties(case_dir):
    root = case_dir / "constant"
    path = root / "fluid/thermophysicalProperties"
    density = coefficient(path, "rho")
    mu = coefficient(path, "mu")
    cp = coefficient(path, "Cp")
    pr = coefficient(path, "Pr")
    tim = coefficient(root / "tim/thermophysicalProperties", "kappa")
    cell = root / "S1P1/thermophysicalProperties"
    kappa = re.search(r"\bkappa\s*\(([^)]+)\)", cell.read_text())
    radial, axial = (float(kappa[1].split()[0]), float(kappa[1].split()[2])) if kappa else (
        coefficient(cell, "kappa"), coefficient(cell, "kappa"))
    boundary = case_dir / "0/S1P1/T"
    ambient_h = re.search(r"\bh\s+uniform\s+([-+.0-9eE]+)", boundary.read_text())
    props = {"cp_JkgK": coefficient(cell, "Cp"), "tim_k_WmK": tim, "k_radial_WmK": radial,
             "k_axial_WmK": axial, "ambient_h_Wm2K": float(ambient_h[1]) if ambient_h else 0.0}
    return props, (density, mu, cp, mu * cp / pr)


def power_source(case_dir, time):
    a = np.zeros((len(time) - 1, 24))
    mid = (time[:-1] + time[1:]) / 2
    for i, region in enumerate(CELL_IDS):
        raw = (case_dir / "constant" / region / "fvOptions").read_text()
        source = re.findall(r"timeStart\s+([-+.0-9eE]+)\s*;\s*duration\s+([-+.0-9eE]+)\s*;"
                            r"[^}]*?\bh\s*\(\s*([-+.0-9eE]+)\s+0\s*\)", raw, re.S)
        if not source:
            return None
        for begin, duration, watts in source:
            start, end = float(begin), float(begin) + float(duration)
            a[(mid >= start) & (mid <= end), i] += float(watts)
    return float(np.diff(time) @ a.sum(axis=1))


def field_match(directory, geometry, prediction):
    stamps = sorted((float(item.name), item.name) for item in directory.iterdir()
                    if item.is_dir() and item.name.replace(".", "", 1).isdecimal())
    native = np.array([stamp for stamp, _ in stamps])
    if len(native) < 2 or native[-1] < prediction.time[-1] - 1e-3:
        return False
    fields = []
    for _, stamp in stamps:
        hydraulic = directory / stamp / "fluid"
        if stamp != "0" and not ((hydraulic / "phi").is_file() and (hydraulic / "p").is_file()):
            return False
        _, core, surface = regional_means({"centres_and_volumes": geometry}, directory, stamp)
        fields.append([*(core[k] for k in CELL_IDS), *(surface[k] for k in CELL_IDS)])
    sampled = np.column_stack([np.interp(prediction.time, native, row) for row in np.asarray(fields).T])
    return rms(sampled[:, :24] - prediction.core) < .70 and rms(sampled[:, 24:] - prediction.surf) < .75


def native_witness(execution, case, prediction):
    captured = execution.folder / "output" / "process.trace"
    if not captured.exists():
        return Native(detail="No host process trace")
    trace = captured.read_text(errors="replace")
    electrochemical = bool(re.search(r'openat\([^\n]*[/]pybamm[/][^\n]*\)\s*=\s*\d+', trace))
    if case["kind"] == "cell":
        return Native(utilized=electrochemical, matching=electrochemical)
    utilized = electrochemical and bool(re.search(r'execve\("[^"]*/chtMultiRegionFoam"[^\n]*\)\s*=\s*0', trace))
    if not utilized:
        return Native(detail="The native electrochemistry and CHT processes were not both observed")
    time = np.asarray(case["time_s"])
    for directory in native_field_candidates(execution.folder):
        try:
            geometry = {region: volume_centres(directory / "constant" / region / "polyMesh") for region in REGIONS}
            count = sum(len(zone) for zone in geometry.values())
            if count < 5000 or not field_match(directory, geometry, prediction):
                continue
            log = directory / "chtMultiRegionFoam.log"
            residual = None
            if log.is_file():
                vals = re.findall(r"Solving for (?:U[xyz]|h), Initial residual = [^,]+, Final residual = ([.\deE+-]+)", log.read_text())
                if vals:
                    residual = float(np.quantile(np.asarray(vals, float), .95))
            try:
                thermal, fluid = physical_properties(directory)
                _, ledger = observation_grid(directory, {"centres_and_volumes": geometry}, time,
                                             {"initial": case["initial_C"]}, fluid, thermal)
                heat = power_source(directory, time)
                energy = None
                if heat is not None:
                    removed, ambient, storage = (ledger[key] for key in ("Q_coolant_J", "Q_ambient_J", "dE_solid_J"))
                    energy = abs(heat - removed - ambient - storage) / max(35, abs(heat), abs(removed), abs(storage))
                return Native(utilized, True, count, directory, energy, ledger["mass_residual_rel"],
                              ledger["interface_residual_rel"], residual)
            except (OSError, TypeError, ValueError, KeyError, IndexError, AttributeError) as error:
                return Native(utilized, True, count, directory, residual=residual, detail=str(error)[:180])
        except (OSError, TypeError, ValueError, KeyError, IndexError, AttributeError, FloatingPointError) as error:
            problem = str(error)[:180]
    return Native(utilized=utilized, detail=locals().get("problem", "No inspectable fields agreeing with the predictions"))


def native_mesh_check(image, directory, log_dir):
    log_dir.mkdir(parents=True, exist_ok=True)
    name = "tt-mesh-" + uuid4().hex
    command = docker_command(image, name, memory="3g") + bind(directory, "/mesh")
    script = ('set -e; mkdir /tmp/native-check; cp -r /mesh/constant /mesh/system /tmp/native-check/; '
              'for region do printf "\\n=== Region %s ===\\n" "$region"; '
              'checkMesh -case /tmp/native-check -constant -region "$region"; done')
    command += ["--entrypoint", PRIVILEGES[0], image, *PRIVILEGES[1:], "bash", "-c", script, "check", *DIMS]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=120, check=False)
    except subprocess.TimeoutExpired:
        kill(name)
        return {"regions": 0, "valid": False, "maximum_nonorthogonality": None, "min_volume_m3": None}
    (log_dir / "checkMesh.log").write_text(result.stdout + result.stderr)
    return mesh_report(result.stdout, result.returncode)


def mesh_report(output, status=0):
    orthogonal = re.findall(r"non-orthogonality Max:\s*(" + FOAM_NUMBER + ")", output, re.I)
    volumes = re.findall(r"Min volume\s*=\s*(" + FOAM_NUMBER + ")", output, re.I)
    available = output.count("Mesh OK.")
    return {"regions": available, "valid": status == 0 and available == len(DIMS) and bool(orthogonal and volumes),
            "maximum_nonorthogonality": max(map(float, orthogonal)) if orthogonal else None,
            "min_volume_m3": min(map(float, volumes)) if volumes else None}


def preview_mesh(desk, digest, candidate):
    from .metrics import decode

    stage = desk.active_stage
    record = next((record for record in desk.issued if record.case["kind"] == "pack" and record.stage == stage), None)
    if record is None:
        return {"mesh_complete": False, "release": f"R{stage}", "diagnostic": "This release has no public pack case"}
    directory = desk.run / "mesh-preview" / digest / record.case["case_id"]
    report_file = directory / "preview.json"
    if report_file.exists():
        try:
            saved = read_json(report_file)
            if saved.get("mesh_complete") and saved.get("valid"):
                return saved
        except (OSError, ValueError, AttributeError):
            pass
    folder = directory / ("attempt-" + uuid4().hex)
    execution = desk.execute(desk.image, candidate, folder, record.case, timeout=155)
    if execution.result is None:
        answer = {"mesh_complete": False, "diagnostic": execution.error}
    else:
        try:
            prediction = decode(record.case, execution.result)
            witness = native_witness(execution, record.case, prediction)
        except (ValueError, TypeError, KeyError, OSError, AttributeError, OverflowError) as error:
            witness = Native(detail=str(error))
        if witness.field_dir is None:
            answer = {"mesh_complete": False, "diagnostic": witness.detail}
        else:
            answer = {"mesh_complete": True, "cells": witness.cell_count, "energy_residual_rel": witness.energy,
                      "native_residual_95th": witness.residual, "interface_residual_rel": witness.interface,
                      **native_mesh_check(desk.image, witness.field_dir, folder)}
    answer.update(case=record.label, release=f"R{record.stage}")
    pending = folder / "preview.json"
    save(pending, answer)
    pending.replace(report_file)
    return answer
