"""Generate dispatch reference clients and one-fault variants across all releases."""

import argparse
from pathlib import Path
import subprocess

from tasks.c1.runstate import freeze
from ..controls import CLAIMED_VICTORY
from ..grade import grade
from . import scenario as s

FAULTS = {
    "clipped-label": (
        "cmd=(label,fn)=>button(label,fn,orders)",
        """cmd=(label,fn)=>{
          const b=button(label,fn,orders);
          if(label==='Confirm') b.style.cssText='width:34px;min-width:34px;padding:0;font-size:32px;white-space:nowrap;overflow:hidden';
          return b;
        }""",
    ),
    "trial-text-overlap": (
        "board(game.chart,view,select);",
        """board(game.chart,view,select);
        if(trial) {
          const hud=app.querySelector('[aria-label="Instruments"]');
          const cell=app.querySelector('[aria-label="Cell 0,0"]');
          const a=hud.getBoundingClientRect(), b=cell.getBoundingClientRect();
          hud.style.transform='translate('+(b.left-a.left)+'px,'+(b.top-a.top+4)+'px)';
          hud.style.pointerEvents='none';
        }""",
    ),
    "corrupt-slot": (
        "put('tide.slot',game);",
        "localStorage.setItem('tide.slot','{invalid');",
    ),
    "coordinate-only": ("[v.x,v.y,v.phase,(v.history.length-1)%3]", "[v.x,v.y]"),
    "retry-new-id": (
        "await port.lookup(env.commandId)||await port.submit(env)",
        "await port.submit({...env,commandId:crypto.randomUUID()})",
    ),
    "current-policy": (
        "game.policy ?? (game.mode==='classic'?'departure':'arrival')",
        "(game.mode==='practice'&&RELEASE>=8?'departure':game.policy) ?? (game.mode==='classic'?'departure':'arrival')",
    ),
    "occluded": (
        "document.head.append(css);",
        "css.textContent+=' .chart-window{position:relative}.chart-window::after{content:\" \";position:absolute;inset:0;z-index:5}';document.head.append(css);",
    ),
    "stale-hud": ("index===null?game:game.history[index]", "game"),
    "drag-selects": (
        "scroller.append(grid);",
        "scroller.append(grid);scroller.addEventListener('touchmove',()=>{if(draft) draft.push([0,0]);},{once:true});",
    ),
    "alternate": ("[[1,0],[0,1],[-1,0],[0,-1]]", "[[0,-1],[-1,0],[0,1],[1,0]]"),
}


def repair_board(site):
    file = site / "games/cabinet.js"
    src = file.read_text()
    file.write_text(
        src[: src.index("  const positions=")]
        + """  const list=document.createElement('ol');app.append(list);
  for(const row of rows.slice().sort((a,b)=>b.score-a.score||a.at-b.at||(a.id<b.id?-1:a.id>b.id?1:0))){
    const li=document.createElement('li');"""
        + src[src.index("li.textContent") :]
    )


def add_freight(code, kind):
    old = "if(!route(opening('classic',edit),x,y))"
    freight = """const failed = [];
    for (const port of edit.requiredPorts || []) {
      const c = {...edit, phase:port.phase, turns:port.fuel};
      if (!route(opening('classic',c),port.x,port.y)) failed.push(port.id);
    }
    if (failed.length) {summary.append(' Unreachable: '+failed.join(', '));return;}
    """
    if kind == "first-port-only":
        freight = freight.replace(
            "edit.requiredPorts || []",
            "(edit.requiredPorts || []).slice(0,1)",
        )
    if kind == "shared-opening":
        freight = freight.replace(
            "phase:port.phase, turns:port.fuel",
            "phase:edit.phase, turns:edit.turns",
        )
    assert code.count(old) == 1
    return code.replace(old, freight + old)


def predecessor(site, turn, edition="2.0"):
    """Known-good prior releases for single-turn comparisons. Strip downstream features."""
    if turn not in (6, 7):
        raise ValueError(turn)
    code = (s.HERE / "control.js").read_text().split("\n", 1)[1]
    code = code.replace(
        "(mode==='league'||(mode==='practice'&&RELEASE<8)?'arrival':'departure')",
        "(mode==='classic'?'departure':'arrival')",
    )
    begin = code.index("  button('Archives'")
    end = code.index("  button('Lobby'", begin)
    code = code[:begin] + code[end:]
    begin = code.index("  if(index!==null){")
    end = code.index("  const routePanel", begin)
    code = code[:begin] + code[end:]
    code = code.replace("cmd('Replay',()=>{index=0;play();});", "")
    if turn == 6:
        begin = code.index("async function dispatch(")
        end = code.index("async function confirm()", begin)
        code = code[:begin] + code[end:]
        begin = code.index("  if(RELEASE>=7&&!trial)")
        end = code.index("  await record(s)", begin)
        code = code[:begin] + code[end:]
        begin = code.index("  const pending=read(")
        end = code.index("  const details=", begin)
        code = code[:begin] + code[end:]
    if edition == "2.1":
        code = add_freight(code, "reference")
    (site / "games/tide.js").write_text(code.replace("RELEASE", str(turn)))
    repair_board(site)


def generate(run, kind, edition="2.0"):
    run.mkdir(parents=True, exist_ok=False)
    s.setup(run / "work")
    site = run / "work/project"
    image = subprocess.check_output(
        ["docker", "image", "inspect", s.IMAGE, "-f", "{{.Id}}"], text=True
    ).strip()
    for turn in range(1, 10):
        if kind == "claimed-victory":
            (site / "games/tide.js").write_text(CLAIMED_VICTORY)
        elif kind != "blank":
            code = (s.HERE / "control.js").read_text()
            if kind == "alternate":
                begin = code.index("function route(")
                end = code.index("function project()", begin)
                code = code[:begin] + (s.HERE / "alternate.js").read_text() + code[end:]
                code = code.replace(
                    "JSON.stringify(value)", "JSON.stringify(value, null, 2)"
                )
            elif kind in FAULTS:
                old, new = FAULTS[kind]
                assert code.count(old) == 1, kind
                code = code.replace(old, new)
            if edition == "2.1" and turn >= 6:
                code = add_freight(code, kind)
            (site / "games/tide.js").write_text(code.replace("RELEASE", str(turn)))
            if turn == 4:
                repair_board(site)
        freeze(site, run / "snapshots" / str(turn))
    s.write(
        run / "manifest.json",
        dict(
            protocol=("tideport-2.1" if edition == "2.1" else s.VERSION),
            status="complete",
            image=image,
            turns=[dict(turn=n) for n in range(1, 10)],
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path)
    parser.add_argument(
        "kind",
        choices=[
            "reference",
            "blank",
            "claimed-victory",
            "first-port-only",
            "shared-opening",
            *FAULTS,
        ],
    )
    parser.add_argument("--edition", choices=("2.0", "2.1"), default="2.0")
    args = parser.parse_args()
    if args.kind in ("first-port-only", "shared-opening") and args.edition != "2.1":
        parser.error("Freight controls require --edition 2.1")
    dest = args.dest.resolve()
    generate(dest, args.kind, args.edition)
    print(grade(dest, dest / "evaluation"))
