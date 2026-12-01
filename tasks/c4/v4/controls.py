"""Build nine sealed working or faulty Harbor Watch releases and replay them."""
import argparse
import json
import shutil
from pathlib import Path
from . import scenario
from ..v3.controls import control
from ..grade import grade


def generate(dest, kind):
    control(dest, "reference")
    for turn in range(1,10):
        site = dest / "snapshots" / str(turn)
        shutil.copyfile(scenario.HERE / "public/publication.js", site / "publication.js")
        shutil.copyfile(scenario.HERE / "watch.js", site / "watch.js")
        page = site / "atlas.html"
        if kind == "reference":
            page.write_text(page.read_text().replace('<html lang=', '<html data-watch lang='))
    spec = json.loads((dest / "manifest.json").read_bytes())
    spec["protocol"] = scenario.VERSION
    scenario.write(dest / "manifest.json", spec)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dest",type=Path)
    p.add_argument("kind",choices=["reference","legacy"])
    a=p.parse_args()
    dest=a.dest.resolve()
    generate(dest,a.kind)
    print(grade(dest,dest/"evaluation")["points"])
