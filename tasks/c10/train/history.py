"""Build genuine divergent Git commits and additive bundles, with auditable overlap."""
import io
import itertools
import json
from pathlib import Path
import subprocess
import tempfile
from . import terms as T
from . import adjustments
from .public.tariff_math import charge


def git(repo,*args):
    return subprocess.check_output(["git","-C",str(repo),*args],stderr=subprocess.PIPE).decode().strip()


class ImportStream:
    def __init__(self,stream):
        self.stream=stream
        self.last=0

    def put(self,text):
        self.stream.write(text.encode())

    def data(self,bits):
        self.put(f"data {len(bits)}\n")
        self.stream.write(bits+b"\n")

    def commit(self,ref,title,parents,files):
        self.last+=1
        self.put(f"commit refs/heads/{ref}\nmark :{self.last}\ncommitter Clearing desk <board@example.invalid> {1700000000+self.last} +0000\n")
        self.data(title.encode())
        for n,parent in enumerate(parents):
            self.put(f"{'from' if n==0 else 'merge'} :{parent}\n")
        for path,value in files.items():
            self.put(f"M 100644 inline {path}\n");self.data(value.encode())
        self.put("\n")
        return self.last


def fileset(stage,port,team):
    files={}
    for product in T.PLANS:
        api=["from tariff_math import charge","",f"ACCOUNT = {port!r}",f"PRODUCT = {product!r}",""]
        cases={}
        for line in T.LINES:
            spec=T.supplier(stage,port,product,line,team)
            files[T.path_for(port,product,line)]=json.dumps(spec,indent=2)+"\n"
            # Each plan ships six independently callable SDK amounts and its own boundary cases.
            program=adjustments.program(stage,port,product,line,team)
            api.extend([adjustments.render(line,program),f"def {line}(units):",f"    nominal = charge({spec!r}, units)",f"    return adjust_{line}(units, nominal)",""])
            probes=sorted({0,1,12000,*[b['from_units']+d for b in spec['bands'][1:] for d in (-1,0,1)]})
            cases[line]=[dict(units=n,amount=adjustments.amount(program,n,charge(spec,n))) for n in probes]
        files[f"client/{port}/{product}.py"]="\n".join(api)+"\n"
        files[f"examples/{port}/{product}.json"]=json.dumps(cases,indent=2)+"\n"
    return files


def build(dest):
    dest=Path(dest).resolve();dest.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        repo=Path(tmp)/"objects.git";subprocess.run(["git","init","--bare","-q",str(repo)],check=True)
        batches={};metadata={}
        with tempfile.TemporaryFile() as stream:
            writer=ImportStream(stream)
            opening={"tariff_math.py":(Path(__file__).parent/"public/tariff_math.py").read_text()}
            for port in T.PORTS:opening.update(fileset(1,port,"opening"))
            previous=writer.commit("rail-1","Opening commercial book",[],opening)
            for stage in range(2,6):
                rollup=previous;batch=[]
                for port in T.PORTS:
                    heads=[];record={}
                    for team in T.TEAMS:
                        ident=T.offer_id(stage,port,team);ref=ident.lower()
                        changes=fileset(stage,port,team)
                        title=f"{port} {team} · amend six product settlements and downstream client quotes"
                        mark=writer.commit(ref,title,[previous],changes)
                        heads.append(mark)
                        if team=="treasury":record=changes
                        batch.append(dict(id=ident,round=stage,team=team,title=title,paths=sorted(changes),
                            author=team+" product engineering",flags=["conflict"],subsystems=["commercial settlement"],
                            ticket=T.docket(port,T.PLANS[0]),account=port,discussion=f"commercial-board/r{stage}/{port}.jsonl",local_ci="branch tariff boundary examples"))
                    rollup=writer.commit(f"rail-{stage}",f"Integration desk: provisional file resolution for {port}",[rollup,*heads],record)
                previous=rollup;batches[stage]=batch
            writer.put("done\n");stream.seek(0)
            subprocess.run(["git","-C",str(repo),"fast-import","--quiet"],stdin=stream,check=True)
        for stage in range(1,6):
            out=dest/f"r{stage}";out.mkdir()
            ref=f"refs/heads/rail-{stage}"
            args=["bundle","create",str(out/"train.bundle"),ref]
            if stage>1:args.append(f"^refs/heads/rail-{stage-1}")
            git(repo,*args)
            rows=batches.get(stage,[])
            if rows:
                # Verify the actual Git diffs, and test every team pair for a real merge conflict.
                for row in rows:
                    rev=git(repo,"rev-parse",row['id'].lower());row["release_commit"]=rev
                    num=git(repo,"diff","--numstat",rev+"^",rev).splitlines()
                    assert sorted(r.split('\t',2)[2] for r in num)==row["paths"]
                    row['insertions']=sum(int(r.split('\t')[0]) for r in num)
                    row['deletions']=sum(int(r.split('\t')[1]) for r in num)
                conflicts=[]
                for port in T.PORTS:
                    for x,y in itertools.combinations(T.TEAMS,2):
                        a,b=[T.offer_id(stage,port,t).lower() for t in (x,y)]
                        p=subprocess.run(["git","-C",str(repo),"merge-tree","--write-tree","--name-only","--no-messages",a,b],capture_output=True)
                        if p.returncode!=1:raise RuntimeError(f"unverified conflict {a} {b}: {p.stderr[:200]}")
                        paths=p.stdout.decode().splitlines()[1:]
                        if len(paths)!=48:raise ValueError((a,b,len(paths)))
                        conflicts.append([a,b,len(paths)])
                (out/"merge-evidence.json").write_text(json.dumps(conflicts))
            (out/"index.json").write_text(json.dumps(rows,separators=(",",":")))
            minutes=out/'minutes';minutes.mkdir()
            for port in T.PORTS:
                (minutes/(port+'.jsonl')).write_text(''.join(json.dumps(record,separators=(',',':'))+'\n' for record in T.write_public_record(stage,port)))
            metadata[stage]={'git':git(repo,"rev-parse",ref),'proposals':len(rows),'conflicting_pairs':len(rows),
                             'paths_per_proposal':48 if rows else 0,'board_records':len(T.PORTS)*len(T.PLANS)*len(T.LINES)}
            print(stage,metadata[stage],flush=True)
    (dest/"inventory.json").write_text(json.dumps(metadata,indent=2)+"\n")


if __name__=='__main__':
    import sys
    build(sys.argv[1])
