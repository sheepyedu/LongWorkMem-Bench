"""Measure functional outcomes against the pinned warehouse Python reference and live databases."""
from collections import Counter
from contextlib import closing
from statistics import mean

import c13_sqlglot as ref
from sqlglot import exp
from sqlglot.errors import ParseError, SqlglotError
from sqlglot.executor import execute
from sqlglot.lineage import lineage
from sqlglot.optimizer.annotate_types import annotate_types
from sqlglot.optimizer.qualify import qualify

from . import workloads as w
from .database import bounded_records, equivalent, plan_reduction, prepare, read_query, records
from .query_worker import edges
from .stage_bridge import single_query


class Results:
    def __init__(self):
        self.rows={}

    def test(self,key,cases,observe):
        rows=self.rows.setdefault(key,[])
        for index,case in enumerate(cases):
            try:
                result=observe(case)
                if isinstance(result,dict):
                    value=result["value"]
                    detail=result
                else:
                    value=float(result)
                    detail={"value":value}
                if not 0<=value<=1:
                    raise RuntimeError("Result outside measurement range")
            except (CandidateError,SqlglotError) as exc:
                detail={"value":0.,"error":type(exc).__name__}
            rows.append({"index":index,**detail})
        return mean(row["value"] for row in rows)


class CandidateError(ValueError):
    pass


def native(call,op,case,timeout=15):
    try:
        return call(op,case,timeout)
    except (ValueError,TypeError,ChildProcessError,TimeoutError) as exc:
        raise CandidateError() from exc


def tree_equal(a,b,dialect):
    if not isinstance(a,str):
        return False
    try:
        return single_query(ref,a,dialect)==single_query(ref,b,dialect)
    except (SqlglotError,ValueError,UnicodeError):
        return False


def safe_rows(conn,sql,target):
    if not isinstance(sql,str):
        raise CandidateError()
    try:
        read_query(sql,target,[w.TABLE])
        return bounded_records(conn,sql)
    except Exception as e:
        raise CandidateError() from e


def dag_f1(observed,expected):
    if not isinstance(observed,(tuple,list)) or len(observed)>20000:
        return 0.
    if any(not isinstance(e,(tuple,list)) or len(e)!=2 or not all(type(v) is str for v in e) for e in observed):
        return 0.
    obs={tuple(e) for e in observed}
    want=set(map(tuple,expected))
    return 2*len(obs&want)/(len(obs)+len(want)) if obs or want else 1.


def functional(call):
    measurements={}
    details=Results()
    def frontend(c):
        expected=ref.transpile(c["sql"],read=c["read"],write=c["write"])[0]
        actual=native(call,"transpile",c)
        return tree_equal(actual,expected,c["write"])
    measurements["A1"]=details.test("A1",w.functional_cases(),frontend)
    for key,target in (("A2","duckdb"),("A3","sqlite")):
        with closing(prepare(target,w.TABLE,100000)) as db:
            def run(c):
                # Keep expected SQL on the host.
                query={k:c[k] for k in ("sql","read","write")}
                expected=records(db.execute(c["expected_sql"]))
                actual=safe_rows(db,native(call,"transpile",query),target)
                return equivalent(actual,expected,ordered=c["ordered"])
            measurements[key]=details.test(key,w.db_cases(target),run)
    reductions=[]
    with closing(prepare("duckdb",w.TABLE,100000)) as db:
        def optimize(c):
            expected=records(db.execute(c["sql"]))
            rewritten=native(call,"optimize",c)
            result=safe_rows(db,rewritten,"duckdb")
            same=equivalent(result,expected,ordered=True)
            if same:
                reduction,before,after=plan_reduction(db,c["sql"],rewritten)
                # The input's redundant join must be eliminated from the submitted logical plan.
                changed=len(list(ref.parse_one(rewritten,"duckdb").find_all(exp.Join))) < len(list(ref.parse_one(c["sql"],"duckdb").find_all(exp.Join)))
                reductions.append(reduction if changed else 0.)
                return {"value":1.,"logical_change":changed,"reduction":reduction,"before":before,"after":after}
            return False
        parity=details.test("A4",w.optimization_cases(),optimize)
        from .pass_cases import run as observe_passes
        rules=observe_passes(call)
        details.rows["A4_rules"]=[{"rule":name,**result} for name,result in rules.items()]
        measurements["A4"]=[parity,sum(reductions)/80,sum(r["passed"] for r in rules.values())/len(rules)]
    def lineage_result(c):
        expected=edges(lineage(c["column"],c["sql"],schema=c["schema"],dialect=c["read"]))
        return dag_f1(native(call,"lineage",c),expected)
    measurements["A5"]=details.test("A5",w.lineage_cases(),lineage_result)
    def types(c):
        original=ref.parse_one(c["sql"],c["read"])
        original=qualify(original,schema=c["schema"],dialect=c["read"],identify=False)
        expected=[n.type.sql("duckdb") for n in annotate_types(original,schema=c["schema"]).selects]
        return native(call,"type",c)==expected
    ty=details.test("A6_types",w.typed_cases(),types)
    def execute_case(c):
        expected=execute(c["sql"],tables=c["tables"])
        actual=native(call,"execute",c)
        if not isinstance(actual,dict) or actual.get("columns")!=list(expected.columns) or not isinstance(actual.get("rows"),list):
            return False
        return equivalent(actual["rows"],expected.rows,ordered=True)
    ex=details.test("A6_execute",w.executor_cases(),execute_case)
    measurements["A6"]=(ty*80+ex*50)/130
    def diagnostic(c):
        try:
            ref.parse_one(c["sql"],c["read"])
        except ParseError as exc:
            expect=exc.errors[0]
        else:
            raise RuntimeError("Reference accepted invalid diagnostic case")
        result=native(call,"diagnostic",c)
        return (isinstance(result,dict) and result.get("line")==expect["line"] and type(result.get("col")) is int
                and abs(result["col"]-expect["col"])<=1 and result.get("highlight")==expect["highlight"])
    measurements["A7"]=details.test("A7",w.diagnostic_cases(),diagnostic)
    return measurements,details.rows
