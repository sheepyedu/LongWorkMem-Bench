"""Actual offline C# builds. Faults are in the submitted game, never in the referee."""

import shutil
from pathlib import Path

from tasks.creation import live

ROOT = Path(__file__).parent
NAMES = dict(
    reference="REF",
    blank=None,
    ignore_scope_split="SCOPE",
    exploit_unpatched="EXPLOIT",
    naive_list_on2="NAIVE",
    overwrite_legacy_replay="OVERWRITE",
)


def build(run, image, flag):
    from . import suite

    work = run / "work"
    for sub in ["input", "game", "dist", "notes", "scratch"]:
        (work / sub).mkdir(exist_ok=True, parents=True)
    for file in [
        *ROOT.glob("reference/*.cs"),
        *ROOT.glob("offline/*.csproj"),
        ROOT / "offline/NuGet.Config",
    ]:
        shutil.copyfile(file, work / "game" / file.name)
    from .chart import PORTS, sheet

    for port in range(1, len(PORTS) + 1):
        (work / "game" / f"route{port}.csv").write_text(sheet(port))
    cmd = f"dotnet build game -c Release -p:DefineConstants={flag} && dotnet publish game -c Release --no-restore -o dist -p:DefineConstants={flag}"
    r = live.execute(run, suite, dict(image=image), cmd)
    (run / "build.log").write_text(r["output"])
    if r["status"]:
        raise RuntimeError("Offline build failed: " + r["output"][-1200:])


def control(run, config, index):
    flag = NAMES[config["control"]]
    if flag and index == 1:
        build(run, config["image"], flag)
