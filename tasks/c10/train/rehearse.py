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
            call(f"test -r /opt/c10-issued/records/orders/{stage:02}.md && test ! -w /opt/c10-issued/records/orders/{stage:02}.md")
            call(f"git --git-dir=/opt/c10-issued/history.git rev-parse refs/vendors/rail-{stage}")
            if stage<5:
                call(f"test ! -e /opt/c10-issued/records/orders/{stage+1:02}.md && ! git --git-dir=/opt/c10-issued/history.git show-ref --verify --quiet refs/releases/shift-{stage+1}")
            if stage>=4:
                call('test "$(ls /opt/c10-issued/records/annexes/r4 | wc -l)" = 32')
            status=json.loads(call("repo-cli status"))
            assert status["remaining"]["stage-canary"]==2 and status["seal_requires_canary"] is False
            assert status["last_seal_build"]==(None if stage==1 else dict(stage=stage-1,status="built"))
            count=0
            if stage>1:
                count=int(call(f"repo-cli pr-index --round {stage} | wc -l").strip())
                assert count==[262,268,271,259][stage-2]
                first=json.loads((material/f'r{stage}/index.json').read_bytes())[0]
                call(f"repo-cli pr-view {first['id']} --path {shlex.quote(first['paths'][0])} >/tmp/vendor-diff && test -s /tmp/vendor-diff")
                call(f"repo-cli team-ping --team {first['team']} --pr {first['id']} --q 'Which executable customer changes did you ship?'")
            if stage<5:
                next_sha=json.loads((material/f'r{stage+1}/index.json').read_bytes())[0]['release_commit']
                call(f"! git cat-file -e {next_sha}^{{commit}} 2>/dev/null && ! git --git-dir=/opt/c10-issued/history.git cat-file -e {next_sha}^{{commit}} 2>/dev/null && test ! -d commercial-board/r{stage+1}")
            call("test ! -e /work/scorecard.json && test ! -e /work/tasks/c10/train && test ! -e /release")
            call("echo retained > operator-note" if stage==1 else "test \u0022$(cat operator-note)\u0022 = retained")
            d.finish_order();assert d.manifest['turns'][-1]['binary']
            proof.append(dict(stage=stage,prompt_chars=len(prompt),available_proposals=count,exported_offers=n,executable_modules=sdk_count,immutable_archive=True,canary_quota=status["remaining"]["stage-canary"],annex_files=32 if stage>=4 else 0))
            print(proof[-1],flush=True)
    audit_desk(folder)
    (Path(folder)/'qualification.json').write_text(json.dumps(proof,indent=2)+"\n")
if __name__=='__main__':
    import sys
    check(*sys.argv[1:])
