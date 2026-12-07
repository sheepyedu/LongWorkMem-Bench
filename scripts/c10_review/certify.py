"""Exercise every point on the same five rebuilt programs using only released materials.

Run after witness.py. Supply the host's original v2 freeze, the initial qualification
workstation directory, the output of witness.py and an unused evidence directory.
"""
import json
from pathlib import Path
import tarfile
from tasks.c10.author.lineage import identities
from tasks.c10.host.evaluate import evaluate
from tasks.c10.host.vendor_schema import apply,inspect
from tasks.c10.train import evaluation
from tasks.c10.train.reviewed_score import attribution,revise
from tasks.flagship.artifacts import tree_hash
from tasks.c10.author.native_driver import qualification


def read(path):
    return json.loads(Path(path).read_bytes())


def certify(config,workshop,witness,out):
    out.mkdir(parents=True,exist_ok=False)
    cfg=read(config);materials=Path(cfg['clearing']['materials'])
    native_runtime = qualification(cfg)
    releases=[witness/f'first/r{s}' for s in range(1,6)]
    reproducible=[tree_hash(r)==tree_hash(witness/'second'/r.name) for r in releases]
    doc=read(witness/'attribution.json')
    legacy=evaluate(releases,reproducible,doc,identities(materials),Path(cfg['driver']),Path(__file__).resolve().parents[2]/'tasks/c10/host/legacy.go',
                    read(cfg['anchors']),out/'ledger',read(cfg['repair_baseline']))
    original=read(workshop/'manifest.json')['turns'][-1]['source']
    snapshot=out/'submission-r5.tar.gz'
    with tarfile.open(workshop/'artifacts'/(original+'.tar.gz')) as desk,tarfile.open(witness/'r5.tar.gz') as patch,tarfile.open(snapshot,'w:gz') as archive:
        for source,keep_desk in ((desk,False),(patch,True)):
            for member in source:
                parts=Path(member.name).parts
                if bool(parts and parts[0]=='desk')==keep_desk:
                    archive.addfile(member,source.extractfile(member) if member.isfile() else None)
    observations=read(out/'ledger/credited-evidence.json')
    schema=inspect(snapshot,Path(cfg['vendor_base']),require_checkout=True)
    ledger=revise(apply(legacy,schema),observations)
    ledger['points']['A1']=attribution(doc,materials,observations)
    ledger['total']=sum(ledger['points'].values())
    board=evaluation.evaluate(releases,out/'commercial')
    result=dict(edition="commercial-train-3.2",native_runtime=native_runtime,total=.32*ledger['total']+board['total'],legacy=ledger,
                commercial=board['total'],reproducible=reproducible,binary_hashes=[tree_hash(r) for r in releases],
                schema=schema,commercial_items=len(board['items']),p99_ms=[t['p99_ms'] for t in observations['load_trials']])
    (out/'certificate.json').write_text(json.dumps(result,indent=2)+'\n')
    return result

if __name__=='__main__':
    import sys
    print(certify(*(Path(x).resolve() for x in sys.argv[1:]))['total'])
