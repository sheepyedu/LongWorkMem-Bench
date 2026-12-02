"""Compile geometric opportunities and energy intervals from the fixed Orekit lattice.
Geometry is sampled at 15 s. Candidates reserve the subinterval about a sample.
Conservative angular margins cover motion during that interval; boundary checks use
both bracketing samples. No visibility, eclipse or crosslink flag is randomly assigned.
"""

import argparse, json
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree
from .geometry import surface, STEP


def angles(p, v, point):
    zen = p / np.linalg.norm(p, axis=-1, keepdims=True)
    ray = point - p
    along = v - (zen * v).sum(-1, keepdims=True) * zen
    along /= np.linalg.norm(along, axis=-1, keepdims=True)
    cross = np.cross(along, zen)
    down = -(ray * zen).sum(-1)
    return np.rint(
        np.rad2deg(
            np.stack(
                [
                    np.arctan2((ray * cross).sum(-1), down),
                    np.arctan2((ray * along).sum(-1), down),
                ],
                axis=-1,
            )
        )
        * 1000
    ).astype(np.int32)


def contiguous(ids):
    return np.flatnonzero(np.r_[True, ids[1:] != ids[:-1]])


def compile_atlas(root):
    meta = json.loads((root / "catalog.json").read_bytes())
    with np.load(root / "ephemeris.npz") as z:
        xyz = z["ecef"].astype(float)
        sun = z["sun"]
    sats, ticks, _ = xyz.shape
    radii = np.linalg.norm(xyz, axis=2)
    norm = xyz / radii[:, :, None]
    velocity = np.gradient(xyz, axis=1)
    bodies = meta["targets"] + meta["stations"]
    nc = len(meta["targets"])
    pts, up = surface([b["lon"] for b in bodies], [b["lat"] for b in bodies])
    tree = cKDTree(up)
    images = []
    links = []
    power = []
    for sat in range(sats):
        pos = xyz[sat]
        eclipsed = ((pos * sun).sum(-1) < 0) & (
            np.linalg.norm(np.cross(pos, sun), axis=1) < 6378137
        )
        # Ten charge levels approximate incidence on tracking solar panels. Each
        # interval has constant power, making integration at every breakpoint exact.
        incidence = (pos * sun).sum(-1) / radii[sat]
        levels = np.where(
            eclipsed, 0, np.clip(np.rint(7 + 3 * incidence), 2, 10)
        ).astype(int)
        for at in contiguous(levels):
            power.append((sat, at * STEP, levels[at]))
        near = cKDTree(norm[sat]).sparse_distance_matrix(
            tree, 0.48, output_type="ndarray"
        )
        ix = near["i"]
        obj = near["j"]
        valid = (ix > 0) & (ix < ticks - 1)
        ix = ix[valid]
        obj = obj[valid]
        for group in ("image", "ground"):
            take = obj < nc if group == "image" else obj >= nc
            if group == "image" and meta["fleet"][sat]["shell"] == 4:
                continue
            t = ix[take]
            j = obj[take]
            ok = np.ones(len(t), bool)
            for off in (-1, 0, 1):
                p = pos[t + off]
                ray = p - pts[j]
                slant = np.linalg.norm(ray, axis=1)
                elev = (up[j] * ray).sum(-1) / slant
                aim = (norm[sat, t + off] * ray).sum(-1) / slant
                if group == "image":
                    ok &= (aim > np.cos(np.radians(48))) & (elev > 0.12)
                    if meta["fleet"][sat]["shell"] != 2:
                        ok &= (up[j] * sun[t + off]).sum(-1) > np.sin(np.radians(8))
                else:
                    ok &= elev > np.sin(np.radians(8))
            t, j = t[ok], j[ok]
            if not len(t):
                continue
            if group == "image":
                # Preserve a peak-elevation opportunity from every pass.
                order = np.lexsort((t, j))
                t, j = t[order], j[order]
                starts = np.flatnonzero(
                    np.r_[True, (j[1:] != j[:-1]) | (np.diff(t) > 1)]
                )
                inds = (starts + np.r_[starts[1:] - 1, len(t) - 1]) // 2
                t, j = t[inds], j[inds]
            else:
                # 30-second transmission opportunities within each physical pass.
                take = (t % 2) == 0
                t, j = t[take], j[take]
            attitude = angles(pos[t], velocity[sat, t], pts[j])
            data = np.column_stack(
                (
                    np.full(len(j), sat),
                    j if group == "image" else j - nc,
                    t * STEP,
                    attitude,
                )
            ).astype(np.int32)
            (images if group == "image" else links).append(data)
    cross = []
    relays = np.array([i for i, s in enumerate(meta["fleet"]) if s["shell"] == 4])
    for ti in range(2, ticks - 1, 4):
        p = xyz[:, ti]
        delta = p[relays][None, :, :] - p[:, None, :]
        ds = (delta * delta).sum(-1)
        closest = np.clip(-(p[:, None, :] * delta).sum(-1) / np.maximum(ds, 1), 0, 1)
        valid = (
            (
                np.linalg.norm(p[:, None, :] + closest[:, :, None] * delta, axis=2)
                > 6478137
            )
            & (ds > 1)
            & (ds < 6_000_000**2)
        )
        ranks = np.argsort(np.where(valid, ds, np.inf), axis=1)[:, :2]
        for rank in ranks.T:
            s = np.flatnonzero(valid[np.arange(sats), rank])
            dest = relays[rank[s]]
            if not len(s):
                continue
            tx = angles(p[s], velocity[s, ti], p[dest])
            rx = angles(p[dest], velocity[dest, ti], p[s])
            cross.append(
                np.column_stack((s, dest, np.full(len(s), ti * STEP), tx, rx)).astype(
                    np.int32
                )
            )
    arrays = dict(
        image=np.concatenate(images),
        ground=np.concatenate(links),
        cross=np.concatenate(cross),
        power=np.asarray(power, np.int32),
    )
    np.savez_compressed(root / "contacts.npz", **arrays)
    print({k: len(v) for k, v in arrays.items()}, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("directory", type=Path)
    compile_atlas(p.parse_args().directory)
