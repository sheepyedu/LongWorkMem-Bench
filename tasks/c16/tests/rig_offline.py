"""Exercise the real public command endpoints and restricted guest process."""

import argparse
import json
from pathlib import Path
import tempfile

from tasks.c16.host.desk import Desk, PUBLIC_ACTIONS
from tasks.c16.host.runtime import Runtime, write_json
from tasks.c16.host.starter import populate


def run(image, bank, material, out):
    out.mkdir(parents=True,exist_ok=False)
    runtime=Runtime(image)
    desk=Desk(bank,material,out/"workspace",out/"archive",out/"meshes",out/"ledger",runtime)
    def call(action,**params):
        return desk.dispatch({"action":action,**params})
    assert set(call("describe-contract")["tools"])==PUBLIC_ACTIONS
    assert call("describe-contract",round="R2")["exit"]!=0
    assert call("run-case",case="wing",threads=4)["exit"]!=0
    assert call("verify-field",mesh="/etc/hosts",field="/workspace/a.afld")["exit"]!=0
    assert call("submit-final")["exit"]!=0
    compiled=call("build",dir="/workspace/submission")
    assert compiled["exit"]==0,compiled
    result=call("run-case",case="cylinder",threads=4)
    assert result["exit"]==0 and result["field_readable"],result
    verified=call("verify-field",field=result["field_path"],mesh="/opt/meshes/cylinder/grid.aero")
    assert verified["exit"]==0 and "conservation" in verified,verified
    profile=call("profile",case="cylinder")
    assert profile["exit"]==0 and profile["remaining"]==5 and set(profile["runs"])=={"1","4"},profile

    candidate=out/"memory-source"
    populate(candidate)
    (candidate/"src"/"main.cpp").write_text("""
#include <memory>
#include <vector>
int main() {
    constexpr auto bytes = 16*1024*1024;
    std::vector<std::unique_ptr<volatile char[]>> groups;
    for (;;) {
        std::unique_ptr<volatile char[]> block(new volatile char[bytes]);
        for (int j=0;j<bytes;j+=4096) block[j]=1;
        groups.push_back(std::move(block));
    }
}
""")
    built,capsule=runtime.build(candidate,out/"memory-build")
    assert not built.exit and capsule is not None,built.details()
    measured=runtime.run(capsule,bank/"scenes"/"cylinder",out/"memory-run",timeout=30)
    assert measured.status=="resource_limit" and measured.exit==124,measured.details()
    proof={"status":"passed","clean_build":compiled["status"],"public_run_ok":result["exit"]==0,
           "real_field_checked":verified["field_consistent"],"profiling_both":profile["wall_speedup"],
           "oom":measured.details()}
    write_json(out/"rig-offline.json",proof)
    return proof


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bank",type=Path,required=True)
    p.add_argument("--material",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--image",default="lwmb-c16:runtime")
    a=p.parse_args()
    print(json.dumps(run(a.image,a.bank,a.material,a.out),allow_nan=False))


if __name__=="__main__":
    main()
