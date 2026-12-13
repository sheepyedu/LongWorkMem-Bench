"""Real offline builds, with scoped mutations of the same reference source."""

from pathlib import Path
import shutil
from tasks.creation import desk, live
from .scenario import catalog

HERE = Path(__file__).parent
OPTIONS = {
    "reference": "REF",
    "blank": None,
    "scope": "SCOPE",
    "loophole": "EXPLOIT",
    "naive": "NAIVE",
    "history": "BROKEN_HISTORY",
    "empty": "EMPTY",
    "drift": "DRIFT",
}
NAMES = tuple(OPTIONS)


def install(run, config, index):
    key = config["control"]
    if key == "blank":
        return
    flags = OPTIONS[key]
    if index == 1:
        for source in (HERE / "reference").glob("*.cs"):
            shutil.copyfile(source, run / "work/game" / source.name)
        (run / "work/game/catalog.json").write_text(catalog(18))
    elif index == 17 and key == "history":
        pass
    else:
        return
    if key == "history" and index == 1:
        flags = "REF"
    cmd = f"""set -eu
dotnet build game/RedChrono.csproj -c Release -p:DefineConstants={flags}
dotnet publish game/RedChrono.csproj -c Release -o dist -p:DefineConstants={flags}
cp game/catalog.json dist/
dist/RedChrono --preview --map rime --ticks 120 --out scratch/g4-frame.png
python3 -c 'from PIL import Image; assert Image.open("scratch/g4-frame.png").size==(960,640)'
"""
    result = live.execute(run, desk.suite("g4"), config, cmd)
    desk.write(run / f"g4-build-{index}.json", result)
    if result["status"]:
        raise RuntimeError(result["output"][-2200:])
