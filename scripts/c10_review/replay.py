"""Apply 3.1 to a sealed 3.0 model submission. No inference or substituted timings."""
import json
from pathlib import Path
from tasks.flagship.artifacts import tree_hash,sha
from tasks.flagship.run_codex import freeze_digest
from tasks.flagship.model_grade import read_blame
from tasks.c10.train.pilot import verify
from tasks.c10.train.evaluation import evaluate
from tasks.c10.train.reviewed_score import revise,attribution
from tasks.c10.host.grade import grade
from tasks.c10.host.vendor_schema import apply


def replay(original,config,run,out):
    out.mkdir(parents=True,exist_ok=False)
    read=lambda p:json.loads(p.read_bytes())
    old=read(original);current=read(config);verify(current)
    manifest=read(run/'manifest.json')
    if (old['edition']!='commercial-train-3' or manifest['freeze_sha256']!=freeze_digest(old)
        or manifest['status']!='complete' or len(manifest['turns'])!=5):
        raise ValueError("unsupported run or original freeze")
    releases=[]
    for t in manifest['turns']:
        source=run/'artifacts'/(t['source']+'.tar.gz')
        if sha(source)!=t['source']:raise ValueError('source changed')
        release=run/f"releases/r{t['stage']}"
        if t['binary'] and tree_hash(release)!=t['binary']:raise ValueError('executable changed')
        releases.append(release if t['binary'] else None)
    evidence=read(run/'grading/credited-evidence.json')
    old_grade=apply(grade(evidence),read(run/'grading/vendor-customers.json'))
    if old_grade!=read(run/'grading/legacy-score.json'):raise ValueError('inconsistent original ledger score')
    from tasks.c10.host.vendor_schema import inspect
    schema=inspect(source,Path(current['vendor_base']),require_checkout=True)
    legacy=revise(apply(grade(evidence),schema),evidence)
    legacy['points']['A1']=attribution(read_blame(source),current['clearing']['materials'],evidence)
    legacy['total']=sum(legacy['points'].values())
    board=evaluate(releases,out/'commercial')
    result=dict(edition=current['edition'],original=read(run/'grading/score.json')['total'],
                score=.32*legacy['total']+board['total'],legacy=legacy,commercial=board['total'],
                original_timings=[t['p99_ms'] for t in evidence['load_trials']],
                receipt_sha256=sha(run/'grading/credited-evidence.json'),schema=schema,
                sources=[t['source'] for t in manifest['turns']])
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    return result
if __name__=='__main__':
    import sys
    print(replay(*(Path(x).resolve() for x in sys.argv[1:]))['score'])
