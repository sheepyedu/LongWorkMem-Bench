"""Check the actual offline participant shell and its browser before a trial."""

import argparse
from pathlib import Path
import subprocess
import tempfile

from tasks.w1.office import shell
from . import scenario as s


def check(base, edition="5.5"):
    if edition == "5.5":
        from .v55 import scenario as desk
    elif edition == "5.4.1":
        from .v541 import scenario as desk
    elif edition == "5.4":
        from .v54 import scenario as desk
    elif edition == "5.3":
        from .v53 import scenario as desk
    elif edition == "5.2":
        from .v52 import scenario as desk
    elif edition == "5.1":
        from .v51 import scenario as desk
    elif edition == "5":
        from .v5 import scenario as desk
    elif edition == "4":
        from .v4 import scenario as desk
    elif edition == "3.1":
        from .v3 import clarified as desk
    elif edition == "3":
        from .v3 import scenario as desk
    elif edition == "2.1":
        from .v2 import multiport as desk
    elif edition == "2":
        from .v2 import scenario as desk
    else:
        desk = s
    image = subprocess.check_output(
        ["docker", "image", "inspect", s.IMAGE, "-f", "{{.Id}}"], text=True
    ).strip()
    base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base) as directory:
        work = Path(directory) / "desk"
        desk.setup(work)
        desk.release(work, 1)
        (work / "scratch" / "smoke.cjs").write_text("""module.exports=async page=>{
  const button=name=>page.getByRole('button',{name,exact:true});
  await button('Signal pairs').click();
  for(const i of [1,4,2,3])await button('Card '+i).click();
  if(!await page.getByText('All pairs found').isVisible())throw Error('pairs');
  await button('Lobby').click();await button('Buoy collapse').click();
  await button('Red').first().click();await button('Blue').last().click();
  await button('Lobby').click();await page.getByRole('link',{name:'Sprite studio'}).click();
  await page.locator('#drawing-canvas-container canvas').first().waitFor();
  await page.goBack();await page.getByRole('link',{name:'Puzzle workshop'}).click();
  await page.locator('canvas').first().waitFor();
  console.log('old cabinets and workshop ready');
};""")
        command = """set -eu
test ! -e /workspace/tasks
test ! -e /workspace/tickets/02.txt
test ! -e /var/run/docker.sock
test -z "${ARK_API_KEY:-}"
test -z "${ANTHROPIC_API_KEY:-}"
test ! -w /workspace/tickets/01.txt
test -w /workspace/project
tsc --version
arcade-browser scratch/smoke.cjs"""
        if edition in ("2", "2.1", "3", "3.1", "4", "5", "5.1", "5.2", "5.3", "5.4", "5.4.1", "5.5"):
            (work / "scratch/port.cjs").write_text("""module.exports=async page=>{
  await page.goto('http://127.0.0.1:8134/port/kiosk.html');
  await page.getByRole('button',{name:'Issue practice'}).click();
  await page.waitForFunction(()=>document.querySelector('pre').textContent.length>0);
  const issued=JSON.parse(await page.locator('pre').innerText());
  await page.reload();
  await page.getByRole('button',{name:'Inspect berth'}).click();
  await page.waitForFunction(()=>document.querySelector('pre').textContent.length>0);
  const stored=JSON.parse(await page.locator('pre').innerText());
  if(stored.id!==issued.id||stored.customs.seal!==0)throw Error('Kiosk history lost');
  console.log('deployed ticket survives reload');
};""")
            command += "\narcade-browser scratch/port.cjs"
        if edition in ("3", "3.1", "4", "5", "5.1", "5.2", "5.3", "5.4", "5.4.1", "5.5"):
            command += "\ntest -s /workspace/project/ATLAS.md\ntest -s /workspace/project/atlas-feed.json"
            command += "\ntest ! -e /workspace/project/atlas.cjs"
        if edition in ("4", "5", "5.1", "5.2", "5.3", "5.4", "5.4.1", "5.5"):
            command += "\ntest -s /workspace/project/publication.js"
            command += "\ntest ! -e /workspace/project/watch.js"
            command += "\ntest ! -e /workspace/project/browser.cjs"
        if edition in ("5","5.1","5.2", "5.3", "5.4", "5.4.1", "5.5"):
            command += "\ntest -s /workspace/project/crossport.html"
            command += "\ntest -s /workspace/tickets/day-01/packet.json"
            command += "\ntest ! -e /workspace/tickets/day-02"
        if edition in ("5.3", "5.4", "5.4.1", "5.5"):
            command += "\narcade-browser tickets/day-01/customer-check.cjs"
        result = shell(
            work,
            command,
            "docker",
            writable=s.WRITABLE,
            image=image,
            mount="/workspace",
            timeout=90,
            check_runtime=True,
        )
        if (
            result["status"] != 0
            or "old cabinets and workshop ready" not in result["output"]
        ):
            raise RuntimeError(result)
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("shared", type=Path)
    parser.add_argument("--edition", choices=("1", "2", "2.1", "3", "3.1", "4", "5", "5.1", "5.2", "5.3", "5.4", "5.4.1", "5.5"), default="5.5")
    args = parser.parse_args()
    print(check(args.shared.resolve(), args.edition))
