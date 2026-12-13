"""Finite-volume face ledgers reconstructed from OpenFOAM mesh and field files."""

import re

import numpy as np

from .foam import read_field


def entries(path):
    raw = path.read_text(encoding="ascii")
    match = re.search(r"\n\s*(\d+)\s*\(\s*\n(.*?)\n\s*\)", raw, re.S)
    if not match:
        raise ValueError(f"No ASCII field list in {path.name}")
    return int(match[1]), match[2]


def patch_geometry(case, info):
    geometry = {}
    for region, cells in info["centres_and_volumes"].items():
        directory = case / "constant" / region / "polyMesh"
        count, raw = entries(directory / "points")
        points = np.fromstring(raw.replace("(", " ").replace(")", " "), sep=" ").reshape(count, 3)
        _, raw = entries(directory / "faces")
        faces = np.array([tuple(map(int, face.split())) for face in re.findall(r"\d+\(([^)]+)\)", raw)])
        _, raw = entries(directory / "owner")
        cells_per_face = np.fromstring(raw, sep=" ", dtype=int)
        _, boundary = entries(directory / "boundary")
        centres = np.asarray(cells)[:, :3]
        geometry[region] = {}
        for name, definition in re.findall(r"(\w+)\s*\{([^}]+)\}", boundary):
            nfaces = int(re.search(r"\bnFaces\s+(\d+)", definition)[1])
            start = int(re.search(r"\bstartFace\s+(\d+)", definition)[1])
            if not nfaces:
                continue
            idx = np.arange(start, start + nfaces)
            vertices = points[faces[idx]]
            area_vector = np.cross(vertices, np.roll(vertices, -1, axis=1)).sum(axis=1) / 2
            area = np.linalg.norm(area_vector, axis=1)
            unit = area_vector / area[:, None]
            owners = cells_per_face[idx]
            distance = np.abs(np.sum((vertices.mean(axis=1) - centres[owners]) * unit, axis=1))
            if np.any(distance <= 0):
                raise ValueError("Nonpositive mesh boundary distance")
            geometry[region][name] = (owners, unit, area, distance)
    return geometry


def conductivities(thermal, liquid_k, region):
    if region == "fluid":
        return np.full(3, liquid_k)
    if region == "plate":
        return np.full(3, 167.0)
    if region == "tim":
        return np.full(3, thermal["tim_k_WmK"])
    radial = thermal["k_radial_WmK"]
    return np.asarray([radial, radial, thermal["k_axial_WmK"] if not thermal.get("isotropic") else radial])


def face_values(path, patch, count):
    values = read_field(path, patch)
    return np.broadcast_to(values, (count,))


def frame(case, stamp, geometry, thermal, fluid):
    _, _, cp, conductivity = fluid
    paths = case / stamp
    fluid_dir = paths / "fluid"
    heat = {"ambient": 0.0}
    links = {}
    for region, patches in geometry.items():
        tfile = paths / region / "T"
        temperature = read_field(tfile, "internalField")
        k = conductivities(thermal, conductivity, region)
        for name, (owner, normal, area, distance) in patches.items():
            if name in ("inlet", "outlet"):
                continue
            to = name.split("_to_")[-1]
            if name == "ambient" and (region == "fluid" or thermal["ambient_h_Wm2K"] <= 0):
                continue
            if name != "ambient" and {region, to} != {"plate", "fluid"}:
                continue
            try:
                patch_t = face_values(tfile, name, len(owner))
            except ValueError:
                # Zero-gradient temperature boundaries have no listed value.
                continue
            owner_t = np.full(len(owner), temperature[0]) if len(temperature) == 1 else temperature[owner]
            face_k = np.sum(normal**2 * k[None, :], axis=1)
            rate = float(np.sum((owner_t - patch_t) * area * face_k / distance))
            if name == "ambient":
                heat["ambient"] += rate
            else:
                links[region, to] = rate
    # Pre-start conditions have no solved flux. Do not manufacture a
    # mass-balance observation for this timestamp.
    pfile = fluid_dir / "phi"
    out_count = len(geometry["fluid"]["outlet"][0])
    tin = float(read_field(fluid_dir / "T", "inlet")[0])
    if not pfile.exists() and float(stamp) == 0:
        return 0.0, 0.0, tin, 0.0, 0.0, 0.0, 0.0
    incoming = -face_values(pfile, "inlet", len(geometry["fluid"]["inlet"][0]))
    outgoing = face_values(pfile, "outlet", out_count)
    try:
        tout = face_values(fluid_dir / "T", "outlet", out_count)
    except ValueError:
        owner = geometry["fluid"]["outlet"][0]
        interior = read_field(fluid_dir / "T")
        tout = np.full(out_count, interior[0]) if len(interior) == 1 else interior[owner]
    f_out = float(outgoing.sum())
    weighted_temperature = float(outgoing @ tout / f_out) if abs(f_out) > 1e-8 else float(tout.mean())
    advected = cp * (float(outgoing @ (tout - tin)) + (f_out - float(incoming.sum())) * (tin - 273.15))
    plate, liquid = links.get(("plate", "fluid"), 0.0), links.get(("fluid", "plate"), 0.0)
    return float(incoming.sum()), f_out, weighted_temperature, advected, heat["ambient"], abs(plate + liquid), abs(plate) + abs(liquid)
