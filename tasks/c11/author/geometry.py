"""Build the civil OrbitCraft contact atlas from pinned EOS inputs and Orekit.

Author-side only. A checkout at SOURCE_REV is required. Store ECEF metres, actual
geocentric Sun directions, and the orbital-element manifest; no Java runs in the seat.
"""

import argparse
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import subprocess

import numpy as np

SOURCE_REV = "af994ce4d50f393405289b4f51518e8d388d310a"
SHELLS = [
    (520, 97.5, 14, "optical"),
    (580, 53, 12, "radar"),
    (480, 86, 8, "stereo"),
    (1100, 70, 6, "relay"),
]
STEP = 15
HORIZON = 43200


def manifest_fleet(elements):
    # Commission in balanced tranches. Every one of the 24 planes exists at opening.
    raw = []
    for sh, (alt, inc, size, role) in enumerate(SHELLS):
        for plane in range(6):
            source = elements[sorted(elements)[plane * 10]]
            for slot in range(size):
                raw.append(
                    dict(
                        shell=sh + 1,
                        plane=6 * sh + plane + 1,
                        slot=slot + 1,
                        altitude=alt,
                        inclination=inc,
                        role=role,
                        source_e=float(source[2]),
                        argp=float(source[4]),
                        raan=(source[5] + 60 * plane + sh * 11) % 360,
                        anomaly=(
                            source[6] + 360 * slot / size + plane * 360 / (size * 6)
                        )
                        % 360,
                        commission_order=(slot + 0.5) / size,
                    )
                )
    raw.sort(key=lambda r: (r["commission_order"], r["plane"]))
    for i, r in enumerate(raw):
        del r["commission_order"]
        r["id"] = i
    return raw


def coordinates(eos):
    cities = {}
    for f in sorted((eos / "input/cities_data").glob("cities_*.json")):
        cities.update(json.loads(f.read_bytes()))

    def spread(candidates, n, used):
        # Farthest-point sampling in unit-vector geometry, deterministic ties.
        names = sorted(k for k in candidates if k not in used)
        scored = lambda name: min(
            (1 - float(unit(*cities[name]) @ unit(*cities[u])) for u in used), default=1
        )
        selected = []
        for _ in range(n):
            winner = max(names, key=scored)
            used.add(winner)
            names.remove(winner)
            selected.append(winner)
        return selected

    used = set()
    sets = [
        ("high-latitude", 8, [k for k, (x, y) in cities.items() if abs(y) >= 62]),
        ("regional", 18, [k for k, (x, y) in cities.items() if 15 < abs(y) < 61]),
        ("rain-service", 8, [k for k, (x, y) in cities.items() if abs(y) < 10]),
        ("commercial", 8, list(cities)),
    ]
    stations = []
    for kind, n, pool in sets:
        for city in spread(pool, n, used):
            i = len(stations)
            lon, lat = cities[city]
            stations.append(
                dict(
                    id=i,
                    name=city,
                    lon=lon,
                    lat=lat,
                    kind=kind,
                    net=i % 5,
                    antennas=2 + i % 3 if kind == "high-latitude" else 1 + i % 2,
                )
            )
    return cities, stations


def unit(lon, lat):
    x, y = map(math.radians, (lon, lat))
    return np.array((math.cos(x) * math.cos(y), math.sin(x) * math.cos(y), math.sin(y)))


def surface(lons, lats):
    """WGS84 zero-altitude surface and geodetic vertical."""
    lon, lat = np.radians(lons), np.radians(lats)
    normals = np.column_stack(
        (np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat))
    )
    e2 = 6.6943799901413165e-3
    radii = 6378137 / np.sqrt(1 - e2 * np.sin(lat) ** 2)
    return normals * radii[:, None] * [1, 1, 1 - e2], normals


def generate(eos, output):
    import jdk4py, orekit_jpype

    os.environ["JAVA_HOME"] = str(jdk4py.JAVA_HOME)
    orekit_jpype.initVM()
    from java.io import File
    from org.orekit.data import DataContext, ZipJarCrawler
    from org.orekit.utils import Constants, IERSConventions
    from org.orekit.frames import FramesFactory
    from org.orekit.bodies import CelestialBodyFactory
    from org.orekit.time import AbsoluteDate, TimeScalesFactory
    from org.orekit.orbits import KeplerianOrbit, PositionAngleType
    from org.orekit.propagation.analytical import KeplerianPropagator

    rev = subprocess.check_output(
        ["git", "-C", str(eos), "rev-parse", "HEAD"], text=True
    ).strip()
    if rev != SOURCE_REV:
        raise ValueError("Wrong EOS-Bench input revision")
    file = eos / "utils/orekit-data.zip"
    DataContext.getDefault().getDataProvidersManager().addProvider(
        ZipJarCrawler(File(str(file.resolve())))
    )
    epoch = AbsoluteDate(2025, 11, 18, 12, 0, 0.0, TimeScalesFactory.getUTC())
    ecef = FramesFactory.getITRF(IERSConventions.IERS_2010, True)
    inertial = FramesFactory.getEME2000()
    dates = [epoch.shiftedBy(float(t)) for t in range(0, HORIZON + 1, STEP)]
    transforms = [inertial.getStaticTransformTo(ecef, d) for d in dates]
    sun = np.array(
        [
            list(CelestialBodyFactory.getSun().getPosition(d, ecef).toArray())
            for d in dates
        ]
    )
    sun /= np.linalg.norm(sun, axis=1)[:, None]
    elements = json.loads((eos / "input/200_satellites.json").read_bytes())
    fleet = manifest_fleet(elements)
    cities, stations = coordinates(eos)
    xyz = np.zeros((len(fleet), len(dates), 3), np.int32)
    for i, s in enumerate(fleet):
        a = Constants.WGS84_EARTH_EQUATORIAL_RADIUS + s["altitude"] * 1000
        orbit = KeplerianOrbit(
            a,
            s["source_e"],
            *map(math.radians, (s["inclination"], s["argp"], s["raan"], s["anomaly"])),
            PositionAngleType.MEAN,
            inertial,
            epoch,
            Constants.WGS84_EARTH_MU,
        )
        prop = KeplerianPropagator(orbit)
        xyz[i] = np.rint(
            [
                list(tr.transformPosition(prop.getPosition(d, inertial)).toArray())
                for tr, d in zip(transforms, dates)
            ]
        )
    output.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(output / "ephemeris.npz", ecef=xyz, sun=sun, step=STEP)
    meta = dict(
        epoch="2025-11-18T12:00:00Z",
        step=STEP,
        horizon=HORIZON,
        crs="ITRF / IERS 2010",
        upstream=rev,
        orekit_data_sha256=sha256(file.read_bytes()).hexdigest(),
        derivation="EOS-Bench phase and eccentricity seeds; four fictional civilian orbital shells, WGS84 ground nodes at EOS city coordinates.",
        fleet=fleet,
        stations=stations,
        targets=[dict(name=k, lon=v[0], lat=v[1]) for k, v in sorted(cities.items())],
    )
    (output / "catalog.json").write_text(
        json.dumps(meta, ensure_ascii=False, separators=(",", ":")) + "\n"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("eos", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    generate(a.eos, a.output)
