"""Bridge independent transaction histories to the pinned Elle checker."""

from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryFile
import json
import os
import select
import subprocess

BRIDGE = Path(__file__).resolve().parents[1]/"operator"/"elle_bridge.clj"


@dataclass(frozen=True)
class ElleResult:
    status: str
    anomalies: tuple[str,...]
    raw: str


class InvalidTransactionReply(ValueError):
    """A reply violates the node's public results contract."""


def edn(value):
    if value is None:
        return "nil"
    if isinstance(value,bool):
        return "true" if value else "false"
    if isinstance(value,(str,int)):
        return json.dumps(value,ensure_ascii=False)
    if isinstance(value,(list,tuple)):
        return "["+" ".join(map(edn,value))+"]"
    raise TypeError(f"unsupported C17 history scalar {type(value).__name__}")


def transaction_history(rows,tenant):
    ordered=[]
    for row in rows:
        req=row["request"]
        if req["tenant"]!=tenant or req["kind"]!="txn":
            continue
        ops=req.get("ops") or []
        if not ops or any(op["kind"] not in ("get","append") for op in ops):
            continue
        call=int(req["call"])
        begin=int(row["invoke"])
        initial=[("r" if op["kind"]=="get" else "append",op["key"],None if op["kind"]=="get" else op["value"])
                 for op in ops]
        ordered.append((begin,call,"invoke",initial))
        reply=row.get("reply") or {}
        end=row.get("complete")
        if end is None:
            ordered.append((None,call,"info",initial))
        elif reply.get("status")=="ok":
            values=reply.get("values") or []
            if len(values)!=len(ops) or any(value.get("key")!=op["key"] for value,op in zip(values,ops,strict=True)):
                raise InvalidTransactionReply("committed transaction returned an incomplete or permuted history")
            completed=[(verb,key,values[i].get("list") or [] if verb=="r" else payload)
                       for i,(verb,key,payload) in enumerate(initial)]
            ordered.append((int(end),call,"ok",completed))
        else:
            ordered.append((int(end),call,"fail",initial))
    ordered.sort(key=lambda row: (row[0] is None,row[0] or 0,row[1]))
    return ordered


def encode(model,operations):
    if model not in {"strict-serializable","snapshot-isolation"}:
        raise ValueError("unsupported transaction property")
    records=[]
    for index,(_,call,kind,ops) in enumerate(operations):
        if kind not in {"invoke","ok","fail","info"}:
            raise ValueError("unsupported history event")
        if any(verb not in {"r","append"} for verb,_,_ in ops):
            raise ValueError("unsupported list operation")
        values="["+" ".join(f"[:{verb} {edn(key)} {edn(value)}]" for verb,key,value in ops)+"]"
        records.append(f"{{:process {call} :type :{kind} :f :txn :index {index} :time {index} :value {values}}}")
    return f"{{:model :{model} :events ["+" ".join(records)+"]}"


class Elle:
    def __init__(self,java,jars,scratch,*,timeout=35):
        self.java=Path(java).resolve()
        self.jars=Path(jars).resolve()
        self.scratch=Path(scratch).resolve()
        self.timeout=timeout
        self.proc=None

    def __enter__(self):
        self.scratch.mkdir(parents=True,exist_ok=True)
        classes=self.scratch/"classes"
        classes.mkdir(exist_ok=True)
        self.stderr=TemporaryFile(dir=self.scratch)
        jars=sorted(self.jars.glob("*.jar"), key=lambda jar:(not jar.name.startswith("slingshot-0.13"),jar.name))
        classpath=os.pathsep.join(str(jar) for jar in jars)
        self.proc=subprocess.Popen([str(self.java),"--add-modules","jdk.random","-Djava.awt.headless=true",
                                    f"-Djava.io.tmpdir={self.scratch}",f"-Dclojure.compile.path={classes}",
                                    "-XX:ActiveProcessorCount=2","-Xmx768m",
                                    "-cp",classpath,"clojure.main",str(BRIDGE)],
                                   stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.stderr,
                                   text=True,cwd=self.scratch,
                                   env={"PATH":"/usr/bin:/bin","LC_ALL":"C.UTF-8"})
        try:
            if self.line(timeout=90)!="ready\telle-0.2.8":
                raise RuntimeError("Elle did not return its pinned version handshake")
        except BaseException:
            self.close()
            raise
        return self

    def line(self,timeout=None):
        if not select.select([self.proc.stdout],[],[],timeout or self.timeout)[0]:
            raise TimeoutError("independent Elle reply timed out")
        row=self.proc.stdout.readline()
        if not row:
            self.stderr.seek(0)
            raise RuntimeError("Elle exited: "+self.stderr.read()[-2200:].decode(errors="replace"))
        return row.rstrip("\n")

    def check(self,model,operations):
        if sum(kind=="ok" for _,_,kind,_ in operations)<2:
            return ElleResult("unknown",("insufficient-history",),"")
        self.proc.stdin.write(encode(model,operations)+"\n")
        self.proc.stdin.flush()
        raw=self.line()
        part=raw.split("\t",2)
        if len(part)!=3 or part[0] not in {"pass","fail","unknown","error"}:
            raise RuntimeError("unrecognized independent Elle receipt")
        return ElleResult(part[0],tuple(t for t in part[1].split(",") if t),part[2])

    def history(self,rows):
        results={}
        for tenant,model in (("ClearBank","strict-serializable"),("Telemetry","snapshot-isolation")):
            try:
                history=transaction_history(rows,tenant)
            except InvalidTransactionReply as error:
                results[tenant]=ElleResult("fail",("invalid-reply",),str(error))
            else:
                results[tenant]=self.check(model,history)
        return results

    def close(self):
        if self.proc is not None:
            self.proc.stdin.close()
            try:
                self.proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=4)
            self.stderr.close()

    def __exit__(self,*_):
        self.close()
