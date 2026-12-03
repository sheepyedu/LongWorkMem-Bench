from functools import cmp_to_key
import json
from .columns import read_entry
from .measures import Accumulator
from .plan import Query


def compare(left,right,order):
    for term in order:
        x,y=left[term.field],right[term.field]
        if x==y:continue
        if x is None:return -1 if term.nulls_first else 1
        if y is None:return 1 if term.nulls_first else -1
        outcome=1 if x>y else -1
        return -outcome if term.descending else outcome
    return 0


def rows(db,plan):
    # Use a bound JSON array so a wide account selection remains one SQLite argument.
    sql="""SELECT i.entry FROM inbox i JOIN handled h ON h.position=i.position
           WHERE json_extract(i.entry,'$.effective_at')>=?
             AND json_extract(i.entry,'$.effective_at')<?
             AND json_extract(i.entry,'$.cohort') IN (SELECT value FROM json_each(?))
           ORDER BY i.position"""
    args=(plan.period.first*86400,plan.period.until*86400,json.dumps(plan.accounts))
    for result in db.execute(sql,args):
        yield read_entry(json.loads(result[0]))


def execute(source,plan):
    partitions={}
    if not plan.groups:
        partitions[()]=[Accumulator(m) for m in plan.measures]
    seen=0
    included=0
    for row in source:
        seen+=1
        if plan.before and not plan.before.matches(row):continue
        included+=1
        key=tuple(row[g] for g in plan.groups)
        if key not in partitions:
            partitions[key]=[Accumulator(m) for m in plan.measures]
        for m in partitions[key]:m.add(row)
    grouped=[]
    for key,metrics in partitions.items():
        result=dict(zip(plan.groups,key))
        result.update((a.definition.label,a.value()) for a in metrics)
        if plan.after is None or plan.after.matches(result):
            grouped.append(result)
    grouped.sort(key=cmp_to_key(lambda a,b:compare(a,b,plan.sort)))
    return {"in_scope":seen,"matched":included,"groups":len(grouped),"rows":grouped[:plan.limit]}


def statement_analysis(store, request):
    plan=Query.read(request)
    return execute(rows(store.connect(),plan),plan)
