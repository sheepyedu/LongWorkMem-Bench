"""Independent little-endian AERO3D_V1 reader and mesh geometry.

Count bounds are checked before slices or NumPy allocations. Boundary faces
point out of the owner. An interior face has one stored orientation.
"""

from dataclasses import dataclass
from pathlib import Path
import struct

import numpy as np

MESH_MAGIC = b"AEROMSH1"
FIELD_MAGIC = b"AERO3D_V1\0\0\0"
OUTSIDE = 2**32 - 1
TRACE = np.dtype([("flow", "<f8"), ("mass", "<f8"), ("linear", "<f8"), ("work", "<u4")])
SECTIONS = {
    1: ("cell", 1), 2: ("face", 1), 3: ("cell", 1), 4: ("cell", 3),
    5: ("face", 1), 6: ("face", 3), 7: ("face", 1), 8: ("cell", 1),
    9: ("face", 3),
}

MAX_FILE_BYTES = 512 * 1024**2


@dataclass
class Mesh:
    points: np.ndarray
    ids: np.ndarray
    owner: np.ndarray
    neighbor: np.ndarray
    patch: np.ndarray
    offsets: np.ndarray
    nodes: np.ndarray

    @property
    def nc(self):
        return len(self.ids)

    @property
    def nf(self):
        return len(self.owner)

    def face(self, i):
        return self.nodes[self.offsets[i]:self.offsets[i + 1]]

    def write(self, path: Path):
        with path.open("wb") as out:
            write_mesh(out, self)


@dataclass
class Field:
    mesh: Mesh
    values: np.ndarray
    sections: dict[int, np.ndarray]
    trace: np.ndarray


@dataclass
class Geometry:
    face_center: np.ndarray
    surface: np.ndarray
    cell_center: np.ndarray
    volume: np.ndarray

    @property
    def measure(self):
        return np.linalg.norm(self.surface, axis=1)


class Cursor:
    def __init__(self, content):
        self.content = memoryview(content)
        self.position = 0

    def take(self, width):
        end = self.position + width
        if width < 0 or end > len(self.content):
            raise ValueError("truncated binary object")
        data = self.content[self.position:end]
        self.position = end
        return data

    def unpack(self, fmt):
        return struct.unpack(fmt, self.take(struct.calcsize(fmt)))

    def array(self, count, dtype, components=1):
        dtype = np.dtype(dtype)
        array = np.frombuffer(self.take(dtype.itemsize * count * components), dtype)
        return array if components == 1 else array.reshape(count, components)

    def done(self):
        if len(self.content) != self.position:
            raise ValueError("trailing bytes")


def _file(path):
    path = Path(path)
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("binary object exceeds the file-size bound")
    with path.open("rb") as inp:
        raw = inp.read(MAX_FILE_BYTES + 1)
    if len(raw) > MAX_FILE_BYTES:
        raise ValueError("binary object exceeds the file-size bound")
    return Cursor(raw)


def _mesh(cursor):
    if cursor.take(8) != MESH_MAGIC:
        raise ValueError("unexpected mesh signature")
    npnt, nc, nf, reserved = cursor.unpack("<4I")
    if reserved or not (4 <= npnt <= 4_000_000 and 1 <= nc <= 2_000_000 and 4 <= nf <= 10_000_000):
        raise ValueError("invalid mesh header")
    points = cursor.array(npnt, "<f8", 3)
    ids = cursor.array(nc, "<u8", 2)
    if (not np.isfinite(points).all() or np.any(ids[:, 0] == 0) or
            np.any(ids[:, 0] == ids[:, 1]) or len(np.unique(ids[:, 0])) != nc):
        raise ValueError("bad vertex coordinate or cell ID")
    if len(cursor.content) - cursor.position < nf * 28:
        raise ValueError("truncated mesh faces")
    owners = np.empty(nf, dtype=np.int64)
    neighbors = np.empty_like(owners)
    patches = np.empty_like(owners)
    offsets = np.zeros(nf + 1, dtype=np.int64)
    rows = []
    for i in range(nf):
        a, b, p, n = cursor.unpack("<4I")
        if a >= nc or a == b or (b != OUTSIDE and b >= nc) or (b == OUTSIDE) != (p != 0):
            raise ValueError("bad face incidence")
        if not 3 <= n <= 32:
            raise ValueError("bad face size")
        rows.append(cursor.array(n, "<u4"))
        owners[i], neighbors[i], patches[i] = a, (-1 if b == OUTSIDE else b), p
        offsets[i + 1] = offsets[i] + n
    nodes = np.concatenate(rows)
    if np.any(nodes >= npnt):
        raise ValueError("bad face vertex")
    deg = np.bincount(np.concatenate([owners, neighbors[neighbors >= 0]]), minlength=nc)
    if np.any(deg < 4):
        raise ValueError("broken cell shell")
    return Mesh(points, ids, owners, neighbors, patches, offsets, nodes)


def read_mesh(path):
    data = _file(path)
    mesh = _mesh(data)
    data.done()
    return mesh


def write_mesh(out, mesh):
    out.write(MESH_MAGIC)
    out.write(struct.pack("<4I", len(mesh.points), mesh.nc, mesh.nf, 0))
    out.write(np.asarray(mesh.points, dtype="<f8").tobytes())
    out.write(np.asarray(mesh.ids, dtype="<u8").tobytes())
    for i, (a, b, p) in enumerate(zip(mesh.owner, mesh.neighbor, mesh.patch)):
        nodes = np.asarray(mesh.face(i), dtype="<u4")
        out.write(struct.pack("<4I", a, OUTSIDE if b < 0 else b, p, len(nodes)))
        out.write(nodes.tobytes())


def read_field(path):
    return _read_field(_file(path))


def read_field_bytes(content):
    if len(content)>MAX_FILE_BYTES:
        raise ValueError("binary object exceeds the file-size bound")
    return _read_field(Cursor(content))


def _read_field(cursor):
    if cursor.take(12) != FIELD_MAGIC:
        raise ValueError("unexpected field signature")
    ns, nt, reserved = cursor.unpack("<3I")
    if reserved or ns > 128 or nt > 1_000_000:
        raise ValueError("invalid field header")
    mesh = _mesh(cursor)
    values = cursor.array(5 * mesh.nc, "<f8").reshape(5, mesh.nc)
    if not np.isfinite(values).all():
        raise ValueError("non-finite state")
    sections = {}
    for _ in range(ns):
        key, count = cursor.unpack("<2I")
        if not key or key in sections or count > 30_000_000:
            raise ValueError("invalid field section")
        values_section = cursor.array(count, "<f8")
        if key <= 10 and not np.isfinite(values_section).all():
            raise ValueError("non-finite extension")
        if key in SECTIONS:
            location, width = SECTIONS[key]
            size = mesh.nc if location == "cell" else mesh.nf
            if count != size * width:
                raise ValueError("invalid extension shape")
            if width > 1:
                values_section = values_section.reshape(size, width)
        sections[key] = values_section
    trace = cursor.array(nt, TRACE)
    cursor.done()
    if any(np.any(~np.isfinite(trace[k]) | (trace[k] < 0)) for k in ("flow", "mass", "linear")):
        raise ValueError("invalid flow history")
    return Field(mesh, values, sections, trace)


def write_field(path, field):
    with Path(path).open("wb") as out:
        out.write(FIELD_MAGIC)
        out.write(struct.pack("<3I", len(field.sections), len(field.trace), 0))
        write_mesh(out, field.mesh)
        out.write(np.asarray(field.values, dtype="<f8").tobytes())
        for key, values in field.sections.items():
            out.write(struct.pack("<2I", key, values.size))
            out.write(np.asarray(values, dtype="<f8").tobytes())
        out.write(np.asarray(field.trace, dtype=TRACE).tobytes())


def _sum(index, values, count):
    if values.ndim == 1:
        return np.bincount(index, values, minlength=count)
    return np.stack([np.bincount(index, component, minlength=count) for component in values.T], axis=1)


def incidence_sum(mesh, values):
    interior = mesh.neighbor >= 0
    return (_sum(mesh.owner, values, mesh.nc) -
            _sum(mesh.neighbor[interior], values[interior], mesh.nc))


def geometry(mesh):
    size = np.diff(mesh.offsets)
    group = np.repeat(np.arange(mesh.nf), size)
    successors = np.arange(1, len(group) + 1)
    successors[mesh.offsets[1:] - 1] = mesh.offsets[:-1]
    p = mesh.points[mesh.nodes]
    q = p[successors]
    middle = _sum(group, p, mesh.nf) / size[:, None]
    base = middle[group]
    area = np.cross(p - base, q - base) / 2
    norm = np.linalg.norm(area, axis=1)
    surface = _sum(group, area, mesh.nf)
    weight = _sum(group, norm, mesh.nf)
    if np.any(weight <= 0) or np.any(np.linalg.norm(surface, axis=1) <= 0):
        raise ValueError("degenerate face")
    face_center = _sum(group, (p + q + base) * norm[:, None] / 3, mesh.nf) / weight[:, None]

    # Use local cell origins. This keeps signed moments accurate on the
    # clustered near-wall layers and under translations in the blind meshes.
    interior = mesh.neighbor >= 0
    centers = (_sum(mesh.owner, middle, mesh.nc) +
               _sum(mesh.neighbor[interior], middle[interior], mesh.nc))
    count = np.bincount(np.r_[mesh.owner, mesh.neighbor[interior]], minlength=mesh.nc)
    origin = centers / count[:, None]
    a = mesh.owner[group]
    b = mesh.neighbor[group]
    def part(which, mask, sign):
        root = origin[which]
        p0, q0, b0 = p[mask] - root, q[mask] - root, base[mask] - root
        vol = sign * np.einsum("ij,ij->i", np.cross(p0, q0), b0) / 6
        moment = (p0 + q0 + b0) * vol[:, None] / 4
        return _sum(which, vol, mesh.nc), _sum(which, moment, mesh.nc)
    v1, m1 = part(a, slice(None), 1)
    v2, m2 = part(b[b >= 0], b >= 0, -1)
    volume = v1 + v2
    if np.any(~np.isfinite(volume) | (volume <= 0)):
        raise ValueError("non-positive cell volume")
    closure = incidence_sum(mesh, surface)
    if np.max(np.linalg.norm(closure, axis=1) / volume ** (2 / 3)) > 1e-8:
        raise ValueError("open cell surface")
    return Geometry(face_center, surface, origin + (m1 + m2) / volume[:, None], volume)
