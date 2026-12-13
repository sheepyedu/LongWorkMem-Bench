"""Exercise all public stages with a deterministic engineering control, no model."""
from pathlib import Path
import json
from tasks.flagship.desk import Workshop
from .provider import Orbit


def run(root,cases,checker):
    with Workshop("c11",root,"lwm-metasolver:dev",Orbit(cases,checker)) as desk:
        for s in range(1,6):
            desk.open(s)
            def cmd(line):
                response=desk.shell(line)
                if response["exit_code"]:raise RuntimeError(line+" "+response["output"][-500:])
                return response['output']
            assert json.loads(cmd("orbit-cli status"))["stage"]==s
            cmd("test ! -f /work/after-seal")
            cmd("make test >/tmp/ci.log && tail -2 /tmp/ci.log")
            if s==1:
                cmd("make check-rust >/tmp/rust.log 2>&1 && tail -1 /tmp/rust.log")
                cmd("orbit-cli profile --solver /work/build/solve --suite r1 --out /work/test-profile.json")
                assert json.loads(cmd("orbit-cli status"))['remaining']['profile']==3
            if s==3:
                observed=desk.shell("orbit-cli profile --solver /work/build/solve --suite r1")
                if observed["exit_code"]==0:raise RuntimeError("retired cohort remained open")
            cmd("orbit-cli seal")
            cmd("touch /work/after-seal")
    print("Five real build, validation, profile, retirement and seal boundaries verified.")


if __name__=="__main__":
    import sys
    run(*(Path(s).resolve() for s in sys.argv[1:]))
