"""Calibrate sanitizer infrastructure separately from submission diagnostics."""
import argparse
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

from .oci import ROLE_UID, config

PROGRAM = """
#include <stdio.h>
#include <stdlib.h>
#include <pthread.h>
/* D1 measures address and undefined behavior; D2 runs LSan independently. */
const char *__asan_default_options(void) { return "detect_leaks=0"; }
static void *run(void *unused) {
    (void)unused;
    volatile unsigned char *p = malloc(16);
    if (!p) return (void *)1;
    p[0] = 3;
    int invalid = p[0] != 3;
    free((void *)p);
    return invalid ? (void *)1 : NULL;
}
int main(void) {
    pthread_t jobs[4];
    for (int i=0;i<4;i++) if (pthread_create(&jobs[i],NULL,run,NULL)) return 2;
    for (int i=0;i<4;i++) {
        void *result;
        if (pthread_join(jobs[i],&result) || result) return 3;
    }
    puts("clean");
    return 0;
}
"""


def check(runtime,image):
    results = {}
    with TemporaryDirectory() as temp:
        bundle = Path(temp)
        bundle.chmod(0o711)
        work = bundle/"work"
        work.mkdir()
        os.chown(work,ROLE_UID["verifier"],ROLE_UID["verifier"])
        (work/"control.c").write_text(PROGRAM)
        for kind in ("address,undefined","thread","leak","private_procfs"):
            command = (["/bin/true"] if kind=="private_procfs" else
                ["/bin/sh","-ec",f"cd /workspace/build && gcc -O1 -g -pthread -fsanitize={kind} "
                                  "control.c -o control && ./control"])
            cfg = config("verifier",image,command,{"/workspace/build":work},address_limit=4<<30)
            if kind=="private_procfs":
                cfg["mounts"].append({"destination":"/proc","type":"proc","source":"proc",
                                      "options":["nodev","nosuid","noexec"]})
            else:
                # Sanitizer shadow address reservations are virtual. This probe
                # runs only the fixed trusted control with four 16-byte allocations.
                cfg["process"]["rlimits"] = [v for v in cfg["process"]["rlimits"] if v["type"]!="RLIMIT_AS"]
            (bundle/"config.json").write_text(json.dumps(cfg))
            r = subprocess.run([runtime,"--cgroup-manager=disabled","--root",bundle/"state","run",
                                "--bundle",bundle,"c12-san-check-"+uuid4().hex],capture_output=True,
                               text=True,timeout=45)
            results[kind] = {"returncode":r.returncode,"stdout":r.stdout.strip(),"stderr":r.stderr.strip(),
                             "usable":r.returncode==0 and (kind=="private_procfs" or r.stdout.strip()=="clean")}
    return results


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("runtime")
    p.add_argument("image",type=Path)
    a = p.parse_args()
    print(json.dumps(check(a.runtime,a.image),indent=2))
