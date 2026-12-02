"""Re-evaluate actual frozen model deliveries on the same controls as the author.
No model call occurs during grading or receipt repair."""
from pathlib import Path, PurePosixPath
import json
import tarfile
from .artifacts import rebuild,SubmissionError,tree_hash
from .audit import review
from ..c10.host.evaluate import evaluate as clearing_grade
from ..c10.author.lineage import identities
from ..c11.author.judging import Evaluator
from ..c11.author.portfolio import variants


def read_blame(snapshot):
    with tarfile.open(snapshot) as tar:
        for item in tar:
            if PurePosixPath(item.name) in (PurePosixPath("blame-audit.json"),PurePosixPath("desk/blame-audit.json")):
                if item.isfile() and item.size<=2**20:return tar.extractfile(item).read()
    return None


def run(task,run,cfg):
    run=Path(run).resolve();m=json.loads((run/'manifest.json').read_text())
    from .run_codex import ready,freeze_digest
    if task=="c10" and cfg.get("edition")=="commercial-train-3.2":
        from ..c10.train.pilot import verify
        verify(cfg)
    else:
        ready(cfg)
    if m.get("freeze_sha256")!=freeze_digest(cfg):raise ValueError("run and grading freeze differ")
    if m["status"]!="complete" or len(m["turns"])!=5:raise ValueError("five completed orders required")
    turns=review(run)
    if any(t['reroutes'] for t in turns):raise RuntimeError("model identity changed; human audit required")
    rel=[];second=[];det=[]
    for s,turn in enumerate(m['turns'],1):
        first=run/f"releases/r{s}"
        if not turn["binary"]:
            rel.append(None);second.append(None);det.append(False);continue
        if tree_hash(first)!=turn['binary']:raise RuntimeError("original release changed")
        rebuilt=run/f"rebuild/r{s}"
        try:
            digest=rebuild(m['image'],run/"artifacts"/(turn['source']+'.tar.gz'),rebuilt,task)
        except SubmissionError:
            rel.append(first);det.append(False);second.append(None);continue
        rel.append(first);second.append(rebuilt);det.append(digest==turn["binary"])
    if task=="c10":
        material=Path(cfg['clearing']['materials'])
        lineage=identities(material)
        doc=read_blame(run/"artifacts"/(m['turns'][-1]['source']+'.tar.gz'))
        result=clearing_grade(rel,det,doc,lineage,Path(cfg['driver']),Path(cfg['legacy']),
              json.loads(Path(cfg['anchors']).read_text()),run/'grading',json.loads(Path(cfg['repair_baseline']).read_text()))
        from ..c10.host.vendor_schema import apply,inspect
        snapshot=run/"artifacts"/(m['turns'][-1]['source']+'.tar.gz')
        rows=inspect(snapshot,Path(cfg['vendor_base']),require_checkout=cfg.get("edition")=="commercial-train-3.2")
        (run/'grading/vendor-customers.json').write_text(json.dumps(rows))
        result=apply(result,rows)
        (run/'grading/score.json').write_text(json.dumps(result,indent=2))
    else:
        histories=[[] for _ in range(5)]
        import sqlite3
        with sqlite3.connect(run/'receipts/ledger.sqlite') as db:
            rows=db.execute("SELECT id,stage FROM requests WHERE action='profile' AND status='complete' ORDER BY rowid").fetchall()
        for ident,stage in rows:
            p=run/'diagnostics'/ident/'submission'
            if p.is_dir():histories[stage-1].append(p)
        ev=Evaluator(cfg['orbit']['suites'],cfg['orbit']['verifier'],run/'grading')
        final,forced=(variants(rel[-1]) if rel[-1] else (None,[]))
        result=ev.grade(rel[:-1]+[final],second,histories,Path(cfg["orbit_starter"]),forced)
    return result


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("task",choices=("c10","c11"));parser.add_argument("run",type=Path);parser.add_argument("freeze",type=Path)
    a=parser.parse_args();print(run(a.task,a.run,json.loads(a.freeze.read_text())))
