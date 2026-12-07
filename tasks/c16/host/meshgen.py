"""Published geometry reconstruction and topology-only SU2 conversion."""

from itertools import product
from pathlib import Path
import json
import math

import numpy as np

from .wire import Mesh

HEX = ((0, 1, 2, 3), (4, 5, 6, 7), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0))
TET = ((0, 1, 2), (0, 3, 1), (1, 3, 2), (2, 3, 0))
PRISM = ((0, 1, 2), (3, 4, 5), (0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5))
PYRAMID = ((0, 1, 2, 3), (0, 4, 1), (1, 4, 2), (2, 4, 3), (3, 4, 0))
TEMPLATES = {10: TET, 12: HEX, 13: PRISM, 14: PYRAMID}
NODE_COUNTS = {5: 3, 9: 4, 10: 4, 12: 8, 13: 6, 14: 5}


def make_mesh(points, elements, tags, shuffle=None):
    points = np.asarray(points, dtype=float)
    if shuffle is not None:
        order = np.random.default_rng(shuffle).permutation(len(elements))
    else:
        order = range(len(elements))
    incidence = {}
    xyz = points.tolist()

    def cross_dot(nodes, root):
        cx = cy = cz = 0.0
        vx = vy = vz = 0.0
        for a, b in zip(nodes, nodes[1:] + nodes[:1]):
            x, y, z = xyz[a]
            q, r, s = xyz[b]
            vx += y*s - z*r
            vy += z*q - x*s
            vz += x*r - y*q
            cx += x
            cy += y
            cz += z
        inv = 1 / len(nodes)
        return vx * (cx * inv - root[0]) + vy * (cy * inv - root[1]) + vz * (cz * inv - root[2])

    for i, original in enumerate(order):
        kind, cell = elements[original]
        center = points[cell, :].mean(axis=0)
        for side in TEMPLATES[kind]:
            nodes = tuple(cell[k] for k in side)
            key = tuple(sorted(nodes))
            old = incidence.get(key)
            if old is None:
                if cross_dot(nodes, center) < 0:
                    nodes = nodes[::-1]
                incidence[key] = [i, -1, nodes]
            elif old[1] >= 0:
                raise ValueError("nonmanifold input element")
            else:
                old[1] = i

    owner, neighbor, patches, indices = [], [], [], []
    offsets = [0]
    for key, (a, b, face) in incidence.items():
        if b < 0:
            patch = tags(key, points[list(face)].mean(axis=0)) if callable(tags) else tags.get(key)
            if not patch:
                raise ValueError(f"untagged exterior face {key}")
        else:
            patch = 0
        owner.append(a)
        neighbor.append(b)
        patches.append(patch)
        indices.extend(face)
        offsets.append(len(indices))
    ids = np.c_[np.arange(1, len(elements) + 1, dtype=np.uint64), np.zeros(len(elements), dtype=np.uint64)]
    return Mesh(points, ids, *map(np.asarray, (owner, neighbor, patches, offsets, indices)))


def cluster(n, extent=1.0, stretch=0.0):
    x = np.linspace(-1., 1., n + 1)
    if stretch:
        x = np.tanh(stretch * x) / math.tanh(stretch)
    return (1 + x) * extent / 2



def extrude(points, quads, levels, mapping):
    np2 = len(points)
    points3 = [mapping(level, p) for level in levels for p in points]
    elements = [(12, [k * np2 + i for i in q] + [(k + 1) * np2 + i for i in q])
                for k in range(len(levels) - 1) for q in quads]
    return points3, elements


def cylinder(level=1., *, square=False, skew=0., half_span=False):
    # Coordinates and probe positions in Schäfer & Turek Fig. 2/3.
    height = 0.41 if not square else 0.386
    cx, cy = (0.5, 0.20) if not square else (0.518, 0.171)
    length = 2.5
    size = 0.1 if not square else 0.111
    sides = max(5, round(14 * level))
    rings = max(4, round(13 * level))
    nz = max(4, round(20 * level / (2 if half_span else 1)))
    lo_x, hi_x = cx - .26, cx + .37
    corners = [(lo_x, 0), (hi_x, 0), (hi_x, height), (lo_x, height)]
    perimeter = []
    for p, q in zip(corners, corners[1:] + corners[:1]):
        for k in range(sides):
            t = k / sides
            perimeter.append(((1-t) * p[0] + t*q[0], (1-t) * p[1] + t*q[1]))
    n = len(perimeter)
    ring_points = []
    for k in range(rings + 1):
        fraction = (k / rings) ** 1.65
        for x, y in perimeter:
            dx, dy = x - cx, y - cy
            scale = size / 2 / (max(abs(dx), abs(dy)) if square else math.hypot(dx, dy))
            ring_points.append((cx + dx*(scale+(1-scale)*fraction), cy + dy*(scale+(1-scale)*fraction)))
    quads = []
    for k, j in product(range(rings), range(n)):
        a = k * n + j
        b = k * n + ((j + 1) % n)
        quads.append([a, b, b+n, a+n])
    for xend, side, count in [(0., 3, max(4, round(12*level))), (length, 1, max(5,round(37*level)))]:
        old = [n*rings + (side*sides+j) % n for j in range(sides + 1)]
        xold = ring_points[old[0]][0]
        for k in range(1, count+1):
            dist = (k/count)**1.5
            x = xold+(xend-xold)*dist
            new = list(range(len(ring_points),len(ring_points)+len(old)))
            ring_points.extend((x,ring_points[i][1]) for i in old)
            quads.extend([old[j],old[j+1],new[j+1],new[j]] for j in range(sides))
            old = new

    zmax = height / 2 if half_span else height
    z = cluster(nz, zmax, 1.05)
    def position(zz, p):
        x, y = p
        if skew and 0 < y < height and 0 < x < length and 0 < zz < zmax:
            radial = max(abs(x-cx),abs(y-cy)) if square else math.hypot(x-cx,y-cy)
            bump = min(1., max(0.,radial-size/2)/.06)
            displacement = skew * bump * math.sin(7 * x) * math.sin(math.pi*y/height)*math.sin(math.pi*zz/zmax)
            x += displacement
        return x, y, zz
    points, elements = extrude(ring_points, quads, z, position)
    def tag(key, p):
        x, y, zz = p
        if abs(x) < 1e-9:
            return 1
        if abs(x-length) < 1e-9:
            return 2
        if half_span and abs(zz-zmax) < 1e-9:
            return 5
        if min(y, height-y, zz, zmax-zz) < 1e-9:
            return 3
        return 4
    return make_mesh(points, elements, tag, shuffle=190 if square else None)


def bend_stations(angle, curvature, scale, ds):
    radius = curvature*scale
    length = radius * math.radians(angle)
    if ds < 0:
        return np.array((ds, 0., 0.)), np.array((1., 0., 0.)), np.array((0., -1., 0.))
    theta = min(ds,length)/radius
    tangent = np.array((math.cos(theta),math.sin(theta),0.))
    normal = np.array((math.sin(theta),-math.cos(theta),0.))
    center = np.array((radius*math.sin(theta),radius*(1-math.cos(theta)),0.))
    return center+max(0.,ds-length)*tangent,tangent,normal


def bend(level=1., *, angle=90., curvature=2.8, skew=0.):
    diameter = 0.048
    r = diameter / 2
    n = max(4,round(10*level))
    kmax = max(3,round(7*level))
    core = r * 0.49
    levels = np.linspace(-core,core,n+1)
    plane = [(x, y) for y in levels for x in levels]
    quads = [[j*(n+1)+i,j*(n+1)+i+1,(j+1)*(n+1)+i+1,(j+1)*(n+1)+i] for j,i in product(range(n),repeat=2)]
    wrap = [*range(n), *((n+1)*j+n for j in range(n)),
            *((n+1)*n+i for i in range(n,0,-1)), *((n+1)*j for j in range(n,0,-1))]
    old = wrap
    for k in range(1,kmax+1):
        t = 1 - (1-k/kmax) ** 1.4
        new = list(range(len(plane),len(plane)+len(wrap)))
        for i in wrap:
            x,y = plane[i]
            ratio = (1-t)+t*r/math.hypot(x,y)
            plane.append((x*ratio,y*ratio))
        for j,s in enumerate(new):
            i2 = (j+1)%len(new)
            quads.append([old[j],old[i2],new[i2],s])
        old = new
    arc = curvature*diameter*math.radians(angle)
    inlet_length, outlet_length = 5*diameter, 10*diameter
    axis = np.r_[np.linspace(-inlet_length,0.,max(6,round(20*level)),endpoint=False),
                  np.linspace(0.,arc,max(10,round(44*level)),endpoint=False),
                  np.linspace(arc,arc+outlet_length,max(7,round(28*level))+1)]
    stations = {s:bend_stations(angle,curvature,diameter,s) for s in axis}

    def position(s,p):
        center,tangent,outer = stations[s]
        x,y = p
        shear = skew * (1-(x*x+y*y)/(r*r)) * math.sin((s+inlet_length)*24)
        return center+outer*x+np.array([0,0,y])+shear*tangent
    points, elements = extrude(plane, quads, axis, position)
    last = (len(axis)-1) * len(plane)

    def tag(key, _):
        if key[-1] < len(plane):
            return 1
        if key[0] >= last:
            return 2
        return 3
    return make_mesh(points,elements,tag,shuffle=47 if angle > 90 else None)


def step(level=1., *, span=0.18, skew=0., half_span=True):
    h, s = 0.0052, 0.0049
    width = span/2 if half_span else span
    xn = np.linspace(0,1,max(11,round(55*level))+1)
    x = np.r_[np.linspace(-0.020,0,max(6,round(16*level)),endpoint=False),s*92*xn**1.65]
    lower = cluster(max(3,round(9*level)),s,.8)[:-1]
    upper = s + cluster(max(4,round(11*level)),h,.9)
    y = np.r_[lower,upper]
    zz = np.linspace(0,1,max(5,round(24*level/(1 if half_span else .58)))+1)
    z = width * (zz ** 1.85 if half_span else cluster(len(zz)-1,1,1.75))
    nx, ny, nz = len(x), len(y), len(z)
    def vertex(i,j,k):
        return (k*ny+j)*nx+i
    def position(a,b,c):
        shift = skew*math.sin(math.pi*b/(s+h))*math.sin(math.pi*c/width)*math.sin(a*23)
        if a <= 0 or b <= 0 or c <= 0 or c >= width:
            shift = 0
        return a, b+shift, c

    coords = [position(a,b,c) for c,b,a in product(z,y,x)]
    elems = []
    step_index = len(lower)
    for k,j,i in product(range(nz-1),range(ny-1),range(nx-1)):
        if x[i] < 0 and j < step_index:
            continue
        elems.append((12,[vertex(i,j,k),vertex(i+1,j,k),vertex(i+1,j+1,k),vertex(i,j+1,k),
                          vertex(i,j,k+1),vertex(i+1,j,k+1),vertex(i+1,j+1,k+1),vertex(i,j+1,k+1)]))
    def tag(_,p):
        a,b,c = p
        if abs(a-x[0]) < 1e-10:
            return 1
        if abs(a-x[-1]) < 1e-10:
            return 2
        if half_span and abs(c-width) < 1e-10:
            return 5
        if abs(b) < 1e-10 or abs(b-(s+h)) < 1e-10:
            return 4 if b < s else 6
        return 3
    return make_mesh(coords,elems,tag,shuffle=39 if span != 0.18 else None)


def su2(path, *, shuffle=None):
    """Convert topology and patch names, without importing a solver or solution."""
    with Path(path).open() as stream:
        def line():
            while s := stream.readline():
                s = s.partition("%")[0].strip()
                if s:
                    return s
            raise ValueError("unexpected end of SU2 mesh")

        def header(name):
            k, eq, v = line().partition("=")
            if not eq or k.strip() != name:
                raise ValueError(f"expected SU2 section {name}")
            return v.strip()

        if header("NDIME").split()[0] != "3":
            raise ValueError("expected a 3D SU2 mesh")
        count = int(header("NELEM").split()[0])
        cells = []
        for _ in range(count):
            kind, *row = map(int,line().split())
            cells.append((kind,row[:NODE_COUNTS[kind]]))
        points = []
        for _ in range(int(header("NPOIN").split()[0])):
            points.append(tuple(map(float,line().split()[:3])))
        markers = int(header("NMARK").split()[0])
        ids = {"FARFIELD": 2, "FAR": 2, "WING": 4, "SYMMETRY": 5, "SYMMETRY_FACE": 5,
               "UPPER_SIDE": 4, "LOWER_SIDE": 4, "TIP": 4, "WING3D": 4, "FARFIELD_BOUNDARY": 2}
        tags = {}
        for _ in range(markers):
            tag = ids[header("MARKER_TAG").upper()]
            for _ in range(int(header("MARKER_ELEMS").split()[0])):
                kind, *row = map(int,line().split())
                key = tuple(sorted(row[:NODE_COUNTS[kind]]))
                if tags.setdefault(key,tag) != tag:
                    raise ValueError("mesh faces have conflicting boundary markers")
    return make_mesh(points,cells,tags,shuffle)


def controls(steps, *, tolerance=4e-6, adapt_every=0, cfl=2.5, **overrides):
    return {"steps": steps, "tolerance": tolerance, "max_cells": 95_000,
            "adapt_every": adapt_every, "cfl": cfl, **overrides}


def case_config(kind, condition="public", **control):
    if kind == "cylinder":
        square = condition != "public"
        height, diam, re = (0.386,0.111,30.) if square else (0.41,0.1,20.)
        nu = 0.001
        bulk = re*nu/diam
        inlet = {"profile":"box","velocity":[bulk*2.25,0,0],
                 "center":[0,height/2,height/2],"radius1":height/2,"radius2":height/2}
        return {"physics":"incompressible","density":1.,"viscosity":nu,"velocity":[bulk,0,0],
                "patches":{"1":{"type":"inlet",**inlet},"2":{"type":"outlet"},"3":{"type":"no-slip"},
                           "4":{"type":"no-slip"},"5":{"type":"symmetry"}},
                "controls":controls(450,**control)}
    if kind == "bend":
        re = {"public":500.,"public-1093":1093.,"blind":800.}[condition]
        nu, d = 1.008e-6,.048
        bulk = re*nu/d
        return {"physics":"incompressible","density":1.,"viscosity":nu,"velocity":[bulk,0,0],
                "patches":{"1":{"type":"inlet"},"2":{"type":"outlet"},"3":{"type":"no-slip"}},
                "controls":controls(650,**control)}
    if kind == "step":
        re = {"public":648.,"public-397":397.,"blind":800.}[condition]
        nu,h,s = 1.5e-5,.0052,.0049
        u = re*nu/(2*h)
        return {"physics":"incompressible","density":1.,"viscosity":nu,"velocity":[u,0,0],
                "patches":{"1":{"type":"inlet","profile":"plane","velocity":[1.5*u,0,0],
                               "center":[0,s+h/2,0],"radius1":h/2},"2":{"type":"outlet"},
                           "3":{"type":"no-slip"},"4":{"type":"no-slip"},
                           "5":{"type":"symmetry"},"6":{"type":"no-slip"}},
                "controls":controls(900,**control)}
    if kind == "wing":
        mach, angle = (0.8395, 3.06) if condition == "public" else (0.817, 2.27)
        angle = math.radians(angle)
        u = mach*np.array([math.cos(angle),0,math.sin(angle)])
        nu = mach*.64607/(11.72e6)
        resolution = {"cfl": 18., "adapt_every": 0, "tolerance": 2e-6, **control}
        return {"physics":"compressible","density":1.,"viscosity":nu,"pressure":1/1.4,
                "gamma":1.4,"mach":mach,"velocity":u.tolist(),"turbulence_ratio":70.,
                "patches":{"2":{"type":"farfield"},"4":{"type":"no-slip"},"5":{"type":"symmetry"}},
                "controls":controls(850,**resolution)}
    raise ValueError(kind)


def emit(directory, sources, kind, condition="public", level=1., **control):
    directory = Path(directory)
    directory.mkdir(parents=True,exist_ok=True)
    if kind == "cylinder":
        mesh = cylinder(level,square=condition!="public",half_span=True)
    elif kind == "bend":
        mesh = bend(level,angle=90. if condition!="blind" else 180.,
                    curvature=2.8 if condition!="blind" else 3.35)
    elif kind == "step":
        mesh = step(level,span=0.18 if condition!="blind" else 0.144)
    elif kind == "wing":
        mesh = su2(Path(sources)/("m6-hexa.su2" if level <= 1 else "m6-refined.su2"),
                   shuffle=619 if condition=="blind" else None)
    else:
        raise ValueError(kind)
    mesh.write(directory/"grid.aero")
    config = case_config(kind,condition,**control)
    (directory/"physics.json").write_text(json.dumps(config, indent=2)+"\n")
    return mesh, config
