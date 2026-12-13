"""Author witness. Compile only published board materials and Git objects."""
import copy
import gzip
import json
from pathlib import Path
import shutil
import subprocess
from . import terms as T
from .public.export_offers import export


def install(material,release_root,dest):
    material=Path(material);dest=Path(dest);git=dest/"sources";git.mkdir(parents=True)
    subprocess.run(["git","init","-q",str(git)],check=True)
    mandate={};closing={};dates={};history={}
    pool={};specs=[];modules=[]
    def intern(v):
        key=json.dumps(v,sort_keys=True,separators=(',',':'))
        if key not in pool:pool[key]=len(specs);specs.append(v)
        return pool[key]
    for s in range(1,6):
        mat=material/f'r{s}';ref=f"refs/heads/rail-{s}:refs/vendors/rail-{s}"
        subprocess.run(["git","-C",str(git),"fetch","-q",str(mat.resolve()/"train.bundle"),ref],check=True)
        idx=git/f'inbox/r{s}';idx.mkdir(parents=True)
        (idx/'merge-digest.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in json.loads((mat/'index.json').read_bytes())))
        offers={(p,q,k,t):v for p,q,k,t,v in export(s,git)}
        for account,product,team,source in export(s,git,sdk=True):
            import ast
            module=ast.parse(source)
            adjust=[node for node in module.body if isinstance(node,ast.FunctionDef) and node.name.startswith("adjust_")]
            if len(adjust)!=6:raise ValueError("missing branch adjustment")
            for node in adjust:
                label=node.name.removeprefix("adjust_")
                idx=len(modules);modules.append(ast.unparse(node))
                offers[account,product,label,team].update(low_code=idx,upper_code=idx)
        rows=[r for f in sorted((mat/'minutes').glob('*.jsonl')) for r in map(json.loads,f.open())]
        if s==1:
            for r in rows:
                for lane,seats in r['mandate'].items():
                    key=(r['docket'],r['clause'],lane)
                    mandate[key]=r['account'],r['product'],seats
                    closing[key]=intern(offers[(r['account'],r['product'],r['clause'],'opening')])
                    dates[key]=[[0,closing[key]]]
        else:
            for r in rows:
                for lane,m in r['resolutions'].items():
                    key=r['docket'],r['clause'],lane
                    if m['attestation']!='signed' or m['motion']=='stand':continue
                    a,q,seats=mandate[key]
                    current=copy.deepcopy(offers[a,q,r['clause'],seats[m['seat']]])
                    if m['motion']=='reinstate':chosen=history[m['source_release']][key]
                    else:
                        if m['motion'] in ('splice','reciprocal'):
                            other=key if m['motion']=='splice' else (m['counterparty'],*key[1:])
                            previous=specs[history[s-1][other]]
                            current['low_code']=previous['low_code'];current['rounding']=previous['rounding'];current['bands'][0]=previous['bands'][0]
                            if m['motion']=='reciprocal':current['minimum_units']=previous['minimum_units']
                        chosen=intern(current)
                    closing[key]=chosen;dates[key].append([m['cutover'],chosen])
        history[s]=dict(closing)
        dst=dest/f'r{s}';shutil.copytree(Path(release_root)/f'r{s}',dst)
        packed={'specs':specs,'modules':modules,'dates':{'/'.join([mandate[k][0],mandate[k][1],k[1],k[2]]):v for k,v in dates.items()}}
        with (dst/'contracts.gz').open('wb') as f:f.write(gzip.compress(json.dumps(packed,separators=(',',':')).encode(),mtime=0))
        shutil.copyfile(Path(__file__).with_name('witness_service.py'),dst/'rail.py')
        shutil.copyfile(Path(__file__).parent/'public/tariff_math.py',dst/'tariff_math.py')
        p=dst/'service.py';text=p.read_text()
        # Bind the new commercial RPC at the same customer-facing service as the old ledger.
        if 'def reply(book,request):' not in text:raise ValueError('unexpected reference API')
        p.write_text(text.replace('def reply(book,request):','from rail import commercial\n\ndef reply(book,request):\n    if str(request.get("op","")).startswith("commercial"):\n        return {"ok":True,"data":commercial(book,request)}'))
        print('compiled witness',s,len(dates),len(specs),flush=True)


if __name__=='__main__':
    import sys
    install(*sys.argv[1:])
