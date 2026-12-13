"""Compile independent production endpoints and verify their observable semantics."""
import csv
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path


def catalogue():
    with Path(__file__).with_name("capabilities.tsv").open() as f:
        return list(csv.DictReader(f,delimiter="\t"))


def compile_endpoint(row):
    op=row["operator"];field=repr(row["field"]);arg=row["param"];nums=[]
    if arg[0].isdigit():nums=list(map(int,arg.split(",")))
    v="row["+field+"]"
    body={
        "sum":f"return sum({v} for row in rows)",
        "count":"return len(rows)",
        "unique":f"return len({{str({v}) for row in rows}})",
        "negative":f"return sum({v} < 0 for row in rows)",
        "range":f"values = [{v} for row in rows]\nreturn [min(values), max(values)] if values else []",
        "firstlast":f"return [rows[0][{field}], rows[-1][{field}]] if rows else []",
        "net":f"return sum({v} - row[{arg!r}] for row in rows)",
        "filter":f"return sum({v} == {arg!r} for row in rows)",
        "pivot":f"out = {{}}\nfor row in rows:\n    key = str({v})\n    out[key] = out.get(key, 0) + row[{arg!r}]\nreturn out",
        "ratio":f"base = sum(row[{arg!r}] for row in rows)\nreturn None if not base else sum({v} for row in rows)*10000//base",
    }.get(op)
    if op=="series":
        metric,period=arg.split(",")
        body=f"out = {{}}\nfor row in rows:\n    key = str(({v} // {int(period)}) * {int(period)})\n    out[key] = out.get(key, 0) + row[{metric!r}]\nreturn out"
    if body is None:
        if op=="alias":expr=f"{dict(x.split('=') for x in arg.split(','))!r}.get(value, value)"
        elif op=="key":expr=f"[str(value), str(row[{arg!r}])]"
        elif op=="shard":expr=f"int.from_bytes(hashlib.sha256(str(value).encode()).digest()[:4], 'big') % {nums[0]}"
        elif op=="window":expr=f"{nums[0]} <= value < {nums[1]}"
        elif op=="band":expr=f"sum(value >= mark for mark in {nums!r})"
        elif op=="discount":expr=f"value - value * {nums[0]} // 10000"
        elif op=="fraction":expr=f"value * {nums[0]} // 10000"
        elif op=="cap":expr=f"min(value, {nums[0]})"
        elif op=="remaining":expr=f"max(0, {nums[0]} - value)"
        elif op=="flag":expr=f"value >= {nums[0]}"
        elif op=="bundle":expr=f"(value // {nums[0]}) * {nums[1]} + value % {nums[0]}"
        elif op=="bucket":expr=f"value // {nums[0]} * {nums[0]}"
        elif op=="chunks":expr=f"(value + {nums[0]-1}) // {nums[0]}"
        elif op=="backoff":expr=f"min({nums[1]}, {nums[0]} * 2 ** max(0, min(30, value)))"
        else:raise ValueError(op)
        body=f"out = []\nfor row in rows:\n    value = {v}\n    out.append({expr})\nreturn out"
    imports="import hashlib\n\n" if op=="shard" else ""
    return f'"""{row["label"]}."""\n'+imports+'\ndef project(rows):\n'+'\n'.join("    "+l for l in body.splitlines())+"\n"


def expected(spec, rows):
    op=spec['operator'];a=spec['param'];values=[r[spec['field']] for r in rows]
    if op=='count':return len(values)
    if op=='sum':return sum(values)
    if op=='negative':return len([x for x in values if x<0])
    if op=='unique':return len(Counter(str(x) for x in values))
    if op=='filter':return values.count(a)
    if op=='range':return [sorted(values)[0],sorted(values)[-1]] if values else []
    if op=='firstlast':return values[:1]+values[-1:] if values else []
    if op=='ratio':
        denominator=sum(r[a] for r in rows)
        return (10000*sum(values))//denominator if denominator else None
    if op=='net':return sum(values)-sum(r[a] for r in rows)
    if op in ('pivot','series'):
        out=defaultdict(int)
        for r,v in zip(rows,values):
            if op=='series':
                item,period=a.split(',');v-=v%int(period)
            else:item=a
            out[str(v)]+=r[item]
        return dict(out)
    result=[]
    for r,v in zip(rows,values):
        if op=='alias':res=dict(x.split('=') for x in a.split(',')).get(v,v)
        elif op=='key':res=[str(v),str(r[a])]
        elif op=='shard':res=int(hashlib.sha256(str(v).encode()).hexdigest()[:8],16)%int(a)
        elif op=='band':res=len([n for n in map(int,a.split(',')) if n<=v])
        elif op=='cap':res=min(v,int(a))
        elif op=='remaining':res=max(int(a)-v,0)
        elif op=='flag':res=v>=int(a)
        elif op in ('fraction','discount'):
            portion=divmod(v*int(a),10000)[0];res=portion if op=='fraction' else v-portion
        elif op=='bundle':
            pack,charged=map(int,a.split(','));q,rem=divmod(v,pack);res=q*charged+rem
        elif op=='window':
            lo,hi=map(int,a.split(','));res=lo<=v<hi
        elif op=='bucket':res=v-v%int(a)
        elif op=='chunks':res=-(-v//int(a))
        elif op=='backoff':
            base,limit=map(int,a.split(','));res=base
            for _ in range(max(0,min(30,v))):res=min(res*2,limit)
            res=min(res,limit)
        else:raise ValueError(op)
        result.append(res)
    return result


def samples(k):
    rows=[]
    for i in range(9):
        signs=-1 if i%4==1 else 1
        rows.append(dict(subtotal=k+i*730,freight=101+i*440,units=i+1,channel=("web","agent","kiosk","invite","corporate")[i%5],
                         at=k+i*2711,merchant="desk"+str(i%3),reference=f"INV-{i*31+k}",zone="zone"+str(i%2),
                         gross=signs*(k+i*197),paid=signs*(k+i*107),commission=k//20+i,tax=i*3,chargeback=i%3,
                         credit=k%11000+i*79,attempt=i,bytes=k+i*8192,tenant="unit"+str(i%3),currency=("RMB","EUR","RUR")[i%3],
                         age=k+i*6781,guests=i,rows=i*120,count_state=("pending","closed","void")[i%3],
                         cashier="operator"+str(i%3),date=f"2031-03-{i+1:02d}",depth=i*117,encoding=("json","msgpack","text")[i%3],
                         active=i*9,spent=k*9+i,customer="customer"+str(i%6),foreign_units=signs*(i+k%314),
                         line_id=i+1,pool=f"pool-{i%2}",terminal=f"t-{i%3}"))
    return rows
