"""Freeze, run and independently evaluate C10 commercial integration editions."""
import argparse
import math
import json
from pathlib import Path
import subprocess
from tasks.flagship.artifacts import sha
from tasks.flagship.measurement import observer_docker
from tasks.c10.author.native_driver import qualification
from .provider import Train
from .evaluation import evaluate

ROOT=Path(__file__).resolve().parents[3]

def read(p):return json.loads(Path(p).read_bytes())



def native_latency_admission(certificate, cert):
    """Reconcile the platform-sensitive latency award with all original measurements."""
    from ..host.grade import CARD
    from .reviewed_score import operating_points

    evidence = certificate.resolve().parent / 'ledger/credited-evidence.json'
    observations = read(evidence)
    latency, capacity = operating_points(observations)
    trials = [trial['p99_ms'] for trial in observations['load_trials']]
    points = cert['legacy']['points']
    maxima = CARD['units']
    if (set(points) != set(maxima)
            or any(points[unit] != maximum for unit, maximum in maxima.items() if unit != 'P1')
            or capacity != maxima['P2']
            or not math.isclose(points['P1'], latency, rel_tol=0, abs_tol=1e-7)
            or cert['p99_ms'] != trials
            or cert['commercial'] != 68
            or not math.isclose(cert['total'], 0.32 * sum(points.values()) + 68,
                                rel_tol=0, abs_tol=1e-7)):
        raise ValueError('Native reference differs beyond the measured latency award')
    return evidence, {'p99_ms': trials, 'latency_points': latency, 'witness_total': cert['total']}

def freeze(parent,root,*,allow_native_latency_variance=False):
    old=read(parent);root=Path(root).resolve();train=root/'materials'
    c={k:old[k] for k in ('clearing','driver','legacy','vendor_base','anchors','repair_baseline')}
    c['legacy']=str(ROOT/'tasks/c10/host/legacy.go')
    c.update(edition="commercial-train-3.2",images={"c10":old['images']['c10']},image_ids={k:v for k,v in old["image_ids"].items() if k in (old['images']['c10'],'postgres:15-alpine')},train=str(train))
    c["native_runtime"] = qualification(c)
    checks=[root/'positive/result.json',root/'v2-submission/result.json',root/'mutations/tip-score/result.json',
            root/'mutations/no-history-score/result.json',root/'workstation-qualified/qualification.json',
            root/'workstation-qualified/receipts/visibility.json']
    pos,neg,tip,latest=(read(p) for p in checks[:4])
    if any(v.get("revision")!="3.2" for v in (pos,neg,tip,latest)):raise ValueError("repeat acceptance using the current observer")
    certificate=root/'certificate.json'
    cert=read(certificate)
    if cert.get("native_runtime") != c["native_runtime"]:
        raise ValueError("Repeat C10 reference certification on these native engines")
    if (cert.get('edition')!="commercial-train-3.2" or cert['reproducible']!=[True]*5
            or cert['commercial_items']!=len(pos['items']) or not all(x for group in cert['schema'] for x in group)):
        raise ValueError("missing reproducible witness from a single five-release chain")
    if allow_native_latency_variance:
        evidence, c['native_latency_admission'] = native_latency_admission(certificate, cert)
        checks.append(evidence)
    elif abs(cert['total']-100)>1e-7:
        raise ValueError("missing full-score witness from a single five-release chain")
    checks.append(certificate)
    if not math.isfinite(cert['total']) or not all(math.isfinite(x['total']) for x in (pos,neg,tip,latest)):
        raise ValueError("invalid control score")
    for stage,groups in enumerate((2,5,7,7,7),1):
        path=root/f'positive/interactive-{stage}.json'
        pairs=read(path)
        if len(pairs)!=groups or any(row['status']!='received' or len(set(row['indices']))!=2 for row in pairs):
            raise ValueError("missing persistent line response on the witness")
        checks.append(path)
    diagnostics=root/'positive/commitment-diagnostics.json'
    outcomes=read(diagnostics)
    if (outcomes['issued'],outcomes['contract_net_correct'],outcomes['nonzero_consistent_originals'])!=(120,120,120):
        raise ValueError("incomplete witness booking coverage")
    checks.append(diagnostics)
    if abs(pos['total']-68)>1e-7 or neg['total']!=0:raise ValueError("commercial controls failed")
    if len(pos['items'])!=201 or set(neg['items'])!=set(pos['items']) or not all(
        abs(v['points']-v['maximum'])<1e-9 and neg['items'][k]['points']==0 for k,v in pos['items'].items()
    ):raise ValueError("missing positive or negative cell observation")
    if tip['total']>=15 or latest['total']>=40:raise ValueError("mutated submissions pass too many contracts")
    if [x['available_proposals'] for x in read(checks[4])]!=[0,262,268,271,259]:raise ValueError("incomplete issued history")
    desks=read(checks[4])
    if not all(row.get('immutable_archive') and row.get('canary_quota')==2 and row.get('annex_files')==(32 if i>=4 else 0) for i,row in enumerate(desks,1)):
        raise ValueError("missing immutable delivery or quota qualification")
    visibility=read(checks[5])
    if len(visibility)!=5 or any(x['private_marker_hits'] for x in visibility):raise ValueError("workstation isolation check failed")
    baseline=Path(c['clearing']['materials']).resolve()
    original={str(Path(p).resolve()):h for p,h in old['frozen_files'].items() if Path(p).is_relative_to(baseline)}
    for key in ('driver','anchors','repair_baseline','vendor_base'):
        path=str(Path(c[key]).resolve()); original[path]=old['frozen_files'][path]
    inventory=str(Path(c['clearing']['inventory']).resolve());original[inventory]=old['frozen_files'][inventory]
    files=[*checks,*train.rglob('*'),*(ROOT/'tasks/c10').rglob('*'),*(ROOT/'tasks/flagship').rglob('*'),*(ROOT/'scripts/c10_claude').glob('*.py'),ROOT/'tasks/codex_client.py',ROOT/'tasks/codex_trace.py',ROOT/'tasks/native_platform.py']
    c['frozen_files']=original|{str(p):sha(p) for p in files if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc' and p.name!='README.md'}
    c['scores']={'existing':32,'board':54,'commitments':14}
    verify(c)
    with (root/'freeze.json').open('x') as f:json.dump(c,f,indent=2)
    print("frozen",len(c['frozen_files']),"files,",len(pos['items']),"new score cells",flush=True)


def verify(c):
    if c.get('edition')!='commercial-train-3.2' or c['scores']!={'existing':32,'board':54,'commitments':14}:raise ValueError("wrong edition")
    for tag,ident in c['image_ids'].items():
        for cli in ([["docker"]] if tag.startswith("postgres") else [["docker"],observer_docker()]):
            if subprocess.check_output([*cli,'image','inspect','--format','{{.Id}}',tag],text=True).strip()!=ident:
                raise RuntimeError("wrong image: "+tag)
    if "native_runtime" in c and qualification(c) != c["native_runtime"]:
        raise RuntimeError("C10 native execution engines or artifacts differ from the qualification")
    for p,h in c['frozen_files'].items():
        if sha(p)!=h:raise RuntimeError('frozen input changed: '+p)
    # Bind the running checkout as well as the objects named in the manifest.
    roots=[Path(p).parents[3] for p in c['frozen_files'] if p.endswith('/tasks/c10/train/pilot.py')]
    if len(roots)!=1:raise RuntimeError('unidentified grader source')
    for path,h in c['frozen_files'].items():
        p=Path(path)
        if p.is_relative_to(roots[0]/'tasks') or p.is_relative_to(roots[0]/'scripts/c10_claude'):
            here=ROOT/p.relative_to(roots[0])
            if not here.is_file() or sha(here)!=h:raise RuntimeError('executing a different grading edition: '+str(here))


def grade(c,run):
    from tasks.flagship.run_codex import freeze_digest
    verify(c);manifest=read(run/'manifest.json')
    if manifest['freeze_sha256']!=freeze_digest(c):raise ValueError("wrong trial freeze")
    if (run/'grading').exists():raise FileExistsError("preserve prior grades; use a fresh grading workspace")
    import tempfile
    import os
    # Keep host exceptions and intermediate legacy-only scores outside the official
    # result directory. The complete composite score is published last.
    with tempfile.TemporaryDirectory(prefix="c10-review-",dir=run.parent) as tmp:
        scratch=Path(tmp)
        for name in ('trace','releases','receipts','artifacts','manifest.json'):
            (scratch/name).symlink_to(run/name)
        _grade_into(c,scratch,manifest)
        for name in ('audit','rebuild'):
            if not (run/name).exists():os.replace(scratch/name,run/name)
        os.replace(scratch/'grading',run/'grading')


def _grade_into(c,run,manifest):
    from tasks.flagship import model_grade
    legacy=model_grade.run('c10',run,c)
    # Store the original C10 grade separately before assembling the new fixed scorecard.
    from .reviewed_score import revise,attribution
    from tasks.flagship.model_grade import read_blame
    evidence=read(run/'grading/credited-evidence.json')
    legacy=revise(legacy,evidence)
    audit=read_blame(run/'artifacts'/(manifest['turns'][-1]['source']+'.tar.gz'))
    legacy['points']['A1']=attribution(audit,c['clearing']['materials'],evidence)
    legacy['total']=sum(legacy['points'].values())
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
    parser.add_argument('--allow-native-latency-variance', action='store_true',
                        help='Accept a measured latency-only difference in the native reference')
    args=parser.parse_args()
    if args.allow_native_latency_variance and args.operation != 'freeze':
        parser.error('--allow-native-latency-variance applies only to freeze')
    if args.operation=='freeze':
        freeze(args.config,args.target,allow_native_latency_variance=args.allow_native_latency_variance)
    else:
        cfg=read(args.config)
        if args.operation=='run':
            verify(cfg)
            from tasks.flagship.run_codex import run_workshop
            run_workshop('c10',args.target,cfg,Train(cfg['train'],**cfg['clearing']))
        else:grade(cfg,args.target.resolve())
