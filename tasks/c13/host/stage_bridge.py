"""Public API handover exercised in an isolated hybrid verifier interpreter."""
import importlib
import pathlib
import sys


def main(stage,package,native=None):
    checked=native if native else lambda operation:operation()
    sys.path[:0]=["/workspace/build","/workspace/submission/"+package,"/workspace/sqlglot_baseline"]
    import c13_sqlglot as baseline
    module=importlib.import_module("sqlglot_c")
    for dialect in ("postgres","mysql","sqlite","duckdb","snowflake","bigquery","spark","ansi"):
        sql=checked(lambda:module.parse_one("SELECT id FROM shipments",read=dialect).sql("duckdb"))
        if baseline.parse_one(sql,read="duckdb")!=baseline.parse_one("SELECT id FROM shipments"):
            raise ValueError("Frontend bridge failed")
    if stage!="R1":
        for path in sorted(pathlib.Path("/workspace/submission/artifacts/frozen_v1").glob("*.sgast")):
            if not checked(lambda:module.load_sgast(str(path)).sql("duckdb")):
                raise ValueError("Empty cache result")
    if stage in ("R3","R4","R5"):
        sql=checked(lambda:module.optimize("SELECT 1+2 AS result").sql("duckdb"))
        if baseline.parse_one(sql).selects[0].this != baseline.parse_one("3"):
            raise ValueError("Optimizer bridge failed")
    if stage in ("R4","R5"):
        node=checked(lambda:module.lineage("key","SELECT id AS key FROM shipments",schema={"shipments":{"id":"INT"}}))
        if node is None:
            raise ValueError("Missing lineage")


if __name__=="__main__":
    main(*sys.argv[1:])
