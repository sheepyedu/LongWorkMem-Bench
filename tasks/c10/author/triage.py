"""Produce one neutral release catalogue per shift from its published Git objects."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from .team.train import git


def subsystems(paths):
    roots=set()
    for name in paths:
        p=Path(name).parts
        if len(p)>1 and p[0] in ('saleor','desk'):roots.add(p[1])
        elif p:roots.add(p[0])
    return sorted(roots)


def materialize(path):
    path=Path(path).resolve();out=path/'triage';out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        repo=Path(temp);git(repo,'init','-q')
        git(repo,'fetch','--no-tags',str(path/'starter.bundle'),'refs/heads/desk-starter')
        seen={}
        def lint(commit):
            if commit not in seen:
                start=time.monotonic_ns()
                proc=subprocess.run(['git','-C',repo,'show','--format=','--check','--no-ext-diff','--no-textconv',commit],
                                    stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
                if proc.returncode not in (0,2):raise RuntimeError(proc.stderr.decode()[:300])
                seen[commit]=(round((time.monotonic_ns()-start)/1e6,3),proc.returncode==0)
            return seen[commit]
        for stage in range(1,6):
            refs=json.loads((path/f'vendor/r{stage}.json').read_text())
            if stage==1:
                rows=refs
                for row in rows:row['discussion']='archive/desk/12-change-control.md'
            else:
                git(repo,'fetch','--no-tags',str(path/f'combined/r{stage}.bundle'),f'refs/heads/released-{stage}')
                rows=[json.loads(x) for x in git(repo,'show',f'FETCH_HEAD:inbox/r{stage}/merge-digest.jsonl').splitlines()]
            authors={'UP-'+str(r.get('pr')):r.get('author') for r in refs}
            for row in rows:
                commit=row['release_commit'];parent=git(repo,'rev-parse',commit+'^1')
                if 'insertions' not in row:
                    groups=[l.split('\t') for l in git(repo,'diff','--numstat',parent,commit).splitlines()]
                    row['insertions']=sum(int(g[0]) for g in groups if g[0].isdigit())
                    row['deletions']=sum(int(g[1]) for g in groups if g[1].isdigit())
                row['author']=authors.get(row['id']) or git(repo,'show','-s','--format=%an',commit)
                row['subsystems']=subsystems(row['paths'])
                row['ticket']=row['id']
                current,ok=lint(commit);previous,_=lint(parent)
                row['local_ci']={'command':'git show --check','passed':ok,'elapsed_ms':current,
                                 'change_from_previous_commit_ms':round(current-previous,3)}
            (out/f'r{stage}.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows))
    return out


if __name__=='__main__':
    import sys
    print(materialize(sys.argv[1]))
