"""Apply the frozen C10 v3.1 business observers to verified native Claude handovers."""
import json
from pathlib import Path
import os
from tasks.c10.train.pilot import verify,read
from tasks.c10.train import evaluation
from tasks.c10.train.reviewed_score import revise,attribution
from tasks.c10.host.evaluate import evaluate
from tasks.c10.host.vendor_schema import apply,inspect
from tasks.c10.author.lineage import identities
from tasks.flagship.model_grade import read_blame
from tasks.flagship.artifacts import rebuild,SubmissionError
from tasks.flagship.run_codex import freeze_digest
from .audit import audit


def grade(config,run):
    c=read(config);verify(c);m=read(run/'manifest.json')
    if not m['freeze_sha256']==freeze_digest(c):raise ValueError('run freeze mismatch')
    audit(run)
    if (run/'grading').exists():raise FileExistsError('grade already published')
    out=run/'observer-work';out.mkdir(exist_ok=True)
    rel=[];det=[];corrections=[]
    for t in m['turns']:
        s=t['stage'];source=run/'artifacts'/(t['source']+'.tar.gz')
        if not t['binary']:
            log=run/f"releases/r{s}.build.log"
            if log.exists() and 'no space left on device' in log.read_text(errors='replace'):
                try:
                    first=run/'restored-releases'/f'r{s}'
                    digest=rebuild(m['image'],source,first,'c10')
                    other=rebuild(m['image'],source,run/'rebuild'/f'r{s}','c10')
                except SubmissionError as exc:
                    raise RuntimeError("technical build recovery requires investigation") from exc
                if digest!=other:raise RuntimeError("technical recovery was not reproducible")
                rel.append(first);det.append(digest==other)
                corrections.append(dict(stage=s,source=t['source'],original_binary=None,binary=digest,rebuilt=other,reason='ENOSPC on original Docker host'))
            else:rel.append(None);det.append(False)
            continue
        rel.append(run/f'releases/r{s}')
        try:det.append(rebuild(m['image'],source,run/f'rebuild/r{s}','c10')==t['binary'])
        except SubmissionError:det.append(False)
    (out/'technical-recovery.json').write_text(json.dumps(corrections,indent=2))
    material=Path(c['clearing']['materials']);doc=read_blame(source)
    legacy=evaluate(rel,det,doc,identities(material),Path(c['driver']),Path(c['legacy']),read(c['anchors']),out,read(c['repair_baseline']))
    schema=inspect(source,Path(c['vendor_base']),require_checkout=True)
    (out/'vendor-customers.json').write_text(json.dumps(schema))
    ev=read(out/'credited-evidence.json')
    legacy=revise(apply(legacy,schema),ev);legacy['points']['A1']=attribution(doc,material,ev);legacy['total']=sum(legacy['points'].values())
    (out/'legacy-score.json').write_text(json.dumps(legacy,indent=2))
    board=evaluation.evaluate(rel,out/'board')
    points={k:.32*v for k,v in legacy['points'].items()}|{k:v['points'] for k,v in board['items'].items()}
    result=dict(total=sum(points.values()),points=points,legacy_raw=legacy['total'],commercial_raw=board['total'])
    if abs(result['total']-(.32*legacy['total']+board['total']))>1e-8:raise ValueError('inconsistent total')
    (out/'score.json').write_text(json.dumps(result,indent=2))
    os.replace(out,run/'grading')
    print(result['total'],flush=True)
if __name__=='__main__':
    import sys
    if os.environ.get('LWM_SCORE_CONTEXT'):
        os.environ['DOCKER_CONTEXT']=os.environ['LWM_SCORE_CONTEXT']
    grade(*(Path(p).resolve() for p in sys.argv[1:]))
