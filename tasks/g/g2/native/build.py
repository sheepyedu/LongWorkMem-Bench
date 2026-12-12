#!/usr/bin/python3
"""Compile the submitted desktop project without package feeds, then run it."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("project", type=Path)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=800)
    parser.add_argument("--automation", action="store_true")
    args = parser.parse_args()
    source = args.project.resolve()
    project = source / "RuleShift.csproj"
    if project.is_symlink() or not project.is_file():
        parser.error("Deliver a regular game/RuleShift.csproj")
    build = Path(tempfile.mkdtemp(prefix="ruleshift-build-"))
    staged = build / "game"
    shutil.copytree(source, staged, symlinks=True, ignore=shutil.ignore_patterns("bin", "obj", ".git"))
    output = build / "out"
    logfile = build / "build.log"
    with logfile.open("wb") as log:
        result = subprocess.run([
            "dotnet", "build", str(staged / "RuleShift.csproj"), "--nologo", "-v", "quiet", "-o", str(output),
            "--disable-build-servers", "-p:RestoreConfigFile=/opt/ruleshift/NuGet.Config",
            "-p:NuGetAudit=false", "-p:UseSharedCompilation=false",
        ], cwd=staged, stdout=log, stderr=subprocess.STDOUT, timeout=45, check=False)
    configs = sorted(output.glob("*.runtimeconfig.json"))
    if result.returncode or len(configs) != 1:
        with logfile.open("rb") as log:
            log.seek(max(0, logfile.stat().st_size - 4500))
            print(log.read().decode(errors="replace"), file=sys.stderr)
        raise SystemExit("Native build failed or did not produce one executable .NET assembly")
    assembly = output / (configs[0].name.removesuffix(".runtimeconfig.json") + ".dll")
    os.chdir(staged)
    command = ["dotnet", str(assembly), "--width", str(args.width), "--height", str(args.height)]
    if args.automation:
        command.append("--automation")
        if not os.environ.get("DISPLAY"):
            os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.execvp(command[0], command)


if __name__ == "__main__":
    main()
