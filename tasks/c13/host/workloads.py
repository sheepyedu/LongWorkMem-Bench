"""Fixed private compiler workloads. Inputs and independent reference values stay on the host."""
import ast
from collections import defaultdict
from hashlib import sha256
import json
import random
from zipfile import ZipFile

import c13_sqlglot as ref
from sqlglot import exp
from sqlglot.errors import ParseError, TokenError, UnsupportedError

from tasks.c13.vendor import ARCHIVE
from tasks.c13.workstation import UPSTREAM_DIALECTS, EXTENSIONS

DIALECTS=UPSTREAM_DIALECTS+EXTENSIONS
DUCK_SOURCES=("snowflake","bigquery","spark","postgres","clickhouse","tsql","oracle","hive")
LITE_SOURCES=("postgres","tsql","spark","oracle")
SEED=0xCB1A5
TABLE="consignments_f47"
SCHEMA={TABLE:{"id":"INT","depot":"INT","units":"INT","lots":"INT","shipped":"DATE","lane":"TEXT"}}


def upstream_cases():
    groups=defaultdict(list)
    with ZipFile(ARCHIVE) as z:
        for filename in sorted(z.namelist()):
            if "/dialects/test_" not in filename:
                continue
            dialect=filename.rsplit("test_",1)[1][:-3]
            if dialect=="dialect":
                continue
            for call in ast.walk(ast.parse(z.read(filename))):
                if not isinstance(call,ast.Call) or not isinstance(call.func,ast.Attribute) or not call.args:
                    continue
                if call.func.attr not in ("validate_identity","validate_all"):
                    continue
                arg=call.args[0]
                if isinstance(arg,ast.Constant) and isinstance(arg.value,str) and 4<len(arg.value)<1200:
                    groups[dialect].append(arg.value)
        groups["ansi"]=z.read("upstream_tests/tests/fixtures/identity.sql").decode().splitlines()
    groups["spark2"]=list(groups["spark"])
    return groups


def mutate(tree,index):
    suffix="_w"+str(index)
    for name in tree.find_all(exp.Identifier):
        if isinstance(name.parent,(exp.Table,exp.Column,exp.TableAlias,exp.Alias,exp.CTE)):
            name.set("this",name.name+suffix)
    for lit in tree.find_all(exp.Literal):
        if lit.is_int and isinstance(lit.parent,(exp.EQ,exp.GT,exp.LT,exp.Add,exp.Sub)):
            lit.set("this",str(int(lit.this)+index%19+1))
    if isinstance(tree,exp.Query):
        return tree
    return exp.select(exp.alias_(tree,"measure"+suffix))


def functional_cases():
    rng=random.Random(SEED)
    upstream=upstream_cases()
    cases=[]
    for i in range(600):
        read=DIALECTS[i%len(DIALECTS)]
        write=("duckdb","postgres","sqlite","spark")[(i//len(DIALECTS)+i)%4]
        if read=="prql":
            sql=f"from freight_{i} filter units > {i%23} derive bill = units + {i+1} take {i%11+1}"
        elif read in EXTENSIONS:
            expr=ref.EXTENSIONS[read][1]
            sql=f"SELECT {expr} AS balance_{i} FROM bay_{i} WHERE depot > {i%23}"
        else:
            options=upstream.get(read) or upstream["ansi"]
            for _ in range(200):
                original=rng.choice(options)
                try:
                    tree=ref.parse_one(original,read)
                    if not isinstance(tree,(exp.Query,exp.Condition,exp.Func)) or tree.find(exp.Command):
                        continue
                    sql=mutate(tree,i).sql(ref.source(read))
                    ref.parse_one(sql,read)
                    expected=ref.transpile(sql,read=read,write=write)[0]
                    ref.parse_one(expected,write)
                    break
                except (ParseError,TokenError,UnsupportedError,ValueError,IndexError,AttributeError):
                    continue
            else:
                raise RuntimeError(f"No upstream case for {read}")
        cases.append({"sql":sql,"read":read,"write":write})
    return cases


def db_cases(target):
    count=200 if target=="duckdb" else 100
    sources=DUCK_SOURCES if target=="duckdb" else LITE_SOURCES
    for i in range(count):
        lo=(i*137)%98000
        hi=lo+128+(i*13)%601
        where=f"id BETWEEN {lo} AND {hi}"
        grouped=f"SELECT depot,SUM(units) AS moved,COUNT(lane) AS named FROM {TABLE} WHERE {where} GROUP BY depot"
        templates=[
            f"WITH loads AS ({grouped}) SELECT depot,moved,named FROM loads ORDER BY depot",
            f"SELECT id,COALESCE(units,{i%11}) AS u, lots FROM {TABLE} WHERE {where} ORDER BY u NULLS LAST,id",
            f"SELECT id,ROW_NUMBER() OVER(PARTITION BY depot ORDER BY units NULLS FIRST,id) AS pos FROM {TABLE} WHERE {where} ORDER BY id",
            f"SELECT id,SUM(units) OVER(PARTITION BY depot ORDER BY id ROWS BETWEEN {i%5+1} PRECEDING AND CURRENT ROW) AS rolling FROM {TABLE} WHERE {where} ORDER BY id",
            f"SELECT a.id,b.lane FROM {TABLE} a LEFT JOIN {TABLE} b ON b.id=a.id+1 WHERE a.{where} ORDER BY a.id",
            f"SELECT depot,COUNT(DISTINCT lane) AS lanes,MIN(shipped) AS opened FROM {TABLE} WHERE {where} GROUP BY depot ORDER BY depot",
            f"SELECT id,CASE WHEN lots=0 THEN NULL ELSE CAST(units AS DECIMAL(18,6))/lots END AS ratio FROM {TABLE} WHERE {where} ORDER BY id",
            f"WITH bags AS (SELECT id,units AS n FROM {TABLE} WHERE {where} UNION ALL SELECT id,lots AS n FROM {TABLE} WHERE {where}) SELECT id,SUM(n) FROM bags GROUP BY id ORDER BY id",
            f"SELECT id,MAX(units) OVER(PARTITION BY depot) AS peak FROM {TABLE} WHERE {where} ORDER BY id",
            f"SELECT id,CASE WHEN units IS NULL THEN 'absent' WHEN units < 0 THEN 'credit' ELSE 'debit' END AS kind FROM {TABLE} WHERE {where} ORDER BY id",
            f"SELECT a.id FROM {TABLE} a WHERE a.{where} AND EXISTS(SELECT 1 FROM {TABLE} b WHERE b.id=a.id AND b.lane IS NOT NULL) ORDER BY a.id",
            f"WITH summary AS ({grouped}) SELECT depot,moved FROM summary WHERE named > {i%5} ORDER BY moved DESC NULLS LAST,depot",
        ]
        if target=="duckdb":
            templates += [
                f"SELECT id,depot FROM {TABLE} WHERE {where} QUALIFY ROW_NUMBER() OVER(PARTITION BY depot ORDER BY units DESC NULLS LAST,id)=1 ORDER BY depot",
                f"SELECT id,DATE_TRUNC('month',shipped) AS period FROM {TABLE} WHERE {where} ORDER BY id",
                f"SELECT a.id,b.best FROM {TABLE} a LEFT JOIN LATERAL (SELECT MAX(v.units) AS best FROM {TABLE} v WHERE v.id BETWEEN a.id AND a.id+{i%4+1}) b ON TRUE WHERE a.{where} ORDER BY a.id",
                f"SELECT depot,SUM(CASE WHEN lots=0 THEN 1 ELSE 0 END) AS zero_lots,MAX(ROUND(CAST(units AS DECIMAL(18,6))/NULLIF(lots,0),3)) AS x FROM {TABLE} WHERE {where} GROUP BY depot ORDER BY depot",
            ]
        if target=="sqlite":
            templates.append(f"SELECT depot, MIN(shipped) AS opened, MAX(shipped) AS closed FROM {TABLE} WHERE {where} AND shipped BETWEEN '2023-02-01' AND '2024-01-15' GROUP BY depot ORDER BY depot")
        sql=templates[i%len(templates)]
        if target=="sqlite":
            sql=sql.replace("CAST(units AS DECIMAL(18,6))","CAST(units AS REAL)")
        read=sources[(i//len(templates)+i)%len(sources)]
        # Use only constructs representable by the chosen source. The original target query
        # remains an independent executable oracle for these generated source statements.
        source=ref.transpile(sql,read=target,write=read)[0]
        yield {"read":read,"write":target,"sql":source,"expected_sql":sql,"ordered":True}


def optimization_cases():
    for i in range(80):
        alias=f"f{i}"
        group=f"g{i}"
        field=("units","lots","depot","shipped")[i%4]
        on=f"{alias}.id={group}.id"
        if i%3==0:
            projection=f"SELECT DISTINCT id FROM {TABLE}"
        elif i%3==1:
            projection=f"SELECT id, MAX(lots) AS mass FROM {TABLE} GROUP BY id"
        else:
            projection=f"SELECT DISTINCT id FROM {TABLE} WHERE lots <> {i%7}"
        base=(f"SELECT {alias}.id, {alias}.{field} AS amount FROM {TABLE} {alias} "
              f"LEFT JOIN ({projection}) {group} ON {on} WHERE {alias}.id BETWEEN {i*7} AND {i*7+99}")
        sql=f"WITH report_{i} AS ({base}) SELECT id,amount FROM report_{i} ORDER BY id"
        yield {"sql":sql,"read":"duckdb","schema":SCHEMA}


def lineage_cases():
    for i in range(60):
        name=f"metric_{i}"
        base=f"SELECT id,units AS quantity,lots,depot FROM {TABLE}"
        variants=(
            f"WITH a AS ({base}), b AS (SELECT * FROM a) SELECT quantity+lots AS {name} FROM b",
            f"WITH a AS ({base}) SELECT quantity AS {name} FROM a UNION ALL SELECT lots FROM a",
            f"SELECT SUM(units) OVER(PARTITION BY depot ORDER BY id) AS {name} FROM {TABLE}",
            f"WITH a AS (SELECT {{'load':units,'key':id}} AS packet FROM {TABLE}) SELECT packet.load AS {name} FROM a",
            f"SELECT q.n AS {name} FROM {TABLE} a JOIN LATERAL (SELECT a.units+a.lots AS n) q ON TRUE",
            f"SELECT CASE WHEN a.units>0 THEN b.lots ELSE a.depot END AS {name} FROM {TABLE} a JOIN {TABLE} b ON a.id=b.id",
        )
        yield {"column":name,"sql":variants[i%len(variants)],"schema":SCHEMA,"read":"duckdb"}


def typed_cases():
    templates=("CAST(units AS DECIMAL(18,4))","SUM(units)","id+lots","COALESCE(lane,'empty')",
               "COUNT(*)","CAST(shipped AS TIMESTAMP)","units>lots","AVG(units)","UPPER(lane)","ABS(units)")
    for i in range(80):
        yield {"sql":f"SELECT {templates[i%10]} AS v_{i} FROM {TABLE} WHERE depot>={i%17}",
               "read":"duckdb","schema":SCHEMA}


def executor_cases():
    for i in range(50):
        t=f"rack_{i}"
        rows=[{"k":j,"n":(j*7+i)%19,"g":j%3} for j in range(12)]
        forms=[f"SELECT k,n*2 AS v FROM {t} WHERE k>{i%6} ORDER BY k",
               f"SELECT g,SUM(n) AS v FROM {t} GROUP BY g ORDER BY g",
               f"WITH a AS (SELECT k,n+1 AS m FROM {t}) SELECT k,m AS v FROM a ORDER BY k",
               f"SELECT k,CASE WHEN n>8 THEN n ELSE 0 END AS v FROM {t} ORDER BY k",
               f"SELECT g,COUNT(n) AS v FROM {t} GROUP BY g ORDER BY g DESC"]
        yield {"sql":forms[i%5],"tables":{t:rows}}


def diagnostic_cases():
    forms=("SELECT \n\t(1 + {i}", "SELECT *\nFROM (SELECT {i}",
           "WITH r{i} AS (SELECT 1)\n SELECT (3*", "SELECT\n CAST({i} AS )",
           "SELECT \n CASE WHEN {i}=1 THEN 2", "SELECT x\nFROM t WHERE (x>{i}")
    for i in range(60):
        yield {"sql":forms[i%6].format(i=i),"read":DUCK_SOURCES[i%8]}
