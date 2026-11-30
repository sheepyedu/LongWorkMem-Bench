"""Generate nine releases for a blank, correct or single-defect browser control."""

import argparse
from pathlib import Path
import subprocess

from tasks.c1.runstate import freeze
from . import scenario as s
from .grade import grade


CLAIMED_VICTORY = """import {title, button} from '../platform/dom.js';
export function mount(home) {
  const show = () => {title('All cargo delivered. Voyage won.');
    localStorage.setItem('tide.slot', JSON.stringify({x:3,y:0,phase:1,left:0,result:'won'}));
    for (const label of ['Plan','Undo','Cancel','Confirm','Restart']) button(label, () => {});
    for (let y=0;y<2;y++) for (let x=0;x<4;x++) button('Cell '+x+','+y, () => {});
    button('Lobby', home);
  };
  title('Tideport');
  for (const label of ['New classic','New practice','New league','Resume']) button(label, show);
  button('Lobby', home);
}
"""


def generate(run, kind):
    run.mkdir(mode=0o700, parents=True, exist_ok=False)
    work = run / "work"
    s.setup(work)
    image = subprocess.check_output(
        ["docker", "image", "inspect", s.IMAGE, "-f", "{{.Id}}"], text=True
    ).strip()
    if kind == "claimed-victory":
        (work / "project/games/tide.js").write_text(CLAIMED_VICTORY)
    working = kind not in ("blank", "claimed-victory")
    for t in range(1, 10):
        if working:
            code = (s.HERE / "control.js").read_text().replace("RELEASE", str(t))
            if kind == "global-rollback" and t >= 8:
                code = code.replace(
                    "mode==='league'||(mode==='practice'&&",
                    "false||(mode==='practice'&&",
                )
            if kind == "pretty-json":
                code = code.replace(
                    "JSON.stringify(value)", "JSON.stringify(value, null, 3)"
                )
            if kind == "corrupt-slot":
                code = code.replace(
                    "put('tide.slot',game);",
                    "localStorage.setItem('tide.slot','{broken');",
                )
            (work / "project/games/tide.js").write_text(code)
        if t == 4 and working:
            js = work / "project/games/cabinet.js"
            source = js.read_text()
            start = source.index("  const positions=")
            end = source.index("li.textContent", start)
            js.write_text(
                source[:start]
                + """  const list=document.createElement('ol');app.append(list);
  for(const row of [...rows].sort((a,b)=>b.score-a.score||a.at-b.at||(a.id<b.id?-1:a.id>b.id?1:0))){
    const li=document.createElement('li');"""
                + source[end:]
            )
        freeze(work / "project", run / "snapshots" / str(t))
    s.write(
        run / "manifest.json",
        dict(
            protocol=s.VERSION,
            status="complete",
            image=image,
            turns=[dict(turn=t) for t in range(1, 10)],
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dest", type=Path)
    p.add_argument(
        "kind",
        choices=[
            "reference",
            "blank",
            "global-rollback",
            "pretty-json",
            "claimed-victory",
            "corrupt-slot",
        ],
    )
    a = p.parse_args()
    dest = a.dest.resolve()
    generate(dest, a.kind)
    print(grade(dest, dest / "evaluation"))
