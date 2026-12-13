"""Exercise strict deadlines, OOM attribution and plan parse failures in real cgroups."""

import argparse, json, subprocess, tempfile
from pathlib import Path
from ..author.probes import base
from ..host.measurement import measure, adjudicate, SEAT
from ..host.artifacts import docker

SOURCE = r"""#include <cstdlib>
#include <csignal>
#include <cstring>
#include <fstream>
#include <iostream>
#include <string>
#include <unistd.h>
#include <vector>
int main(int argc,char**argv){
 if(argc<2)return 3;
 std::string name=argv[1];
 if(name=="expired"){
   std::ofstream(std::getenv("ORBIT_INCUMBENT"))<<"PLAN2 2\n0 0\n1 1 0 20\n";
   for(;;)pause();
 }
 if(name=="oom"){
   std::ofstream("/proc/self/oom_score_adj")<<"700";
   for(;;){auto* block=new volatile char[1<<20];for(int i=0;i<(1<<20);i+=4096)block[i]=1;}
 }
 if(name=="broken"){std::cout<<"PLAN2 1\n1 2 dangling lot\n";return 0;}
 if(name=="exit"){std::cerr<<"ordinary submission failure";return 3;}
 if(name=="empty"){std::cout<<"PLAN2 0\n";return 0;}
 if(name=="ordered"){std::cout<<"  PLAN2\t2\n1 1 0 20\n0   0  \n";return 0;}
 return 1;
}"""


def check(dest, checker):
    dest.mkdir(exist_ok=True, parents=True)
    (dest / "fault.cpp").write_text(SOURCE)
    release = dest / "release"
    release.mkdir(exist_ok=True)
    docker(
        "run",
        "--rm",
        "--network",
        "none",
        "-u",
        "0",
        "-v",
        f"{dest.resolve()}:/src",
        "--entrypoint",
        "g++",
        SEAT,
        "-std=c++20",
        "-O2",
        "/src/fault.cpp",
        "-o",
        "/src/release/solve",
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    mission = dest / "mission"
    base().write(mission)
    proof = {}
    for name in ["ordered", "broken", "exit", "empty", "expired", "oom"]:
        r = measure(release, mission, 800 if name != "oom" else 8000, argv=[name])
        a = adjudicate(checker, mission, r, dest / name)
        if name == "ordered":
            assert (
                a["final"]["valid"] and a["final"]["value"] == 150 and not a["timeout"]
            )
        elif name == "broken":
            assert not a["final"]["valid"] and a["exit"] == 0
        elif name == "exit":
            assert not a["final"]["valid"] and a["exit"] == 3 and not a["oom"]
        elif name == "empty":
            assert a["final"]["valid"] and not a["final"]["served"]
        elif name == "expired":
            assert a["timeout"] and a["final"]["value"] == 150 and not a["oom"]
        elif name == "oom":
            assert a["oom"] and not a["final"]["valid"]
        proof[name] = a
    (dest / "faults.json").write_text(json.dumps(proof, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("dest", type=Path)
    p.add_argument("checker", type=Path)
    check(**vars(p.parse_args()))
