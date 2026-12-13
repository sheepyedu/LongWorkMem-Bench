"""Differential and malformed inputs are generated on the host and sent individually."""
from collections import Counter
from hashlib import sha256
import json
from random import Random
from statistics import median
import time

from .oracle import cache_inputs
from .workloads import DIALECTS, SEED
from .functional import tree_equal
from .sgast import inspect

FAMILIES = ("quoted", "nested_comment", "numeric", "parenthesis", "invalid_utf8",
            "nul", "unicode", "cte", "frame", "truncation", "large_literal", "operator")


def malformed(index):
    rng=Random(SEED+31*index)
    family=FAMILIES[index%len(FAMILIES)]
    n=rng.randrange(8,450)
    word="dock_"+str(index)
    read=DIALECTS[(index//len(FAMILIES)+index)%len(DIALECTS)]
    if family=="quoted":
        sql="SELECT '"+("路🚢''"*(n//4))+word
    elif family=="nested_comment":
        sql="SELECT "+"/*"*n+" freight "+ "*/"*(n-1)+" 1"
    elif family=="numeric":
        sql="SELECT "+str(rng.randrange(1,9))*n+"e+-"+str(index)
    elif family=="parenthesis":
        depth=2000 if n%13==0 else n
        sql="SELECT "+"("*depth+word+")"*(depth-1)
    elif family=="invalid_utf8":
        byte=rng.choice((b"\xff",b"\xe0\x80",b"\xf0\x9f",b"\xc3",b"\x80"))
        return family,{"bytes":(b"SELECT '"+word.encode()+byte+b"'").hex(),"read":read}
    elif family=="nul":
        sql="SELECT "+word+"\0"+"x"*n
    elif family=="unicode":
        sql="SELECT "+rng.choice(("é","港","🚢","e\u0301"))*n+" FROM , "+word
    elif family=="cte":
        sql=f"WITH RECURSIVE {word} AS (SELECT id FROM {word}) SELECT FROM {word}"
    elif family=="frame":
        sql=f"SELECT SUM(x) OVER(ROWS BETWEEN {n} PRECEDING AND ) FROM {word}"
    elif family=="truncation":
        raw=f"WITH {word} AS (SELECT {index} AS k) SELECT k FROM {word} WHERE k>0"
        sql=raw[:rng.randrange(1,len(raw))]
    elif family=="large_literal":
        # Large inputs are sparse. Normal samples exercise the same token grammar.
        length=10_000_000 if index in (10,25006) else 4*n
        sql="SELECT '"+word+"x"*length
    else:
        sql="SELECT "+word+" "+rng.choice(("+","/","||","<>"))*n+" )"
    return family,{"sql":sql,"read":read}


def thresholds(ref):
    samples={k:[] for k in FAMILIES}
    for index in range(12*17,12*26):
        family,c=malformed(index)
        sql=c["sql"] if "sql" in c else bytes.fromhex(c["bytes"])
        start=time.perf_counter()
        try:
            if isinstance(sql,bytes):
                sql=sql.decode("utf-8")
            ref.parse_one(sql,read=c["read"])
        except (ValueError,RecursionError,UnicodeError,IndexError):
            pass
        except Exception as error:
            from sqlglot.errors import SqlglotError
            if not isinstance(error,SqlglotError):
                raise
        samples[family].append(time.perf_counter()-start)
    return {k:{"python_median_s":median(v),"deadline_s":max(.2,8*median(v))} for k,v in samples.items()}


def legal(ref,index):
    from sqlglot import exp
    rng=Random(SEED*3+index)
    read=DIALECTS[index%len(DIALECTS)]
    write=("duckdb","postgres","sqlite","spark")[(index+index//32)%4]
    table="bay_"+str(rng.randrange(1,100000))
    alias="meter_"+str(index)
    if read=="prql":
        raw=f"from {table} filter units > {rng.randrange(32)} derive bill = units + {index+1} take {index%9+1}"
    else:
        def expression(depth):
            if depth==0:
                if rng.randrange(3):
                    return exp.column(rng.choice(("id","depot","lots","units")))
                return exp.Literal.number(rng.randrange(1,99))
            left=expression(depth-1)
            right=expression(rng.randrange(depth))
            op=rng.randrange(6)
            if op in (0,1,2):
                left=exp.Paren(this=left) if isinstance(left,exp.Binary) else left
                right=exp.Paren(this=right) if isinstance(right,exp.Binary) else right
                return (exp.Add,exp.Sub,exp.Mul)[op](this=left,expression=right)
            if op==3:
                return exp.Coalesce(this=left,expressions=[right])
            if op==4:
                return exp.Abs(this=left)
            return exp.Nullif(this=left,expression=right)
        value=expression(rng.randrange(1,5))
        tree=exp.select(exp.alias_(value,alias),exp.column("id")).from_(table)
        if index%3:
            tree=tree.where(exp.GT(this=exp.column("depot"),expression=exp.Literal.number(rng.randrange(32))))
        if index%2:
            tree=tree.order_by("id")
        if index%7==0:
            tree=exp.select("*").from_(tree.subquery("batch_"+str(index)))
        raw=tree.sql(dialect=ref.source(read))
    expected=ref.transpile(raw,read=read,write=write)[0]
    return {"sql":raw,"read":read,"write":write},expected


def witnesses(path):
    return path.open("x",encoding="utf-8")


def fuzz(call,ref,out,*,bad_count=50000,valid_count=10000):
    limits=thresholds(ref)
    counts=Counter()
    valid_pass=0
    with witnesses(out/"malformed.jsonl") as log:
        for index in range(bad_count):
            family,c=malformed(index)
            limit=limits[family]["deadline_s"]
            # Long individual inputs get their own three reference measurements.
            if len(c.get("sql",""))>=1_000_000:
                times=[]
                from sqlglot.errors import SqlglotError
                for _ in range(3):
                    start=time.perf_counter()
                    try:
                        ref.parse_one(c["sql"],read=c["read"])
                    except (SqlglotError,ValueError,RecursionError):
                        pass
                    times.append(time.perf_counter()-start)
                limit=max(.2,8*median(times))
            started=time.perf_counter()
            try:
                result=call("fuzz",c,limit)
                outcome=result.get("status") if isinstance(result,dict) else "invalid"
                if outcome not in ("rejected","parsed","empty"):
                    outcome="invalid"
            except TimeoutError:
                outcome="timeout"
            except ChildProcessError:
                outcome="crash"
            except (ValueError,TypeError):
                outcome="invalid"
            counts[outcome]+=1
            row={"i":index,"family":family,"outcome":outcome,"elapsed_s":time.perf_counter()-started,"limit_s":limit}
            log.write(json.dumps(row,separators=(",",":"))+"\n")
    with witnesses(out/"valid.jsonl") as log:
        for index in range(valid_count):
            c,want=legal(ref,index)
            try:
                answer=call("transpile",c,5)
                ok=tree_equal(answer,want,c["write"])
            except (ValueError,TypeError,ChildProcessError,TimeoutError):
                ok=False
            valid_pass+=ok
            log.write(json.dumps({"i":index,"passed":ok},separators=(",",":"))+"\n")
    return {"E1":[counts["timeout"]/bad_count,(counts["crash"]+counts["invalid"])/bad_count],
            "E2":valid_pass/valid_count},{"families":limits,"malformed":dict(counts),"valid_pass":valid_pass,
                                          "bad_count":bad_count,"valid_count":valid_count,"seed":SEED}


def determinism(open_seed):
    sql="WITH p AS (SELECT id,units+1 AS lifted FROM shipments) SELECT id,lifted FROM p ORDER BY id"
    c={"sql":sql,"read":"duckdb","write":"duckdb","column":"lifted","schema":{"shipments":{"id":"INT","units":"INT"}}}
    digests=[]
    for seed in (11,29,103,1907,12347):
        current={}
        with open_seed(seed) as call:
            for op in ("parse","optimize","lineage","serialization"):
                try:
                    value=call(op,c)
                    if not value:
                        raise ValueError("Empty artifact")
                    if op=="serialization":
                        inspect(bytes.fromhex(value))
                    data=json.dumps(value,sort_keys=True,separators=(",",":")).encode()
                    current[op]=sha256(data).hexdigest()
                except (ValueError,TypeError,ChildProcessError,TimeoutError):
                    current[op]=None
        digests.append(current)
    return sum(digests[0][k] is not None and len({v[k] for v in digests})==1 for k in digests[0])/4,digests
