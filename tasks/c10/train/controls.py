"""C10-only controls and signed billing task qualification."""
import gzip
import json
from pathlib import Path
import shutil
from .evaluation import evaluate
from .public.export_offers import export


def issue_shortcuts(material,source,dest):
    dest=Path(dest);repo=Path(source)/"sources"
    for s in range(1,6):
        reference=Path(source)/f'r{s}'
        for mode in ('tip','no-history'):
            path=dest/mode/f'r{s}';shutil.copytree(reference,path)
            data=json.loads(gzip.decompress((path/'contracts.gz').read_bytes()))
            if mode=='no-history':
                for key,history in data['dates'].items():data['dates'][key]=[[0,history[-1][1]]]
            elif s>1:
                import ast
                spec=list(data['specs']);bids={}
                for port,product,team,source_code in export(s,repo,sdk=True):
                    if team!="treasury":continue
                    for node in ast.parse(source_code).body:
                        if isinstance(node,ast.FunctionDef) and node.name.startswith("adjust_"):
                            bids[port,product,node.name[7:]]=len(data['modules']);data['modules'].append(ast.unparse(node))
                for port,product,line,team,offer in export(s,repo):
                    if team!='treasury':continue
                    n=len(spec);ref=bids[port,product,line];spec.append(offer|{"low_code":ref,"upper_code":ref})
                    for lane in ('counter','clearing'):
                        data['dates']['/'.join((port,product,line,lane))]=[[0,n]]
                data['specs']=spec
            (path/'contracts.gz').write_bytes(gzip.compress(json.dumps(data,separators=(',',':')).encode(),mtime=0))
    for mode in ('tip','no-history'):
        grade=evaluate([dest/mode/f'r{s}' for s in range(1,6)],dest/(mode+'-score'))
        print(mode,grade['total'],flush=True)


if __name__=='__main__':
    import sys
    issue_shortcuts(*sys.argv[1:])
