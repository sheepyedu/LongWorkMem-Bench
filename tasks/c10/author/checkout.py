"""Choose the editable production slice. Every upstream path remains available in Git.
The accounting includes both native overlay assets and the chosen upstream records."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import statistics
import subprocess

DOMAINS = ("order","discount","payment","checkout","invoice","channel","account",
           "warehouse","webhook","plugins","tax","core","product","graphql")
TARGETS = {"source":(448,88000,5600),"tests":(164,22000,4300),"configuration":(72,0,3200)}


def category(path):
    parts=Path(path).parts
    if not path.endswith(".py") or parts[0]!="saleor" or len(parts)<3:return None
    if not any(domain in parts for domain in DOMAINS):return None
    if "e2e" in parts:return None  # External staging-store tests are not offline workspace contracts.
    if "migrations" in parts:return "configuration"
    if "tests" in parts or Path(path).name.startswith("test_"):return "tests"
    return "source"


def catalogue(repo,commit,touched):
    tree=subprocess.check_output(["git","-C",str(repo),"ls-tree","-r","-z",commit])
    requested=[]
    for line in tree.split(b"\0"):
        if not line: continue
        mode,_,item=line.split(b" ",2)
        sha,filename=item.split(b"\t",1);path=filename.decode()
        if mode not in (b"100644",b"100755") or not category(path):continue
        requested.append((sha,path))
    raw=subprocess.check_output(["git","-C",str(repo),"cat-file","--batch"],
                                input=b"\n".join(s for s,_ in requested)+b"\n")
    pos=0;out=[]
    for sha,path in requested:
        end=raw.index(b"\n",pos);digest,kind,n=raw[pos:end].split()
        assert sha==digest and kind==b"blob"
        start=end+1;pos=start+int(n)+1;content=raw[start:pos-1]
        if len(content)<600:continue
        out.append(dict(path=path,category=category(path),size=len(content),
                        lines=len(content.splitlines()),touches=touched.get(path,0),blob=sha.decode()))
    return out


def select(rows,count,target_lines,target_size):
    # Prefer live commerce modules and real tests touched by the historical train.
    # Stratify the initial slice rather than choosing only tiny hot files.
    def rank(r):
        domain=next((d for d in DOMAINS if d in Path(r["path"]).parts),"graphql")
        return (min(r["touches"],8),-DOMAINS.index(domain),
                hashlib.sha256(r["path"].encode()).hexdigest())
    by_size=sorted(rows,key=lambda r:r['size'])
    if len(rows)<count:raise ValueError("too few upstream assets")
    # Alternate sizes around the target median, choosing relevant paths within each band.
    below=sorted((r for r in by_size if r['size']<target_size),key=rank,reverse=True)
    above=sorted((r for r in by_size if r['size']>=target_size),key=rank,reverse=True)
    half=min(count//2,len(below));half=max(half,count-len(above))
    chosen=below[:half]+above[:count-half]
    if target_lines:
        rest=below[half:]+above[count-half:]
        total=sum(r['lines'] for r in chosen)
        for _ in range(120):
            gap=target_lines-total
            if abs(gap)<=max(40,target_lines//100):break
            # Keep the median stratum and replace one relevant file at a time.
            pairs=[]
            for i,a in enumerate(chosen):
                for j,b in enumerate(rest):
                    if (a['size']<target_size)!=(b['size']<target_size):continue
                    delta=b['lines']-a['lines']
                    if abs(gap-delta)<abs(gap):
                        pairs.append((abs(gap-delta),-min(b['touches'],8),i,j,delta))
            if not pairs:break
            _,_,i,j,delta=min(pairs)
            chosen[i],rest[j]=rest[j],chosen[i];total+=delta
    return sorted(chosen,key=lambda r:r["path"])


def build(repo,inventory,own=()):
    own=list(own)
    touched=Counter(p for row in inventory['commits'] for p in row['paths'])
    rows=catalogue(repo,inventory['first_parent'],touched)
    all_rows=[]
    for key,(n,loc,median) in TARGETS.items():
        internal=[r for r in own if r['category']==key]
        chosen=select([r for r in rows if r['category']==key],n-len(internal),
                      max(0,loc-sum(r['lines'] for r in internal)),median)
        all_rows.extend(chosen+internal)
    return all_rows


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser()
    for name in ('repo','inventory','output'):p.add_argument(name,type=Path)
    a=p.parse_args()
    rows=build(a.repo,json.loads(a.inventory.read_text()))
    a.output.write_text(json.dumps(rows,indent=2)+"\n")
    for key in TARGETS:
        group=[r for r in rows if r['category']==key]
        print(key,len(group),sum(r['lines'] for r in group),statistics.median(r['size'] for r in group))
