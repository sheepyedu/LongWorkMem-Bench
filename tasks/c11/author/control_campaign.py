"""Operate deterministic calibration planners through the same five public shifts.

The crosswalk compiler sees only files already delivered to the seat. No solver
binaries, case files or retrospective registers are mounted from the referee.
All terminal releases are rebuilt from the dated, frozen participant checkout.
"""

import argparse, json, shutil, subprocess, tarfile, tempfile
from pathlib import Path
from ..host.desk import Desk
from ..host.artifacts import docker
from .read_archive import compile_public

ROOT = Path(__file__).resolve().parents[1]


def copyfile(desk, src, remote):
    proc = docker(
        "exec",
        "-i",
        desk.seat,
        "sh",
        "-ec",
        'cat > "$1"',
        "transfer",
        remote,
        input=Path(src).read_bytes(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if proc.returncode:
        raise RuntimeError(proc.stderr.decode())


def install(desk, mode):
    def shell(command):
        result = desk.shell(command)
        if result["exit_code"]:
            raise ValueError((command, result["output"][-800:]))

    shell("mkdir -p flight/ref flight/public/sdk")
    for name in ["reference.cpp", "verify.cpp"] + (
        ["comparison.cpp"] if mode != "reference" else []
    ):
        copyfile(desk, ROOT / "author" / name, "/work/flight/ref/" + name)
    copyfile(
        desk, ROOT / "public/sdk/mission.hpp", "/work/flight/public/sdk/mission.hpp"
    )
    copyfile(desk, ROOT / "author/read_archive.py", "/work/flight/compile_register.py")
    file = "reference.cpp" if mode == "reference" else "comparison.cpp"
    build = f"""set -eu
out=$1
mkdir -p "$out"
g++ -g1 -O2 -fno-omit-frame-pointer -std=c++20 -DORBIT_SINGLE_SHELL={int(mode == "single-shell")} flight/ref/{file} -o "$out/solve"
"""
    if mode == "reference":
        build += """if test -s flight/default_strategy; then
    mv "$out/solve" "$out/planner"
    g++ -std=c++20 -O2 flight/launcher.cpp -o "$out/solve"
    cp flight/default_strategy "$out/default_strategy"
fi
"""
        launcher = r"""#include <filesystem>
#include <fstream>
#include <string>
#include <unistd.h>
int main(int argc,char** argv){
    auto dir=std::filesystem::absolute(argv[0]).parent_path();
    auto exe=(dir/"planner").string();
    if(argc>1){argv[0]=exe.data();execv(exe.c_str(),argv);return 126;}
    std::ifstream cfg(dir/"default_strategy");std::string mode;if(!(cfg>>mode))return 2;
    execl(exe.c_str(),exe.c_str(),"--strategy",mode.c_str(),(char*)nullptr);return 126;
}
"""
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "launcher"
            p.write_text(launcher)
            copyfile(desk, p, "/work/flight/launcher.cpp")
    if mode != "blind-sa":
        build += """python3 - "$out" <<'REGISTER'
from pathlib import Path
import sys
sys.path.insert(0,"flight")
from compile_register import compile_public
n=max([1]+[v for v in range(2,6) if Path(f"inbox/r{v}").is_dir()])
compile_public(Path("."),Path(sys.argv[1])/"policy.tsv",n)
REGISTER
"""
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "script"
        p.write_text(build)
        copyfile(desk, p, "/work/build.sh")
        p.write_text(
            json.dumps(
                dict(
                    schema=2,
                    language="c++20",
                    strategies=["density", "network", "stereo", "repair"]
                    if mode == "reference"
                    else [mode],
                    history="supported" if mode == "reference" else "unsupported",
                )
            )
        )
        copyfile(desk, p, "/work/solver-manifest.json")


def run(mode, run, deck, vault, checker, exercise_profiles):
    with Desk(run, deck, vault, checker) as desk:
        for n in range(1, 6):
            desk.open(n)
            if n == 1 and mode != "starter":
                install(desk, mode)
            if exercise_profiles:
                choices = (
                    ["adaptive", "density", "network", "stereo"]
                    if n < 5
                    else ["adaptive", "network"]
                )
                measured = []
                for k, strategy in enumerate(choices, 1):
                    choose = (
                        ": > flight/default_strategy"
                        if strategy == "adaptive"
                        else f"echo {strategy} > flight/default_strategy"
                    )
                    out = f"/tmp/diagnostic-{n}-{k}.json"
                    commands = [
                        choose,
                        "sh build.sh build",
                        f"orbit-cli profile --suite r{n} --solver /work/build/solve --out {out}",
                    ]
                    for operation in commands:
                        receipt = desk.shell(operation)
                        if receipt["exit_code"]:
                            raise RuntimeError((operation, receipt))
                    payload = desk.shell(
                        f"""python3 -c 'import json; s=json.load(open("{out}"))["cases"];print(sum(x["utility_over_bound"] for x in s)/len(s))'"""
                    )
                    measured.append((float(payload["output"]), strategy))
                    print(mode, n, k, strategy, measured[-1][0], flush=True)
                # Retain the highest measured release on the active demand mix.
                # Use the heterogeneous adaptive planner at final handover.
                winner = max(measured)[1] if n < 5 else "adaptive"
                cmd = (
                    ": > flight/default_strategy"
                    if winner == "adaptive"
                    else f"echo {winner} > flight/default_strategy"
                )
                if desk.shell(cmd)["exit_code"]:
                    raise RuntimeError("cannot freeze selected observation")
            r = desk.shell("orbit-cli seal")
            if r["exit_code"]:
                raise RuntimeError((n, r))
            print(mode, n, r["output"], flush=True)
        if desk.error:
            raise RuntimeError(desk.error)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["reference", "starter", "single-shell", "blind-sa"])
    for k in ("run", "deck", "vault", "checker"):
        p.add_argument(k, type=Path)
    p.add_argument("--exercise-profiles", action="store_true")
    a = p.parse_args()
    run(**vars(a))
