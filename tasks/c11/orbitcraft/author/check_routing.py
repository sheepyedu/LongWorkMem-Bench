"""Independently certify a changed nine-case ablation suite before replacing it."""

from pathlib import Path
import argparse, json
from .anchors import build
from .certificates import freeze
from .primal import run
from .validate_vault import validate


def check(root, release, checker, long, output):
    rows = []
    for g in "ABC":
        for i in range(3):
            c = root / "routing" / g / f"{i:03}"
            build(c, release, checker)
            if g == "C":
                from .wire_conversion import from_wire
                from .bounds import relaxation
                from .certificates import dual_total

                lp = relaxation(from_wire(c / "physical.gz"))
                new = lp.certify(20)
                if (
                    dual_total(lp, new)
                    < json.loads((c / "dual.json").read_bytes())["upper"]
                ):
                    (c / "dual.json").write_text(json.dumps(new))
            freeze(c)
            run(c, long, checker)
            v = validate(c, checker)
            rows.append(v)
            print(g, i, v["gap"], flush=True)
    output.write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for k in ("root", "release", "checker", "long", "output"):
        p.add_argument(k, type=Path)
    check(**vars(p.parse_args()))
