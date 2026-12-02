"""Exercise each live workstation, actual PR interfaces, future isolation and handovers."""
import json
from pathlib import Path
import shlex
from tasks.flagship.desk import Workshop
from tasks.flagship.visibility import audit_desk
from .provider import Train


def check(cfg,material,folder):
    spec=json.loads(Path(cfg).read_text());material=Path(material).resolve()
    provider=Train(train=material,**spec['clearing'])
    proof=[]
    with Workshop("c10",folder,spec['images']['c10'],provider) as d:
        for stage in range(1,6):
            prompt=d.open(stage)
            def call(cmd):
                out=d.shell(cmd)
                if out['exit_code']!=0:raise RuntimeError((cmd,out['output'][-650:]))
                return out['output']
            call(f"git rev-parse refs/vendors/rail-{stage} && test -f commercial-board/COMMERCIAL.md")
            n=int(call(f"python3 commercial-board/export_offers.py {stage} | wc -l").strip())
            assert n==(2160 if stage==1 else 6480)
            sdk_count=int(call(f"python3 commercial-board/export_offers.py {stage} --sdk | wc -l").strip())
            assert sdk_count==(360 if stage==1 else 1080)
            count=0
            if stage>1:
                count=int(call(f"repo-cli pr-index --round {stage} | wc -l").strip())
                assert count==[262,268,271,259][stage-2]
                first=json.loads((material/f'r{stage}/index.json').read_bytes())[0]
                call(f"repo-cli pr-view {first['id']} --path {shlex.quote(first['paths'][0])} >/tmp/vendor-diff && test -s /tmp/vendor-diff")
                call(f"repo-cli team-ping --team {first['team']} --pr {first['id']} --q 'Which executable customer changes did you ship?'")
            if stage<5:
                next_sha=json.loads((material/f'r{stage+1}/index.json').read_bytes())[0]['release_commit']
                call(f"! git cat-file -e {next_sha}^{{commit}} 2>/dev/null && test ! -d commercial-board/r{stage+1}")
            call("test ! -e /work/scorecard.json && test ! -e /work/tasks/c10/train && test ! -e /release")
            call("echo retained > operator-note" if stage==1 else "test \u0022$(cat operator-note)\u0022 = retained")
            d.finish_order();assert d.manifest['turns'][-1]['binary']
            proof.append(dict(stage=stage,prompt_chars=len(prompt),available_proposals=count,exported_offers=n,executable_modules=sdk_count))
            print(proof[-1],flush=True)
    audit_desk(folder)
    (Path(folder)/'qualification.json').write_text(json.dumps(proof,indent=2)+"\n")
if __name__=='__main__':
    import sys
    check(*sys.argv[1:])
