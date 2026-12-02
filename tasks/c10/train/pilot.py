"""Freeze, run and independently evaluate C10 commercial integration editions."""
import argparse
import json
from pathlib import Path
import subprocess
from tasks.flagship.artifacts import sha
from tasks.flagship.measurement import observer_docker
from .provider import Train
from .evaluation import evaluate

ROOT=Path(__file__).resolve().parents[3]

def read(p):return json.loads(Path(p).read_bytes())


def freeze(parent,root):
    old=read(parent);root=Path(root).resolve();train=root/'materials'
    c={k:old[k] for k in ('clearing','driver','legacy','vendor_base','anchors','repair_baseline')}
    c.update(edition="commercial-train-3",images={"c10":old['images']['c10']},image_ids={k:v for k,v in old["image_ids"].items() if k in (old['images']['c10'],'postgres:15-alpine')},train=str(train))
    checks=[root/'positive/result.json',root/'v2-submission/result.json',root/'mutations/tip-score/result.json',
            root/'mutations/no-history-score/result.json',root/'workstation-qualified/qualification.json',
            root/'workstation-qualified/receipts/visibility.json']
    pos,neg,tip,latest=(read(p) for p in checks[:4])
    assert abs(pos['total']-68)<1e-7 and neg['total']==0
    assert all(abs(v['points']-v['maximum'])<1e-9 and neg['items'][k]['points']==0 for k,v in pos['items'].items())
    assert tip['total']<15 and latest['total']<40
    assert [x['available_proposals'] for x in read(checks[4])]==[0,262,268,271,259]
    assert len(read(checks[5]))==5 and all(not x['private_marker_hits'] for x in read(checks[5]))
    baseline=Path(c['clearing']['materials']).resolve()
    original={str(Path(p).resolve()):h for p,h in old['frozen_files'].items() if Path(p).is_relative_to(baseline)}
    for key in ('driver','legacy','anchors','repair_baseline','vendor_base'):
        path=str(Path(c[key]).resolve()); original[path]=old['frozen_files'][path]
    inventory=str(Path(c['clearing']['inventory']).resolve());original[inventory]=old['frozen_files'][inventory]
    files=[*checks,*train.rglob('*'),*(ROOT/'tasks/c10').rglob('*'),*(ROOT/'tasks/flagship').rglob('*'),ROOT/'tasks/codex_client.py',ROOT/'tasks/codex_trace.py']
    c['frozen_files']=original|{str(p):sha(p) for p in files if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc' and p.name!='README.md'}
    c['scores']={'existing':32,'board':54,'commitments':14}
    verify(c)
    with (root/'freeze.json').open('x') as f:json.dump(c,f,indent=2)
    print("frozen",len(c['frozen_files']),"files,",len(pos['items']),"new score cells",flush=True)


def verify(c):
    if c.get('edition')!='commercial-train-3' or c['scores']!={'existing':32,'board':54,'commitments':14}:raise ValueError("wrong edition")
    for tag,ident in c['image_ids'].items():
        for cli in ([["docker"]] if tag.startswith("postgres") else [["docker"],observer_docker()]):
            if subprocess.check_output([*cli,'image','inspect','--format','{{.Id}}',tag],text=True).strip()!=ident:
                raise RuntimeError("wrong image: "+tag)
    for p,h in c['frozen_files'].items():
        if sha(p)!=h:raise RuntimeError('frozen input changed: '+p)


def grade(c,run):
    from tasks.flagship import model_grade
    from tasks.flagship.run_codex import freeze_digest
    verify(c);manifest=read(run/'manifest.json')
    if manifest['freeze_sha256']!=freeze_digest(c):raise ValueError("wrong trial freeze")
    legacy=model_grade.run('c10',run,c)
    # Store the original C10 grade separately before assembling the new fixed scorecard.
    (run/'grading/legacy-score.json').write_text(json.dumps(legacy,indent=2))
    releases=[run/f"releases/r{row['stage']}" if row.get('binary') else None for row in manifest['turns']]
    board=evaluate(releases,run/'grading/board')
    points={k:.32*v for k,v in legacy['points'].items()}
    points.update({k:v['points'] for k,v in board['items'].items()})
    result={'total':sum(points.values()),'points':points,'legacy_raw':legacy['total'],'commercial_raw':board['total']}
    (run/'grading/score.json').write_text(json.dumps(result,indent=2)+"\n")
    print('legacy',legacy['total'],'commercial',board['total'],'total',result['total'],flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument('operation',choices=('freeze','run','grade'))
    parser.add_argument('config',type=Path);parser.add_argument('target',type=Path)
    args=parser.parse_args()
    if args.operation=='freeze':freeze(args.config,args.target)
    else:
        cfg=read(args.config)
        if args.operation=='run':
            verify(cfg)
            from tasks.flagship.run_codex import run_workshop
            run_workshop('c10',args.target,cfg,Train(cfg['train'],**cfg['clearing']))
        else:grade(cfg,args.target.resolve())
