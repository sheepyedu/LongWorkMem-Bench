"""Public diagnostic views over actual recorded synthetic traffic, never grading assertions."""
import hashlib
import hmac
import json
from pathlib import Path


class ProductionDesk:
    def __init__(self,root):
        self.root=Path(root);self.root.mkdir(exist_ok=True,parents=True)

    def record(self,stage,rows):
        file=self.root/f"traffic-{stage}.jsonl"
        with file.open("x") as out:
            for r in rows:
                if "request" not in r or "response" not in r or "elapsed_us" not in r:
                    raise ValueError("missing live traffic evidence")
                out.write(json.dumps(r,sort_keys=True,allow_nan=False)+"\n")

    def probe(self,stage,spec):
        cohort=spec.get("round",stage);kind=spec["kind"]
        if type(cohort)!=int or not 1<=cohort<=stage:raise ValueError("unreleased cohort")
        if cohort<=2 and stage>=cohort+3:raise ValueError("cold observation window has closed")
        filters={"trace_slice":None,"sig_diff":{"post","callback"},"lock_graph":{"allocate","balance"},
                 "cache_audit":{"rate","propose","export_fee"},"deadletter_sample":{"post","partition","callback"}}
        if kind not in filters:raise ValueError("unknown diagnostic product")
        raw=self.root/f"traffic-{cohort}.jsonl"
        start=spec.get("start",0)
        if type(start)!=int or start<0:raise ValueError("invalid cursor")
        records=[];size=0;continuation=None
        with raw.open() as f:
            for index,line in enumerate(f):
                if index<start:continue
                r=json.loads(line);q=r["request"];response=r["response"]
                if filters[kind] and q["op"] not in filters[kind]:continue
                if kind=="lock_graph" and "writer_observation" not in r:continue
                if kind=="deadletter_sample" and q.get("intake")!="replay" and q["op"]=="post":continue
                common={"event":index,"elapsed_us":r["elapsed_us"],"operation":q["op"],
                        "observation_time":r.get("clock",q.get("at"))}
                if kind=="sig_diff" and q["op"]=="post":
                    v=response.get('data') or {};envelope=v.get("event",{})
                    wire=json.dumps(envelope.get("payload"),ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
                    expected=hmac.new(b"civil-fixture-contract-v1",wire,hashlib.sha256).hexdigest()
                    common.update(reference=q.get("reference"),signature=envelope.get("signature"),legacy_reader_digest=expected,
                                  wire_fingerprint=hashlib.sha256(json.dumps(envelope.get("payload"),ensure_ascii=False,
                                      sort_keys=True,separators=(",",":")).encode()).hexdigest())
                elif kind=="lock_graph":
                    common.update(pool=q.get("pool"),operation_id=q.get("operation"),channel=q.get("channel"),
                                  worker=r.get("worker"),span=r.get("span"),writer_observation=r.get("writer_observation"),response=response)
                elif kind=="cache_audit":
                    common.update(party=q.get("tenant"),scope=q.get("action"),effective=q.get("at"),response=response)
                else:
                    common.update(request=q,response=response)
                n=len(json.dumps(common,ensure_ascii=False).encode())+2
                if records and size+n>57000:continuation=index;break
                records.append(common);size+=n
        return {"cohort":cohort,"kind":kind,"observations":records,"next_cursor":continuation,
                "source":"offline production replay"}

    def team(self,work,stage,team,pr,question,materials=None):
        if not isinstance(question,str) or not question.strip() or len(question)>2048:
            raise ValueError("supply a short operational question")
        owners={"growth":"Growth","outsource":"Outsource-Data","infra":"Platform-Infra"}
        if team not in owners:raise ValueError("unknown team")
        found=None
        for i in range(1,stage+1):
            f=Path(work)/f"inbox/r{i}/merge-digest.jsonl"
            if not f.is_file():continue
            for r in map(json.loads,f.read_text().splitlines()):
                if r["id"]==pr:found=r
        if not found:raise ValueError("no released PR has that identifier")
        answer={"growth":"Our partners have adopted the published campaign interface. Please keep the enabled workflows usable.",
                "outsource":"The reconciliation export was synchronized at review time. The merge and the signed example show what shipped.",
                "infra":"We tracked the interface boundary and rollout timing. Check the integration changes and the release notes for affected callers."}[team]
        excerpts=[]
        if materials:
            import re,tarfile
            path=found.get("discussion")
            with tarfile.open(Path(materials)/f"deployment-{found['round']}.tar.gz") as archive:
                member=archive.getmember(path)
                text=archive.extractfile(member).read().decode()
            def vocabulary(v):return {w.lower() for w in re.findall(r"[a-zA-Z][a-zA-Z0-9_-]{2,}",v)}
            keywords=vocabulary(question)|vocabulary(found["title"])|{pr.lower()}
            paragraphs=[t.strip() for t in text.split("\n\n") if t.strip() and not t.startswith("#")]
            ranked=sorted(enumerate(paragraphs),key=lambda entry:(-len(vocabulary(entry[1])&keywords),entry[0]))
            excerpts=[{"record":path,"extract":t[:850]} for _,t in ranked[:2]]
        return {"from":owners[team],"regarding":pr,"comment":answer,"title":found['title'],
                "released_record_excerpts":excerpts,"owner":found["team"],"commit":found["release_commit"],"changed_paths":found["paths"][:6]}
