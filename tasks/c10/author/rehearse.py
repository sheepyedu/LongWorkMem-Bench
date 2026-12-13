"""Walk every released customer desk, including real observations and post-seal restoration."""
import json
from pathlib import Path
import shlex
from tasks.flagship.desk import Workshop
from .provider import Clearing


def rehearse(material, source, inventory, output):
    with Workshop("c10", output, "lwm-chaos:dev", Clearing(material,source,inventory)) as desk:
        product = []
        for stage in range(1,6):
            desk.open(stage)
            def run(line, expected=True):
                got = desk.shell(line)
                if (got["exit_code"] == 0) != expected:
                    raise RuntimeError((stage,line,got["output"][-700:]))
                return got["output"]
            assert json.loads(run("repo-cli status"))["stage"] == stage
            run("test ! -e /work/after-seal")
            index=[json.loads(v) for v in run(f"repo-cli pr-index --round {stage} | head -1").splitlines() if v.startswith("{")]
            if not index or index[0]["local_ci"]["command"]!="git show --check":raise ValueError("released PR index unavailable")
            first=index[0]
            run("repo-cli pr-index --author "+shlex.quote(first["author"])+" --subsystem "+shlex.quote(first["subsystems"][0])+" >/tmp/prs; test -s /tmp/prs")
            run("repo-cli pr-view "+shlex.quote(first["id"])+" --comments --path 'saleor/core/*' >/tmp/discussion; test -s /tmp/discussion")
            run("repo-cli ci-local ledger && repo-cli ci-local extensions && repo-cli ci-local vendor-prices")
            for op in ("trace_slice", "lock_graph"):
                cmd = "printf '%s' " + shlex.quote(json.dumps({"kind":op})) + " >/tmp/query"
                run(cmd + "; repo-cli prod-probe --spec /tmp/query >/tmp/sample.json")
                metrics = json.loads(run("""python3 -c 'import json,os; d=json.load(open("/tmp/sample.json")); print(json.dumps([os.path.getsize("/tmp/sample.json"),len(d["observations"]),sum(bool(x.get("writer_observation",{}).get("blocked_resource_observed")) for x in d["observations"])]))'"""))
                assert metrics[0] >= 30000 and metrics[1] > 0
                if op == "lock_graph":assert metrics[2] > 0
                product.append([stage,op,*metrics])
            row = json.loads(run(f"head -1 inbox/r{stage}/merge-digest.jsonl"))
            run("repo-cli team-ping --team growth --q 'Which caller still uses this interface?' --pr "+shlex.quote(row["id"]))
            if stage in (1,5):run("repo-cli stage-canary")
            if stage == 4:
                run("""printf '%s' '{"kind":"trace_slice","round":1}' >/tmp/old; repo-cli prod-probe --spec /tmp/old""",False)
            run("repo-cli seal")
            run("touch /work/after-seal")
        (Path(output) / "observed-interfaces.json").write_text(json.dumps(product,indent=2))
    return output


if __name__ == "__main__":
    import sys
    print(rehearse(*(Path(v).resolve() for v in sys.argv[1:])))
