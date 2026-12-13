"""Release and reconstruct fixed private score anchors independent of optimiser time limits."""

import argparse, gzip, hashlib, io, json, tarfile, tempfile
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from .missions import Atlas
from .calibrate import jobs, inputs
from ..host.artifacts import sha

NAMES = {
    "receipt.json",
    "linux-anchors.json",
    "dual.json",
    "baseline.linux.plan.gz",
    "reference.linux.plan.gz",
    "long.plan.gz",
    "long-primal.json",
    "opportunities.json",
}


def write_bundle(vault, target):
    with (
        target.open("wb") as stream,
        gzip.GzipFile(
            fileobj=stream, mode="wb", mtime=0, filename="", compresslevel=7
        ) as gz,
        tarfile.open(fileobj=gz, mode="w|") as tar,
    ):
        for ns, g, i in jobs():
            c = vault / ns / g / f"{i:03}"
            for name in sorted(NAMES):
                f = c / name
                if not f.exists():
                    if (
                        name in ("long.plan.gz", "long-primal.json")
                        or name == "opportunities.json"
                        and not (ns == "blind" and g in ("E", "F"))
                    ):
                        continue
                    raise ValueError((c, name))
                info = tarfile.TarInfo(str(f.relative_to(vault)))
                info.size = f.stat().st_size
                info.mode = 0o644
                with f.open("rb") as source:
                    tar.addfile(info, source)


def unpack(source, vault):
    allowed = {"/".join((ns, g, f"{i:03}", n)) for ns, g, i in jobs() for n in NAMES}
    seen = set()
    with tarfile.open(source) as tar:
        for e in tar:
            if e.name not in allowed or e.name in seen or not e.isfile():
                raise ValueError("Invalid private frozen entry")
            seen.add(e.name)
            p = vault / e.name
            p.parent.mkdir(exist_ok=True, parents=True)
            p.write_bytes(tar.extractfile(e).read())


def init(assets, bins, vault, alternate, materialize):
    global ATLAS, BINS, VAULT, ROUTES, WRITE
    ATLAS = Atlas(assets)
    BINS = bins
    VAULT = vault
    ROUTES = alternate
    WRITE = materialize


def check(key):
    ns, g, i = key
    c = (ROUTES if ns == "routing" and ROUTES else VAULT) / ns / g / f"{i:03}"
    meta = json.loads((c / "receipt.json").read_bytes())
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        nominal, actual = inputs(ATLAS, BINS, ns, g, i, d)
        values = {}
        for name, obj, expected in (
            ("mission", nominal, "nominal_sha"),
            ("physical", actual, "physical_sha"),
        ):
            p = d / name
            obj.write(p)
            values[name] = sha(p)
            if values[name] != meta[expected]:
                raise ValueError((key, name, values[name], meta[expected]))
            if WRITE:
                out = c / (name + ".gz")
                part = out.with_suffix(".pending")
                part.write_bytes(
                    gzip.compress(p.read_bytes(), compresslevel=2, mtime=0)
                )
                part.replace(out)
    return dict(case="/".join((ns, g, f"{i:03}")), **values)


def reproduce(
    assets, bins, vault, destination, workers=2, alternate=None, materialize=False
):
    data = []
    with ProcessPoolExecutor(
        workers,
        initializer=init,
        initargs=(assets, bins, vault, alternate, materialize),
    ) as pool:
        for x in pool.map(check, jobs()):
            data.append(x)
            print(x["case"], flush=True)
    destination.write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for k in ("assets", "bins", "vault", "destination"):
        p.add_argument(k, type=Path)
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--alternate", type=Path)
    p.add_argument("--materialize", action="store_true")
    reproduce(**vars(p.parse_args()))
