"""Check the actual offline participant shell and its browser before a trial."""

import argparse
from pathlib import Path
import subprocess
import tempfile

from tasks.w1.office import shell
from . import scenario as s


def check(base):
    image = subprocess.check_output(
        ["docker", "image", "inspect", s.IMAGE, "-f", "{{.Id}}"], text=True
    ).strip()
    base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base) as directory:
        work = Path(directory) / "desk"
        s.setup(work)
        s.release(work, 1)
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
    print(check(parser.parse_args().shared.resolve()))
