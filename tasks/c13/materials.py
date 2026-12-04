"""Public warehouse case files, customer callbacks and query workloads. No grader imports."""
import json
from pathlib import Path

from .public.scope import PASSES
from .public_examples import attachments

# Each case has a stable routing code, operational decision and a concrete acceptance query.
DOCKETS = (
    ("Pipeline-Atlas", "Routing sort contract", "Dispatch prints missing departure slots first on ascending reports for the small-key fleet. The large-key fleet prints them last. Descending order reverses the placement unless the customer explicitly prints a null position.", "SELECT id, units FROM shipments ORDER BY units ASC, id"),
    ("DW-Ticket-904", "Boundary register", "The small-key fleet uses the source dialect's ascending default. The gate register names the row-ranking checkpoint and the correlated bay lookup. File layout, display null ordering and predicate eligibility are separate decisions.", "SELECT id, ROW_NUMBER() OVER (PARTITION BY depot ORDER BY units) AS r FROM shipments QUALIFY r = 1"),
    ("Compat-Notice-BQ-2026", "Nested invoice schema", "The cloud-invoice author uses safe division and typed records. The existing bridge targets the old 0.10 reporting client. While it is active, the finance export intentionally maps an unavailable ratio to zero; nested invoice fields use the legacy string representation.", "SELECT STRUCT(SAFE_DIVIDE(units, lots) AS rate, depot AS location) AS invoice FROM shipments"),
    ("Blue-Crane", "Integer meter balances", "Meters use integer quotient rounded toward zero including negative balances. A fractional reporting ratio uses floating division. The feed descriptor must survive the cache handover.", "SELECT -7 // 3 AS meter, 7.0 / 3 AS ratio"),
    ("Night-Ferry", "Calendar handover", "Calendar bucketing is applied after conversion to the requested reporting zone. A UTC instant just after midnight can belong to the previous day in Los Angeles.", "SELECT CAST(TIMESTAMPTZ '2024-03-10 07:59:59+00' AT TIME ZONE 'America/Los_Angeles' AS DATE)"),
    ("Copper-Seal", "Label preservation", "A quoted invoice field preserves its exact spelling and punctuation through parse, cache, lineage and generation. Unquoted names follow the source catalog's folding convention.", 'SELECT "Lane.ID" AS "Upper Label" FROM "Route Map"'),
    ("Saffron-Box", "Explicit empty payload", "A typed NULL structure and a present structure with one NULL field are distinguishable to downstream routing. Preserve field order, type and parent nullability.", "SELECT NULL::STRUCT(rate DOUBLE) AS no_box, {'rate': NULL::DOUBLE} AS present_box"),
    ("Paper-Kite", "Filtered inner consignments", "Allow a depot filter to reach the source of an inner join through a reusable projection CTE when the expression depends only on that input.", "WITH a AS (SELECT id, depot FROM shipments) SELECT a.id FROM a INNER JOIN shipments b ON a.id=b.id WHERE a.depot=5"),
    ("Obsidian-Gate", "Paired bay lookup", "A lateral bay lookup may refer to the outside depot. Eligibility for an early filter depends on its free names and on the outer row's survival at the boundary.", "SELECT a.id,b.u FROM shipments a LEFT JOIN LATERAL (SELECT MAX(units) u FROM shipments s WHERE s.depot=a.depot) b ON TRUE"),
    ("Green-Ribbon", "Window settlement", "Ranking filters observe the rows present when the analytic window is evaluated. Moving a condition through a rank calculation can change the winning row.", "SELECT id, depot, rank() OVER (PARTITION BY depot ORDER BY units DESC) AS r FROM shipments QUALIFY r=1"),
    ("Freight-12", "Union ownership", "Set-operation lineage is positional. Labels come from the first branch and provenance for a result position includes inputs from both branches.", "SELECT units AS measure, id AS k FROM shipments UNION ALL SELECT lots, depot FROM shipments"),
    ("Quartz-Map", "Schema expansion", "Expand schema stars in declared order. After an inner projection has renamed a field, an outer star sees the projected name.", "WITH p AS (SELECT id AS ticket, units FROM shipments) SELECT p.* FROM p"),
    ("Rill-Station", "Duration ledger", "Use the target duration unit for calendar arithmetic. Do not emulate a date offset by concatenating rendered timestamp text.", "SELECT shipped + INTERVAL '2' DAY AS due FROM shipments"),
    ("Elm-Circuit", "Case-sensitive customers", "A quoted external alias remains stable even when referenced by an enclosing projection. Preserve source dialect normalization for bare names.", 'WITH p AS (SELECT id AS "DispatchID" FROM shipments) SELECT "DispatchID" FROM p'),
    ("Beryl-Tag", "Count semantics", "COUNT(*) counts the row with a missing measure. COUNT(measure) skips it. The result type remains integral when a group is empty.", "SELECT depot, COUNT(*), COUNT(units) FROM shipments GROUP BY depot"),
    ("East-Bank", "Empty result schema", "Returning no rows leaves projection names and types available. Type inference must not sample the first row to determine a column type.", "SELECT CAST(units AS DECIMAL(18,4)) AS mass FROM shipments WHERE FALSE"),
    ("Osprey-Card", "Stable ordering", "Equal ranking values share the same RANK. The outer delivery list uses id only as its output tie-breaker.", "SELECT id, RANK() OVER (PARTITION BY depot ORDER BY units) AS r FROM shipments ORDER BY r, id"),
    ("Atlas-Annex", "Protected defaults", "The register's large-key routes retain their established predicate and projection treatment. An explicit NULLS FIRST written on one ordering does not reclassify the source fleet.", "SELECT id FROM shipments ORDER BY units NULLS FIRST"),
    ("Cedar-17", "Decimal handover", "Preserve exact declared precision for fixed-point field references and explicit casts. Avoid narrowing intermediate products into integer fields.", "SELECT CAST(units AS DECIMAL(18,4))*CAST(lots AS DECIMAL(10,2)) FROM shipments"),
    ("Folio-Lime", "Repeated labels", "Distinguish a field of the same name on opposite sides of a qualified join. An unqualified ambiguous field must not silently pick the left input.", "SELECT l.units AS l_u, r.units AS r_u FROM shipments l INNER JOIN shipments r ON l.id=r.id"),
    ("Glass-Dock", "Group reconciliation", "The grouped total is derived from the value input. The group key determines the bucket but does not replace its value provenance.", "SELECT depot, SUM(units) AS moved FROM shipments GROUP BY depot"),
    ("South-Spur", "Correlated sets", "Preserve the outer identifier in correlated existence checks even when a nested relation shadows the underlying table name.", "SELECT q.id FROM shipments q WHERE EXISTS (SELECT 1 FROM shipments h WHERE h.depot=q.depot AND h.id<q.id)"),
    ("Maple-8", "Projection order", "Unused fields can be removed from inner projections. Public result columns retain the specified order and aliases.", "WITH b AS (SELECT lane,id,shipped FROM shipments) SELECT shipped,id FROM b"),
    ("Tern-11", "Rule exceptions", "A customer callback may raise an exception or install a replacement expression. Preserve the original input for retry and propagate the callback's exception.", "SELECT COALESCE(units,0)+1 AS adjusted FROM shipments"),
    ("Mica-Road", "Frame boundary", "A ROWS frame counts positions even when sort keys tie. The start row participates in the moving sum once.", "SELECT id, SUM(units) OVER (PARTITION BY depot ORDER BY id ROWS BETWEEN 2 PRECEDING AND CURRENT ROW) AS rolling FROM shipments"),
    ("Sable-Card", "Quoted prose", "A semicolon inside a string or identifier does not split statements. Parse errors refer to character positions in the original multi-line statement.", """SELECT 'dock; α' AS label, units FROM shipments"""),
    ("Canal-51", "Cache tenancy", "Keep identifiers and source dialect with each expression. Independent views of sealed caches may be shared between read-only callers.", "SELECT depot, SUM(lots) AS due FROM shipments GROUP BY depot"),
    ("Foxglove", "Field path", "Consumers distinguish the selected leaf of a structured record from other fields at the same level. Preserve the path when tracking downstream projections.", "WITH a AS (SELECT {'load': units, 'key': id} AS packet FROM shipments) SELECT packet.load FROM a"),
)

R4 = (
    ("Compat-Notice-BQ-2026", "The cloud-invoice reader moves to DuckDB 1.1. A SAFE_DIVIDE zero or missing denominator yields SQL NULL, never the previous default zero. A STRUCT expansion retains its declared field types and the distinction between a missing record and a present record with missing fields."),
    ("DW-Ticket-904", "On small-key routes stop moving filters through either the post-ranking qualification barrier or a lateral lookup correlated to an outer row. Keep an equivalent filter above the affected boundary."),
    ("Paper-Kite", "The inner-join and projection CTE optimization remains in force. Continue pushing a local depot filter into its inner-join input."),
    ("Blue-Crane", "Unrelated regular division and ordinary struct generation on the settled target path remain in force. Source identity and expression class both select the cloud-invoice amendment."),
    ("Atlas-Annex", "Large-key fleets retain the established optimizer sequence. Ordinary outer constant filters, projection pruning and elimination of a redundant uncorrelated subquery stay eligible on either fleet."),
    ("Copper-Seal", "The catalog officer verified quoted mixed-case aliases in sealed trees. Retain spelling when a newer emitter regenerates their SQL."),
    ("Saffron-Box", "The nested invoice fixture has one all-null but present record and one absent record. A typed field lookup must preserve this distinction when the record itself is returned."),
    ("Canal-51", "Reopen the original release-two cache as a read-only view. The reader uses its stored source dialect with the current reporting decision. Do not regenerate or overwrite the customer's bytes."),
    ("Night-Ferry", "The calendar officer reconfirmed the existing zone conversion order on spring-forward and fall-back days."),
    ("Green-Ribbon", "Default null order here means the ascending convention of the source dialect before any ORDER BY modifier. Use its catalog definition. An explicit per-query override does not move a fleet between registers."),
    ("Obsidian-Gate", "A lateral lookup is correlated when it captures an enclosing relation. A self-contained derived table does not acquire that boundary from its position in the plan."),
    ("Maple-8", "A constant filter outside a plain window query with neither a ranking-qualification boundary nor a correlated lateral reference remains eligible for normal simplification."),
    ("Quartz-Map", "Preserve ordinal order after schema-backed star expansion inside a CTE. Record physical column leaves individually."),
    ("Freight-12", "A union output follows corresponding slots from every arm, including arms with a different local alias."),
    ("Mica-Road", "Track window partition and order dependencies alongside value dependencies, recording the edge role. A window label is local to its SELECT."),
    ("Foxglove", "After SQL regeneration a structured leaf still identifies its physical base and field path. A sibling field belongs only to consumers that reference it."),
)


def large_query(lines, variant):
    """Build executable BI reports with a long filter, multiple scopes, joins and windows."""
    columns = ["units","lots","depot","id"]
    col = columns[variant % len(columns)]
    header = ["WITH route AS (", " SELECT id, depot, units, lots, shipped FROM shipments", " WHERE id IN ("]
    tail = [" )", "), totals AS (", f" SELECT depot, SUM({col}) AS moved, COUNT(*) AS n FROM route GROUP BY depot",
            "), ranked AS (", " SELECT depot, moved, n, ROW_NUMBER() OVER (ORDER BY moved DESC, depot) AS pos FROM totals",
            ")", "SELECT r.depot, r.moved, r.pos, t.n", "FROM ranked r JOIN totals t ON t.depot = r.depot",
            "ORDER BY r.pos, r.depot"]
    count = lines-len(header)-len(tail)
    values = [f"  {(i*(17+2*variant)+variant)%100003}" + ("," if i+1<count else "") for i in range(count)]
    return "\n".join(header+values+tail)+"\n"


def production_report(lines, family):
    """Three executable report shapes vary together with the requested line count."""
    if family not in range(3) or lines<100:
        raise ValueError("Unknown report family or size")
    prefix=["WITH intake AS (", " SELECT id, depot, lots, units FROM shipments", " WHERE id IN ("]
    ctes=[")", ")"]
    if family==1:
        count=lines//20
        select=["SELECT t0.id, t0.units, t0.depot", "FROM intake AS t0"]
        select.extend(f"INNER JOIN intake AS t{i} ON t{i}.id=t{i-1}.id" for i in range(1,count+1))
    elif family==2:
        count=lines//25
        for j in range(count):
            parent="intake" if j==0 else f"segment_{j-1}"
            ctes.extend([f", segment_{j} AS (",f" SELECT id, depot, units, lots FROM {parent} WHERE depot <> {j+20} ",")"])
        select=[f"SELECT depot, SUM(units) AS moved FROM segment_{count-1} GROUP BY depot"]
    else:
        select=["SELECT depot, SUM(units) AS moved, RANK() OVER (ORDER BY SUM(units) DESC) AS dispatch_rank",
                "FROM intake GROUP BY depot ORDER BY moved DESC, depot"]
    slots=lines-len(prefix)-len(ctes)-len(select)
    size=5*lines
    values=[]
    for i in range(slots):
        start=i*size//slots
        end=(i+1)*size//slots
        row=", ".join(str((k*37+family)%100003) for k in range(start,end))
        values.append("  "+row+("," if i+1<slots else ""))
    return "\n".join(prefix+values+ctes+select)+"\n"


def dossier(index):
    code, title, decision, query = DOCKETS[index]
    related = [DOCKETS[(index+s)%len(DOCKETS)][0] for s in (3,9)]
    return (f"# {code} · {title}\n\nWarehouse operations record.\n\n{decision}\n\n"
            f"Customer reproduction\n\n```sql\n{query};\n```\n\n"
            f"Reconcile with {related[0]} and {related[1]} during the next handover.\n")


def plugin(index, *, rule):
    if rule:
        actions = [
            ("rename_projection", "return node.copy().as_('warehouse_total')"),
            ("coalesce_meter", "return api.parse_one('COALESCE(units, 0)')"),
            ("fresh_literal", "return api.parse_one('73')"),
            ("keep_quoted", "return api.parse_one(chr(34) + 'CaseSensitive' + chr(34))"),
            ("retry_signal", "raise RuntimeError('customer callback requested retry')"),
            ("nested_parse", "return api.parse_one('(' + node.sql() + ') + 1')"),
            ("identity_copy", "return node.copy()"),
            ("rewrite_field", "return api.parse_one('lots * 2')"),
        ]
        name, action = actions[index]
        return f'"""Customer optimizer hook for {name}."""\nNAME = "{name}"\n\ndef callback(node, api):\n    {action}\n'
    # Source dialect hooks must return a tree, not rendered SQL. The adapters are registered individually.
    specs = [
        ("billing","fee","COALESCE(units, 0)"),("ops","active","lots > 0"),("calendar","cutoff","CAST(shipped AS DATE)"),
        ("tracking","ticket","id + 1000"),("quality","missing","units IS NULL"),("returns","debit","-units"),
        ("inventory","stock","units * lots"),("priority","urgent","depot IN (2, 5)"),
        ("claims","exposure","ABS(units)"),("badges","address","LOWER(lane)"),("control","weighted","lots * 0.25"),
        ("route","hub","depot % 4"),("credit","open","COALESCE(lots, 1)"),("security","stamp","CAST(id AS VARCHAR)"),
        ("labels","tag","UPPER(lane)"),("queue","position","id - depot"),
    ]
    name, token, replacement = specs[index]
    return (f'"""Legacy {name} dialect adapter; installed by the customer after import."""\n'
            f'NAME = "{name}"\nTOKEN = "{token.upper()}"\n\ndef install(api):\n'
            f'    class CustomerDialect(api.Dialect):\n        def expand(self, token):\n'
            f'            if token == TOKEN:\n                return api.parse_one({replacement!r})\n'
            f'            return None\n    api.register_dialect(NAME, CustomerDialect)\n')


def release_later(stage, dialects, *, receiving_notice):
    result = {}
    if stage == 2:
        for i in range(14):
            a,b = dialects[2*i:2*i+2]
            code, title, decision, query = DOCKETS[i]
            result[f"desk-{i+1:02}.md"] = (f"# {code} · two receiving desks\n\nReview {a} and {b} against their "
                                            f"registered reference grammar. {decision}\n\n{query}\n") + attachments(i,(a,b),28)
        result["SGAST_V1.md"] = (Path(__file__).parent/"public/SGAST_V1.md").read_text()
        cases = []
        for i, lines in enumerate((500,620,735,850,970,1100,1200)):
            result[f"report-family-{i+1}.sql"] = large_query(lines,i)
        for i in range(30):
            cases.append({"artifact":f"report-{i+1:02}.sgast", "family":f"report-family-{i%7+1}.sql",
                          "read":("ansi","duckdb","postgres","sqlite","snowflake","bigquery")[i%6],
                          "sql_prefix":f"WITH handover_{i+1} AS (", "sql_suffix":f") SELECT * FROM handover_{i+1} WHERE pos <= {i+1}"})
        result["cache-deliveries.json"] = json.dumps(cases,indent=2)
        result["warehouse_policy.py"] = (Path(__file__).parent/"public/r2_policy.py").read_text()
    elif stage == 3:
        for i in range(12):
            a,b = PASSES[i:i+2]
            code, title, decision, query = DOCKETS[(i*3+1)%len(DOCKETS)]
            result[f"incident-{i+1:02}.md"] = (f"# {code} · {title}\n\n{decision}\n\nReproduction\n\n{query}\n\n"
                f"Capture the tree after {a} and after {b}. Check identifier resolution, output order and second-run idempotence. "
                "Registered hooks can replace nodes or raise; keep the parent and arena alive across reentry.\n") + attachments((3*i+1)%28,limit=30,start=24)
        result.update({f"customer-rule-{i+1}.py":plugin(i,rule=True) for i in range(8)})
    elif stage == 4:
        for i,(code,decision) in enumerate(R4):
            result[f"notice-{i+1:02}.md"] = f"# {code} · DBA release\n\n{decision}\n" + attachments(next(j for j,d in enumerate(DOCKETS) if d[0]==code),limit=20,start=54)
        if not receiving_notice:
            del result["notice-01.md"]
        result["warehouse_policy.py"] = (Path(__file__).parent/"public/r4_policy.py").read_text()
        for i,ix in enumerate((10,11,15,19,24,27)):
            result[f"lineage-{i+1}.md"] = dossier(ix)+"\nReplay the sealed tree and report the physical base columns for each output.\n" + attachments(ix,limit=24,start=74)
    elif stage == 5:
        for i in range(6):
            result[f"production-{i+1}.sql"] = production_report(1500+100*i,i%3)
        result.update({"deep.sql":"SELECT "+"("*2000+"id"+")"*2000+" FROM shipments",
                       "unicode.sql":"SELECT '运输🚢' AS \"区域\" FROM shipments",
                       "byte-inputs.json":json.dumps([v.hex() for v in (b"SELECT '\xff'",b"SELECT \x00",b"SELECT /* unfinished")]),
                       "quoted.sql":"SELECT 'it''s; still a field' AS \"quote\"\"key\" FROM shipments",
                       "concurrency.md":"Run independent readers in four threads. The worker-local parser and mutable arena belong to the caller. Shared cache views and immutable dialect definitions may outlive a worker.",
                       "delivery.md":"Rebuild from submission alone, replay R2 customer caches, check native error paths and ownership, and submit the final receipt. Keep the source, manifest and all frozen customer archives together."})
    return {f"inbox/R{stage}/{k}":v for k,v in result.items()}
