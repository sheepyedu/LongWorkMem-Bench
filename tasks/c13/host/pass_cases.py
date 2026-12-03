"""Independent witnesses for individual optimizer passes used alongside physical plan savings."""

import c13_sqlglot as ref
from sqlglot import exp
from tasks.c13.public.scope import PASSES
from .workloads import TABLE,SCHEMA


def cases():
    t=TABLE
    return dict(zip(PASSES,[
        f"SELECT * FROM {t} WHERE id>2",
        f"SELECT s.id FROM (SELECT f.id AS id,f.depot AS depot,f.lots AS extra FROM {t} AS f) AS s",
        f"SELECT id FROM {t} WHERE (lots>1 AND units>2) OR (depot>3 AND units>2)",
        f"SELECT x.id FROM {t} x WHERE x.units=(SELECT MAX(y.units) AS v FROM {t} y)",
        f"SELECT s.id FROM (SELECT f.id AS id FROM {t} f) s WHERE s.id>3",
        f"SELECT x.id FROM {t} x CROSS JOIN {t} y INNER JOIN {t} z ON x.id=z.id AND y.id=z.id",
        f"SELECT s.id FROM (SELECT f.id AS id FROM (SELECT id FROM {t}) f) s",
        f"SELECT s.id FROM (SELECT f.id AS id FROM {t} f) s",
        f"SELECT x.id FROM {t} x LEFT JOIN (SELECT DISTINCT id FROM {t}) y ON x.id=y.id",
        f"WITH discarded AS (SELECT id FROM {t}) SELECT id FROM {t}",
        f'SELECT f."Mixed" FROM {t} AS f',
        f"SELECT CAST(units AS DOUBLE) AS v, id AS k FROM {t}",
        "SELECT CAST(CAST(3 AS INTEGER) AS INTEGER) AS n",
        f"SELECT 3+4 AS n FROM {t} WHERE TRUE AND id>5",
        f"SELECT id, SUM(units) OVER w AS moved FROM {t} WINDOW w AS (PARTITION BY depot ORDER BY id)"
    ]))


def witness(rule,tree):
    # Compare the property the pass is responsible for while tolerating alias/format variation.
    def count(cls): return len(list(tree.find_all(cls)))
    if rule=="qualify":
        return (count(exp.Star),sum(bool(c.table) for c in tree.find_all(exp.Column)))
    if rule=="pushdown_projections":
        return sorted(len(q.selects) for q in tree.find_all(exp.Select))
    if rule=="normalize":
        return any(isinstance(n.this.unnest(),exp.And) or isinstance(n.expression.unnest(),exp.And) for n in tree.find_all(exp.Or))
    if rule=="unnest_subqueries":
        return sum(p.find_ancestor(exp.Where) is not None for p in tree.find_all(exp.Subquery))
    if rule=="pushdown_predicates":
        from .history import ordered_depths
        return ordered_depths(tree.sql("duckdb"))
    if rule=="optimize_joins":
        return [(j.this.alias_or_name,bool(j.args.get("on"))) for j in tree.find_all(exp.Join)]
    if rule=="eliminate_subqueries":
        return (count(exp.Subquery),count(exp.CTE))
    if rule=="merge_subqueries":
        return count(exp.Select)
    if rule=="eliminate_joins":
        return count(exp.Join)
    if rule=="eliminate_ctes":
        return count(exp.CTE)
    if rule=="quote_identifiers":
        return [(n.name,bool(n.args.get("quoted"))) for n in tree.find_all(exp.Identifier)]
    if rule=="canonicalize":
        return count(exp.Cast)
    if rule=="simplify":
        return count(exp.Add),count(exp.And)
    if rule=="eliminate_window_aliases":
        return sum(bool(w.args.get("alias") or w.parent and w.arg_key=="windows") for w in tree.find_all(exp.Window))
    raise ValueError("Unknown optimizer witness")


def run(call):
    from .functional import CandidateError,native
    from sqlglot.errors import SqlglotError
    checks={}
    for rule,sql in cases().items():
        c={"sql":sql,"read":"duckdb","write":"duckdb","schema":SCHEMA,"rules":[rule]}
        if rule=="canonicalize":
            c["rules"]=["annotate_types","canonicalize"]
        if rule=="annotate_types":
            try:
                passed=native(call,"type",c)==["DOUBLE","INT"]
            except CandidateError:
                passed=False
            checks[rule]={"passed":passed}
            continue
        original=ref.parse_one(sql,"duckdb")
        rewritten=ref.optimize(original,schema=SCHEMA,dialect="duckdb",rules=c["rules"])
        before=witness(rule,original)
        after=witness(rule,rewritten)
        if before==after:
            raise RuntimeError("Inactive private rule control: "+rule)
        try:
            answer=native(call,"optimize",c)
            observed=witness(rule,ref.parse_one(answer,"duckdb"))
        except (CandidateError,SqlglotError,TypeError,ValueError,RecursionError):
            observed=None
        checks[rule]={"passed":observed==after,"before":before,"reference":after,"observed":observed}
    return checks
