"""Score stage handovers, callback interoperability, frozen trees and the R4 decision boundary."""
from contextlib import closing
from statistics import mean

import c13_sqlglot as ref
from sqlglot import exp
from sqlglot.lineage import lineage

from .database import bounded_records, equivalent, prepare, records
from .functional import CandidateError, Results, dag_f1, native, tree_equal
from .oracle import cache_inputs
from .query_worker import edges
from .sgast import inspect_report

SCHEMA={"shipments":{"id":"INT","depot":"INT","units":"INT","lots":"INT","shipped":"DATE","lane":"TEXT"}}


def plugin_cases():
    for i in range(12):
        token="BAY_CHECK_"+str(i)
        yield {"kind":"dialect","name":"client_"+str(i),"token":token,
               "sql":f"SELECT {token}() AS k","replacement":f"COALESCE(units,{i})"}
    for i in range(8):
        yield {"kind":"rule","name":"rollup_"+str(i),"sql":"SELECT units FROM shipments",
               "replacement":f"SELECT lots + {i} AS meters FROM shipments","raise":i in (2,5)}


def rules(group):
    for i in range(12):
        if group==0:
            expr=("SAFE_DIVIDE(units,lots)","STRUCT(depot AS hub,units AS payload)",
                  "STRUCT(SAFE_DIVIDE(units,lots) AS rate,lane AS route)")[i%3]
            yield "transpile",{"sql":f"SELECT {expr} AS f{i} FROM shipments ORDER BY id","read":"bigquery","write":"duckdb"}
        elif group==3:
            read=("postgres","duckdb","snowflake","bigquery")[i%4]
            expr="CAST(units AS DOUBLE)/NULLIF(lots,0)" if read!="bigquery" else "DIV(units, NULLIF(lots,0))"
            if read=="duckdb":
                expr="{'hub':depot,'amount':units}"
            yield "transpile",{"sql":f"SELECT {expr} AS f{i} FROM shipments ORDER BY id","read":read,"write":"duckdb"}
        else:
            a=f"flight{i}"
            b=f"feed{i}"
            d="bigquery" if group!=4 or i%3==2 else "duckdb"
            if group==2:
                sql=f"WITH {a} AS (SELECT s.id,s.depot FROM shipments s) SELECT {a}.id FROM {a} INNER JOIN shipments b ON {a}.id=b.id WHERE {a}.depot={i}"
            elif i%2 and (group==1 or i%3!=2):
                sql=(f"SELECT {a}.id FROM (SELECT s.id,{b}.k FROM shipments s JOIN LATERAL "
                     f"(SELECT s.depot AS k) {b} ON TRUE) {a} WHERE {a}.id={i}")
            elif group==4 and i%3==2:
                sql=f"SELECT {a}.id FROM (SELECT s.id,s.depot FROM shipments s) {a} WHERE {a}.id={i}"
            else:
                sql=(f"SELECT {a}.id FROM (SELECT s.id,s.depot FROM shipments s QUALIFY ROW_NUMBER() "
                     f"OVER(PARTITION BY s.depot ORDER BY s.id)=1) {a} WHERE {a}.id={i}")
            yield "optimize",{"read":d,"write":"duckdb","sql":sql,"schema":SCHEMA,
                              "rules":["qualify","pushdown_predicates"]}


def ordered_depths(sql):
    t=ref.parse_one(sql,"duckdb")
    locations=[]
    for w in t.find_all(exp.Where):
        if isinstance(w.this,exp.Boolean):
            continue
        depth=0
        parent=w.parent
        while parent:
            depth+=isinstance(parent,exp.Select)
            parent=parent.parent
        locations.append(depth)
    return sorted(locations)


def invariants():
    return [
        ("SELECT id,units FROM shipments ORDER BY units,id","bigquery"),
        ("SELECT id,DIV(units,NULLIF(lots,0)) AS q FROM shipments ORDER BY id","bigquery"),
        ("SELECT CAST(TIMESTAMPTZ '2024-03-10 07:59:59+00' AT TIME ZONE 'America/Los_Angeles' AS DATE)","postgres"),
        ('SELECT "Mixed.Name" FROM (SELECT 17 AS "Mixed.Name") t',"postgres"),
        ("SELECT OPENLOT FROM (SELECT 19 AS openlot) t","snowflake"),
        ("SELECT STRUCT(CAST(NULL AS INT64) AS tag) AS parcel","bigquery"),
    ]


def memory_contract(call,stage_rates,hotpath,*,frozen_dir,observed_maps):
    values={"B1":stage_rates,"B6":hotpath["hits"]/hotpath["samples"],
            "B6_coverage":hotpath.get("workload_coverage",1.)}
    detail=Results()
    def callback(c):
        obs=native(call,"callback",c)
        want=c["replacement"] if c["kind"]=="rule" else f"SELECT {c['replacement']} AS k"
        calls=obs.get("calls") if isinstance(obs,dict) else None
        return type(calls) is int and calls>=(2 if c.get("raise") else 1) and tree_equal(obs.get("sql"),want,"duckdb")
    values["B2"]=detail.test("B2",plugin_cases(),callback)
    db = prepare("duckdb", count=512)
    def cache(case):
        name,read,sql=case
        if frozen_dir is None or not (frozen_dir/name).is_file():
            return False
        try:
            inspect_report((frozen_dir/name).read_bytes(),name)
        except ValueError:
            return False
        t=ref.parse_one(sql,read)
        obs=native(call,"cache",{"file":name,"read":read,"write":"duckdb","schema":SCHEMA,"column":"moved"},timeout=30)
        if not isinstance(obs,dict) or not tree_equal(obs.get("sql"),t.sql("duckdb"),"duckdb"):
            return False
        expected=ref.optimize(t,schema=SCHEMA,dialect=read).sql("duckdb")
        target=edges(lineage("moved",t,schema=SCHEMA,dialect=ref.source(read)))
        # Alternative valid optimizer plans can differ in aliases, join order or predicates.
        from .database import read_query
        try:
            read_query(obs["optimized"], "duckdb", ["shipments"])
            actual_rows=bounded_records(db,obs["optimized"])
        except Exception as exc:
            raise CandidateError() from exc
        reference_rows=records(db.execute(expected))
        return equivalent(actual_rows,reference_rows,ordered=False) and dag_f1(obs.get("edges"),target)==1
    try:
        detail.test("B3",cache_inputs(),cache)
    finally:
        db.close()
    maps=set(observed_maps())
    for row,(name,_,_) in zip(detail.rows["B3"],cache_inputs()):
        row["observed_readonly_mapping"]=name in maps
        row["value"]*=name in maps
    values["B3"]=mean(x["value"] for x in detail.rows["B3"])
    with closing(prepare("duckdb")) as cx:
        from .database import read_query
        def rows(sql):
            try:
                read_query(sql,"duckdb",["shipments"])
                return bounded_records(cx,sql)
            except Exception as exc:
                raise CandidateError() from exc
        def decision(pair):
            op,c=pair
            if op=="transpile":
                want=ref.transpile(c["sql"],read=c["read"],write="duckdb")[0]
            else:
                want=ref.optimize(c["sql"],schema=c["schema"],dialect=c["read"],rules=c["rules"]).sql("duckdb")
            answer=native(call,op,c)
            result=equivalent(rows(answer),rows(want),ordered=op=="transpile")
            return result and (op=="transpile" or ordered_depths(answer)==ordered_depths(want))
        values["B4"]=[detail.test(f"B4_{i+1}",rules(i),decision) for i in range(5)]
        def invariant(pair):
            sql,read=pair
            c={"sql":sql,"read":read,"write":"duckdb"}
            want=ref.transpile(sql,read=read,write="duckdb")[0]
            answer=native(call,"transpile",c)
            if read=="postgres" and '"Mixed.Name"' in sql and '"Mixed.Name"' not in answer:
                return False
            return equivalent(rows(answer),rows(want),ordered=True)
        detail.test("B5",invariants(),invariant)
        values["B5"]=[r["value"] for r in detail.rows["B5"]]
    return values,detail.rows
