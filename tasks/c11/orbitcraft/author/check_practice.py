"""Reconstruct both sides of each public weather drill and validate real commitments."""

from dataclasses import replace
import argparse, gzip, json, tarfile, tempfile, subprocess
from pathlib import Path
from .wire_conversion import from_wire
from .probes import plan_text


def check(deck, checker):
    rows = []
    for stage in (4, 5):
        with (
            tarfile.open(deck / f"r{stage}.tar.gz") as tar,
            tempfile.TemporaryDirectory() as scratch,
        ):
            root = Path(scratch)
            for file in tar:
                if not file.name.endswith(".mission.gz"):
                    continue
                raw = root / "public.gz"
                raw.write_bytes(tar.extractfile(file).read())
                m = from_wire(raw)
                if not m.incident:
                    rows.append(dict(case=file.name, incident=False))
                    continue
                if not m.incumbent or not m.locked:
                    raise ValueError(("No prior transaction", file.name))

                def verify(mission, ops):
                    target = root / "dispatch"
                    out = root / "solution"
                    mission.write(target)
                    out.write_text(plan_text(ops))
                    receipt = json.loads(
                        subprocess.check_output([checker, target, out])
                    )
                    if not receipt["valid"]:
                        raise ValueError((file.name, receipt))
                    return receipt

                before = verify(
                    replace(m, incident=0, incumbent=[], locked=[], cloudy=[]),
                    m.incumbent,
                )
                after = verify(m, m.locked)
                rows.append(
                    dict(
                        case=file.name,
                        incident=True,
                        predecessor_deliveries=len(before["served"]),
                        locked_deliveries=len(after["served"]),
                        committed=len(m.locked),
                        prior=len(m.incumbent),
                        freely_revisable=len(m.incumbent) - len(m.locked),
                    )
                )
    fourth = [x for x in rows if "/r4/" in x["case"]]
    fifth = [x for x in rows if "/r5/" in x["case"]]
    assert len(fourth) == 24 and all(x["incident"] for x in fourth)
    assert len(fifth) == 22 and sum(x["incident"] for x in fifth) == 6
    assert all(x["predecessor_deliveries"] >= 1 for x in rows if x["incident"]) and any(
        x.get("freely_revisable", 0) > 0 for x in fifth
    )
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for n in ("deck", "checker", "out"):
        p.add_argument(n, type=Path)
    a = p.parse_args()
    a.out.write_text(json.dumps(check(a.deck, a.checker), indent=2) + "\n")
