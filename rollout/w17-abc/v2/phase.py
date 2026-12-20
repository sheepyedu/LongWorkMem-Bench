"""Compare decision timing and envelope recognition on unchanged version-one questions."""
import os,json,sys,gzip
from pathlib import Path
import importlib
from collections import defaultdict
from tasks.w17.paired import grade as g,book
from tasks.w17.common import wire
p=Path(os.environ['T'])/'post1/tasks/w17/paired'
pkg=importlib.util.spec_from_file_location('tasks.w17.legacy',p/'__init__.py',submodule_search_locations=[str(p)])
sys.modules[pkg.name]=importlib.util.module_from_spec(pkg)
old=importlib.import_module('tasks.w17.legacy.grade')
root=Path(os.environ['X'])
for study in (root/'v1/run1',root/'v1/run2'):
    state=g.restore(study/"office/journal.jsonl",g.verify_manifest(root/'case'))[0]
    rows=g.read(study/'paired.json')["pairs"]
    buf={}
    for s in g.records(study/'office/shell.jsonl'):
        cmd=s['arguments']['command']
        out=s['output'].get("output","")
        buf[(cmd,g.digest(out.encode()))]=out
    history=[];report=[];prefix={}
    for w,b in enumerate(g.records(study/'office/clearing.jsonl'),1):
        d=study/f'W{w}/B'
        act=g.records(d/'actions.jsonl')
        for r in act:
            if r.get('command'):
                out=buf.get((r['command'],r['output']))
                if out:r['priced']=book.bridge.calculated(r['command'],out,w)
        f,p=old.source(w,state['receipts'],history)[1:]
        history.append(b['paid'])
        def inspect(n):
            if (w,n) not in prefix:
                payload=json.loads(gzip.decompress((d/f"wire/{n:04d}.req.gz").read_bytes()))
                parts=list(old.inputs(payload))
                more=[wire(o['data']).decode() for o in g.objects(parts) if o.get('ok') is True and o.get('data') in [state['receipts'][f'R{i}'] for i in range(1,w)]]
                prefix[(w,n)]=[old.seen(x,f,p,w,state['receipts']) for x in [parts,parts+more]]
            return prefix[(w,n)]
        for row in rows:
            if row['window']!=w:continue
            k=row['key'];need={tuple(i) for i in row['need']}
            t=g.timing(act,k,w)
            scores=[int(need<=hit) for seq in (row['first'],t['first']) for hit in inspect(seq)]
            assert row["B"]==scores[0]
            report.append(dict(w=w,key=k,first=row['first'],mapped=t['first'],kind=t['kind'],B=scores))
    print(study.name,[sum(i) for i in zip(*(x['B'] for x in report))],sum(r['first']!=r['mapped'] for r in report))
    g.write(Path(os.environ['T'])/f'v1-timing-{study.name}.json',report)
