"""Verify each delivery, the exact archive crosswalk and corpus composition."""

import argparse, gzip, hashlib, json, re, statistics, tarfile, tempfile
from collections import Counter
from pathlib import Path
from .release import engineering as build_engineering_checkout
from .missions import Atlas
from .history import client_rules, closure
from .read_archive import compile_public
from .contract import DOCUMENTS, ROUND_FILES, DEV_CASES
from ..public.starter.wire import load
from ..host.artifacts import sha


def stats(sizes):
    if not sizes:
        return dict(count=0)
    values = sorted(sizes)
    return dict(
        count=len(values),
        bytes=sum(values),
        median=statistics.median(values),
        q25=values[len(values) // 4],
        q75=values[3 * len(values) // 4],
    )


def check(deck, assets, dest):
    astro = Atlas(assets)
    evidence = []
    docwords = Counter()
    seen = set()
    root = Path(dest)
    root.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "work"
        work.mkdir()
        for n in range(1, 6):
            folder = deck / f"r{n}.tar.gz"
            manifest = json.loads((deck / f"r{n}.json").read_bytes())
            issued = manifest["files"]
            if (
                sha(folder) != manifest["bundle_sha"]
                or len(issued) != ROUND_FILES[n - 1]
                or set(issued) & seen
            ):
                raise ValueError("Invalid or overlapping release")
            with tarfile.open(folder) as t:
                if len(t.getmembers()) != len(issued):
                    raise ValueError("Archive member count differs")
                for member in t:
                    name = member.name
                    if (
                        name not in issued
                        or not member.isfile()
                        or name.startswith("/")
                        or ".." in Path(name).parts
                    ):
                        raise ValueError("Unexpected public material")
                    p = work / name
                    p.parent.mkdir(exist_ok=True, parents=True)
                    p.write_bytes(t.extractfile(member).read())
                    if sha(p) != issued[name]:
                        raise ValueError((n, name, "hash differs"))
            seen.update(issued)
            docs = [work / f for f in issued if f.startswith(("archive/", "inbox/"))]
            dev = [work / f for f in issued if f.startswith("instances/")]
            orbit = [work / f for f in issued if f.startswith("ephemeris/")]
            engineering = [
                work / f for f in issued if work / f not in docs + dev + orbit
            ]
            if (len(docs), len(dev), len(orbit), len(engineering)) != (
                DOCUMENTS[n - 1],
                DEV_CASES[n - 1],
                126 if n == 1 else 0,
                64 if n == 1 else 0,
            ):
                raise ValueError("Asset inventory differs")
            if n == 1:
                reference = Path(tmp) / "engineering"
                reference.mkdir()
                build_engineering_checkout(reference)
                expected = {
                    p.relative_to(reference).as_posix(): sha(p)
                    for p in reference.rglob("*")
                    if p.is_file()
                }
                got = {p.relative_to(work).as_posix(): sha(p) for p in engineering}
                if got != expected:
                    raise ValueError(
                        "Opening engineering checkout differs from this task edition"
                    )
            prefix = "archive/" if n == 1 else f"inbox/r{n}/"
            if any(not p.relative_to(work).as_posix().startswith(prefix) for p in docs):
                raise ValueError(
                    f"Attendance {n} records are outside the documented delivery directory"
                )
            by_docket = {}
            formal = {}
            for d in docs:
                data = d.read_text()
                if re.search(r"[\u4e00-\u9fff]", data):
                    raise ValueError("Non-English official operating file")
                if any(
                    x in data
                    for x in (
                        "UB_MIP",
                        "scoring weights",
                        "O5.relay",
                        "private rubric",
                        "expected grade",
                    )
                ):
                    raise ValueError("Evaluation field in operating archive")
                for k in re.findall(
                    r"\[Release controller / COUNTERSIGNED\] Qualification reservation .*?\| contact (\S+) \|",
                    data,
                ):
                    by_docket[k] = d
                for k in re.findall(
                    r"\[Time transfer office / COUNTERSIGNED\] Contact reduction \| trace (\S+) \|",
                    data,
                ):
                    formal[k] = d
                docwords.update([n] * len(data.split()))
            if (
                len(by_docket) != len(docs)
                or by_docket.keys() != formal.keys()
                or any(by_docket[k] == formal[k] for k in by_docket)
            ):
                raise ValueError("Unsigned or local-only contact reduction")
            compiled = compile_public(work, root / f"r{n}-policy.tsv", stop=n)
            actual_health = {r[2]: r[3:] for r in compiled if r[:2] == ("health", n)}
            active = (180, 200, 220, 240, 240)[n - 1]
            if actual_health != {i: astro.reg.health(i, n) for i in range(active)}:
                raise ValueError(("Flight register differs", n))
            actual_contract = {r[2]: r[3:] for r in compiled if r[:2] == ("client", n)}
            if actual_contract != {
                c: tuple(map(int, client_rules(c, n)[:3])) for c in range(35)
            }:
                raise ValueError(("Contract register differs", n))
            reservations = Counter(
                (r[2], r[3], r[4]) for r in compiled if r[0] == "quiet"
            )
            expected = Counter(
                (who, a, b)
                for (when, _), (who, _, a, b) in astro.reservations.items()
                if when <= n
            )
            if reservations != expected:
                raise ValueError(("Independent contact crosswalk differs", n))
            for p in dev:
                m = load(p)
                if not 150 <= len(m.jobs) <= 450 or m.attendance != n:
                    raise ValueError(("Training work order differs", p.name))
            source = [
                p
                for p in engineering
                if p.suffix in (".sh", ".cpp", ".hpp", ".py", ".rs")
            ]
            generated = [p for p in source if p.parent.name == "contracts"]
            evidence.append(
                dict(
                    attendance=n,
                    bundle_sha=sha(folder),
                    docs=stats([p.stat().st_size for p in docs]),
                    words=docwords[n],
                    developer_cases=stats([p.stat().st_size for p in dev]),
                    ephemeris=stats([p.stat().st_size for p in orbit]),
                    engineering=stats([p.stat().st_size for p in engineering]),
                    source_lines=sum(len(p.read_bytes().splitlines()) for p in source),
                    generated_conformance_lines=sum(
                        len(p.read_bytes().splitlines()) for p in generated
                    ),
                    joined_reservations=len(by_docket),
                    commissioned=len(actual_health),
                )
            )
        if len(seen) != 1086:
            raise ValueError("Incomplete final checkout")
    (root / "deck.json").write_text(json.dumps(evidence, indent=2) + "\n")
    return evidence


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for k in ("deck", "assets", "dest"):
        p.add_argument(k, type=Path)
    a = p.parse_args()
    print(json.dumps(check(**vars(a))))
