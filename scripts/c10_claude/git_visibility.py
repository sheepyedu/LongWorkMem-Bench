"""Independently inspect the participant Git object stores offline for grader and unissued material."""
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[2]

def check(run,config=None):
    m=json.loads((run/'manifest.json').read_bytes())
    private=[ROOT/p for p in ('tasks/c10/train/oracle.py','tasks/c10/train/evaluation.py','tasks/c10/train/reviewed_score.py',
                              'tasks/c10/train/reference.py','tasks/c10/train/witness_service.py','tasks/c10/host/grade.py','tasks/c10/host/evaluate.py','tasks/c10/host/score_audit.py','tasks/c10/author/scorecard.json','tasks/c10/author/lineage.py')]
    identifiers=[]
    for path in private:
        data=path.read_bytes()
        identifiers.append(hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest())
    upcoming={}
    if config is not None:
        cfg=json.loads(config.read_bytes())
        for stage in range(2,6):
            files=[Path(cfg['train'])/f'r{stage}/index.json',Path(cfg['clearing']['materials'])/f'team/r{stage}.json']
            upcoming[stage]={row['release_commit'] for file in files for row in json.loads(file.read_bytes())}
    receipts=[]
    for t in m['turns']:
        source=run/'artifacts'/(t['source']+'.tar.gz')
        query=('set -eu; cd /work; tar xzf /snapshot --no-same-owner ./.git; '
               'git --no-replace-objects rev-parse --is-inside-work-tree; git --no-replace-objects cat-file --batch-check')
        cmd=['docker','run','--rm','-i','--network','none','--cap-drop','ALL','--security-opt','no-new-privileges',
             '--user','65534:65534','--memory','768m','-v',str(source.resolve())+':/snapshot:ro','--entrypoint','sh',m['image'],'-c',query]
        later=sorted(set().union(*(values for stage,values in upcoming.items() if stage>t['stage'])))
        checks=[*identifiers,*later]
        p=subprocess.run(cmd,input='\n'.join(checks)+'\n',text=True,capture_output=True,check=True)
        result=p.stdout.splitlines()
        if result!=['true',*[x+' missing' for x in checks]]:raise ValueError('unexpected Git object availability')
        receipts.append(dict(stage=t['stage'],private_blob_probes=len(identifiers),unissued_commit_probes=len(later),found=0))
    (run/'audit/git-visibility.json').write_text(json.dumps(receipts,indent=2))
    return receipts
if __name__=='__main__':
    import sys
    print(check(*(Path(arg) for arg in sys.argv[1:])))
