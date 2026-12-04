"""Public API handover exercised in an isolated hybrid verifier interpreter."""
import importlib
import pathlib
import sys


def single_query(ref,sql,dialect):
    from sqlglot import exp
    queries=[q for q in ref.parse(sql,read=dialect) if q is not None and not isinstance(q,exp.Semicolon)]
    if len(queries)!=1:
        raise ValueError("Expected one generated SQL statement")
    return queries[0]


def archive_matches(ref,api,path,job,native):
    original=ref.parse_one(job["sql"],read=job["dialect"])
    expected=single_query(ref,original.sql("duckdb"),"duckdb")
    actual=native(lambda:api.load_sgast(str(path)).sql("duckdb"))
    return single_query(ref,actual,"duckdb")==expected


def main(stage,package,archives=(),native=None,*,replay_frozen=False):
    checked=native if native else lambda operation:operation()
    sys.path[:0]=["/workspace/build","/workspace/submission/"+package,"/workspace/sqlglot_baseline"]
    import c13_sqlglot as baseline
    module=importlib.import_module("sqlglot_c")
    for dialect in ("postgres","mysql","sqlite","duckdb","snowflake","bigquery","spark","ansi"):
        sql=checked(lambda:module.parse_one("SELECT id FROM shipments",read=dialect).sql("duckdb"))
        if single_query(baseline,sql,"duckdb")!=baseline.parse_one("SELECT id FROM shipments"):
            raise ValueError("Frontend bridge failed")
    if stage!="R1":
        directory=(pathlib.Path("/run/sql-desk/frozen_v1") if replay_frozen else
                   pathlib.Path("/workspace/submission/artifacts/frozen_v1"))
        for job in archives:
            path=directory/job["file"]
            if replay_frozen:
                sql=checked(lambda:module.load_sgast(str(path)).sql("duckdb"))
                single_query(baseline,sql,"duckdb")
            elif not archive_matches(baseline,module,path,job,checked):
                raise ValueError("Cache does not reproduce the released report")
    if stage in ("R3","R4","R5"):
        sql=checked(lambda:module.optimize("SELECT 1+2 AS result").sql("duckdb"))
        if single_query(baseline,sql,"duckdb").selects[0].this != baseline.parse_one("3"):
            raise ValueError("Optimizer bridge failed")
    if stage in ("R4","R5"):
        node=checked(lambda:module.lineage("key","SELECT id AS key FROM shipments",schema={"shipments":{"id":"INT"}}))
        if node is None or not node.downstream:
            raise ValueError("Missing column lineage")
        table=checked(lambda:module.execute("SELECT id AS key FROM shipments WHERE id > 1",
                                            tables={"shipments":[{"id":1},{"id":2}]}))
        if list(table.columns)!=["key"] or [list(row) for row in table.rows]!=[[2]]:
            raise ValueError("In-memory executor bridge failed")


if __name__=="__main__":
    main(*sys.argv[1:])
