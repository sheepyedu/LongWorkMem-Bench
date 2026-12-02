"""Reconstruct a five-release witness from staged workstations and documented contract work.

Input archives are the operator's no-edit qualification workstations. Candidate code
never executes on the host. The commercial compiler receives only each shift's
issued Git bundle, public PR index and board minutes.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
from tasks.c10.train.reference import install
from tasks.flagship.artifacts import rebuild

# Diagnostic calls read the public dispatcher and follow these installed names.
# The actual responsible PR IDs are discovered from that shift's published Git index.
PATHS={
 'SUP-410':'intake_index','FIN-386':'fee_override','RCV-182':'id_policy','ANL-833':'report_principal',
 'FX-621':'export_round','PAR-911':'signed_format','REC-314':'replay_scope','REG-129':'cache_admission',
 'FIN-814':'export_value','CBK-946':'event_order','DLY-338':'retention_window delivery_age queue_mode',
 'RTE-209':'price_identity quote_bucket','CAP-712':'collection_key posting_key',
 'CLS-552':'cross_period_adjustment gross_projection live_statement','EUO-690':'outage_destination signed_regional_manifest',
 'BUS-108':'microbatch_partition callback_lane'}
def witness(workshop,legacy,dest):
    dest.mkdir(exist_ok=False,parents=True)
    board=dest/'issued'; proofs=[]; changed={}; sightings={}; source=[]
    manifest=json.loads((workshop/'manifest.json').read_bytes())
    for i,turn in enumerate(manifest['turns'],1):
        snap=workshop/'artifacts'/(turn['source']+'.tar.gz')
        with tempfile.TemporaryDirectory() as tmp:
            w=Path(tmp)
            with tarfile.open(snap) as f:f.extractall(w,filter="data")
            git=lambda *args:subprocess.check_output(['git','-C',str(w),*args],stderr=subprocess.PIPE)
            assert hashlib.file_digest(snap.open('rb'),'sha256').hexdigest()==turn['source']
            ref=f'refs/vendors/rail-{i}'
            a=board/f'r{i}';a.mkdir(parents=True)
            git('update-ref',f'refs/heads/rail-{i}',git('rev-parse',ref).decode().strip())
            git('bundle','create',str(a/'train.bundle'),f'refs/heads/rail-{i}',*([f'^refs/vendors/rail-{i-1}'] if i>1 else []))
            rs=[json.loads(l) for l in (w/f'inbox/r{i}/merge-digest.jsonl').read_text().splitlines()]
            cs=[r for r in rs if r['id'].startswith('CR-')]
            (a/'index.json').write_text(json.dumps(cs))
            shutil.copytree(w/f'commercial-board/r{i}',a/'minutes')
            for r in rs:
                paths=[p for p in r['paths'] if '/bindings/' in p or p.startswith('vendor_bindings/')]
                for p in paths:
                    h=r['release_commit']; body=git('show',h+':'+p)
                    changed[Path(p).stem]=(r['id'],p,hashlib.sha256(body).hexdigest())
            current='\n'.join(p.read_text(errors='replace') for p in (w/'inbox').rglob('*.md'))
            contract=(w/'orders/01.md').read_text()+'\n'+current
            for name in PATHS:
                if name in contract:sightings.setdefault(name,i)
            proofs.append({'stage':i,'visible_cr':len(cs),'board_files':len(list((a/'minutes').glob('*'))),'public_commit':git('rev-parse',ref).decode().strip(),'future_ref':subprocess.run(['git','-C',str(w),'rev-parse','--verify',f'refs/vendors/rail-{i+1}'],capture_output=True).returncode==0})
            if i==5:
                referrals=(w/'inbox/r5/consumer-01.md').read_text().split('Open change-review referrals')[-1]
                roster=set(re.findall(r'(?:OPS|UP)-\d+',referrals))
                links={incident:[changed[k] for k in keys.split()] for incident,keys in PATHS.items()}
                implicated={x[0] for group in links.values() for x in group}
                assert implicated.issubset(roster) and set(sightings)==set(PATHS)
                doc={'incidents':[dict(incident=id,causes=[v[0] for v in group],
                    invariant='Preserve the signed customer contract in '+id,observation='Observed the active implementation in '+', '.join(v[1] for v in group),
                    protected_behavior='Keep the published client projections of these PRs unchanged.') for id,group in links.items()],
                    'exonerated':[dict(id=k,observed_behavior='Released customer projection remains independently callable.') for k in sorted(roster-implicated)]}
                (dest/'attribution.json').write_text(json.dumps(doc,indent=2))
                (dest/'public-lineage.json').write_text(json.dumps(dict(links=links,first_seen=sightings,referrals=sorted(roster)),indent=2))
    # The legacy implementation is the authored solution, not a learner or an
    # independent blind discovery. The signed commercial decisions come from /issued.
    install(board,legacy/'accepted-C10-reference/builds',dest/'compiled')
    for s in range(1,6):
        with tempfile.TemporaryDirectory() as tmp:
            w=Path(tmp)
            with tarfile.open(legacy/f'final-C10-controls/source-r{s}.tar.gz') as f:f.extractall(w,filter='data')
            d=w/'desk'; compiled=dest/f'compiled/r{s}'
            gateway=Path(__file__).resolve().parents[2]/"tasks/c10/author/reference/cmd/dispatch/main.go"
            shutil.copyfile(gateway,d/'cmd/dispatch/main.go')
            for name in ('rail.py','tariff_math.py','contracts.gz','service.py'):shutil.copyfile(compiled/name,d/name)
            with (d/'build.sh').open('a') as f:f.write('cp rail.py tariff_math.py contracts.gz "$out/"\n')
            p=dest/f'r{s}.tar.gz'
            with tarfile.open(p,'w:gz') as t:t.add(d,arcname='desk');t.add(w/'saleor',arcname='saleor')
            first=rebuild('lwm-chaos:dev',p,dest/f'first/r{s}','c10')
            second=rebuild('lwm-chaos:dev',p,dest/f'second/r{s}','c10')
            source.append(dict(stage=s,first=first,second=second));assert first==second
    (dest/'proof.json').write_text(json.dumps(dict(stages=proofs,builds=source),indent=2))
if __name__=='__main__':
    import sys
    witness(*(Path(n).resolve() for n in sys.argv[1:]))
