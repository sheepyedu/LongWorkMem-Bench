"""Generate conformal control volumes for the cylinders and serpentine plate."""

import argparse
from collections import defaultdict
import json
from math import hypot
from pathlib import Path
import shutil
import subprocess

CELL_IDS = tuple(f"S{s}P{p}" for s in range(1, 7) for p in range(1, 5))
PITCH = 0.0265
RADIUS = 0.0105
BODY_LENGTH = 0.070
TIM_TOP = 0.009
FACE_VERTICES = ((0, 4, 7, 3), (1, 2, 6, 5), (0, 1, 5, 4),
                 (3, 7, 6, 2), (0, 3, 2, 1), (4, 5, 6, 7))
NEIGHBOURS = ((-1, 0, 0), (1, 0, 0), (0, -1, 0),
              (0, 1, 0), (0, 0, -1), (0, 0, 1))
CORNER_OFFSETS = ((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0),
                  (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1))


def centre(cell_id):
    column, row = int(cell_id[1]), int(cell_id[3])
    return ((column - 0.5) * PITCH, (row - 0.5) * PITCH, TIM_TOP + BODY_LENGTH / 2)


def foam_header(foam_type, name):
    return ("FoamFile\n{\n    version 2.0;\n    format ascii;\n"
            f"    class {foam_type};\n    object {name};\n}}\n\n")


def foam_list(path, foam_type, rows):
    path.write_text(foam_header(foam_type, path.name) + f"{len(rows)}\n(\n"
                    + "\n".join(rows) + "\n)\n", encoding="ascii")


def planes(resolution):
    px = tuple(PITCH * i / resolution for i in range(6 * resolution + 1))
    py = tuple(PITCH * i / resolution for i in range(4 * resolution + 1))
    layers = (0.0, 0.001, 0.002, 0.003, 0.004, 0.005, 0.006, 0.0075, TIM_TOP)
    axial = 2 * resolution
    pz = layers + tuple(TIM_TOP + BODY_LENGTH * i / axial for i in range(1, axial + 1))
    return px, py, pz


def region(x, y, z):
    if z < 0.0075:
        passage = 0.007 < y < 0.045 or 0.061 < y < 0.099
        bend = x > 0.139 and 0.007 < y < 0.099
        return "fluid" if 0.002 < z < 0.006 and (passage or bend) else "plate"
    column, row = int(x / PITCH) + 1, int(y / PITCH) + 1
    if hypot(x - (column - 0.5) * PITCH, y - (row - 0.5) * PITCH) > RADIUS:
        return None
    return "tim" if z < TIM_TOP else f"S{column}P{row}"


def define_mesh(case, resolution):
    if resolution not in range(4, 31):
        raise ValueError("Use between 4 and 30 horizontal divisions per cell pitch")
    px, py, pz = planes(resolution)
    grid, zones = {}, defaultdict(list)
    cell_geometry = defaultdict(list)
    for k in range(len(pz) - 1):
        z = (pz[k] + pz[k + 1]) / 2
        for j in range(len(py) - 1):
            y = (py[j] + py[j + 1]) / 2
            for i in range(len(px) - 1):
                x = (px[i] + px[i + 1]) / 2
                material = region(x, y, z)
                if material:
                    label = len(grid)
                    grid[i, j, k] = (label, material)
                    zones[material].append(label)
                    volume = (px[i + 1] - px[i]) * (py[j + 1] - py[j]) * (pz[k + 1] - pz[k])
                    cell_geometry[material].append((x, y, z, volume))
    points, internal, boundary = {}, [], defaultdict(list)
    for (i, j, k), (label, material) in grid.items():
        corners = []
        for di, dj, dk in CORNER_OFFSETS:
            slot = i + di, j + dj, k + dk
            corners.append(points.setdefault(slot, len(points)))
        for direction, ((di, dj, dk), verts) in enumerate(zip(NEIGHBOURS, FACE_VERTICES)):
            other = grid.get((i + di, j + dj, k + dk))
            face = tuple(corners[v] for v in verts)
            if other and label < other[0]:
                internal.append((face, label, other[0]))
            elif other is None:
                patch = "ambient"
                if material == "fluid" and direction == 0 and i == 0:
                    patch = "inlet" if (py[j] + py[j + 1]) / 2 < 2 * PITCH else "outlet"
                boundary[patch].append((face, label, None))
    internal.sort(key=lambda row: (row[1], row[2]))
    all_faces = internal + [row for rows in boundary.values() for row in rows]
    mesh = case / "constant" / "polyMesh"
    mesh.mkdir(parents=True, exist_ok=True)
    foam_list(mesh / "points", "vectorField", [
        f"({px[i]:.11g} {py[j]:.11g} {pz[k]:.11g})" for i, j, k in points
    ])
    foam_list(mesh / "faces", "faceList", [
        "4(" + " ".join(map(str, face)) + ")" for face, _, _ in all_faces
    ])
    foam_list(mesh / "owner", "labelList", [str(owner) for _, owner, _ in all_faces])
    foam_list(mesh / "neighbour", "labelList", [str(other) for _, _, other in internal])
    start = len(internal)
    patches = []
    for name, rows in boundary.items():
        patch_type = "wall" if name == "ambient" else "patch"
        patches.append(f"{name}\n{{\n type {patch_type};\n nFaces {len(rows)};\n startFace {start};\n}}")
        start += len(rows)
    foam_list(mesh / "boundary", "polyBoundaryMesh", patches)
    foam_list(mesh / "cellZones", "regIOobject", [
        f"{name}\n{{\n type cellZone;\n cellLabels List<label>\n{len(labels)}\n("
        + "\n".join(map(str, labels)) + "\n);\n}" for name, labels in sorted(zones.items())
    ])
    return {"resolution": resolution, "total_cells": len(grid), "zones": dict(zones),
            "centres_and_volumes": dict(cell_geometry),
            "inlet_area_m2": sum((py[j + 1] - py[j]) * (pz[k + 1] - pz[k])
                                 for (i, j, k), (_, name) in grid.items()
                                 if i == 0 and name == "fluid" and py[j] < 2 * PITCH)}


def utility(name, case, *args, timeout=180):
    command = shutil.which(name)
    if command is None:
        raise RuntimeError(f"OpenFOAM utility {name} is unavailable")
    transcript = case / (name + ".log")
    with transcript.open("w") as log:
        result = subprocess.run([command, "-case", str(case.resolve()), *args],
                                stdout=log, stderr=subprocess.STDOUT, timeout=timeout, check=False)
    messages = transcript.read_text()
    if result.returncode:
        raise RuntimeError(f"{name} exited {result.returncode}\n{messages[-3000:]}")
    return messages


def prepare(case, resolution=8):
    case = Path(case)
    (case / "system").mkdir(parents=True, exist_ok=True)
    (case / "system" / "controlDict").write_text(
        foam_header("dictionary", "controlDict") + "application chtMultiRegionFoam;\n"
        "startFrom startTime;\nstartTime 0;\nstopAt endTime;\nendTime 1;\n"
        "deltaT 1;\nwriteControl timeStep;\nwriteInterval 1;\n"
    )
    defaults = {
        "fvSchemes": "ddtSchemes {default Euler;}\n"
                     "gradSchemes {default Gauss linear;}\n"
                     "divSchemes {default none;}\n"
                     "laplacianSchemes {default Gauss linear corrected;}\n"
                     "interpolationSchemes {default linear;}\n"
                     "snGradSchemes {default corrected;}\n",
        "fvSolution": "solvers {}\n",
    }
    for dictionary, contents in defaults.items():
        path = case / "system" / dictionary
        if not path.exists():
            path.write_text(foam_header("dictionary", dictionary) + contents)
    info = define_mesh(case, resolution)
    solids = ["plate", "tim", *CELL_IDS]
    (case / "constant" / "regionProperties").write_text(
        foam_header("dictionary", "regionProperties")
        + "regions ( fluid (fluid) solid (" + " ".join(solids) + ") );\n"
    )
    utility("splitMeshRegions", case, "-cellZonesOnly", "-overwrite")
    return info


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("--resolution", type=int, default=8)
    args = parser.parse_args()
    description = prepare(args.case, args.resolution)
    print(json.dumps({"cells": description["total_cells"],
                      "regions": {name: len(labels) for name, labels in description["zones"].items()}}))
