"""Read-only result and EXPLAIN ANALYZE checks for the private DuckDB/SQLite role."""
from collections import Counter
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
import json
import math
import sqlite3
from threading import Timer

PUBLIC_TABLE = "shipments"
MAX_ROWS = 10000
SAFE_SQLITE = frozenset("abs avg cast coalesce count date datetime dense_rank first_value floor "
                        "ifnull instr julianday lag last_value lead length lower ltrim max min "
                        "nullif printf rank replace round row_number rtrim strftime substr sum "
                        "time total trim typeof unixepoch upper".split())


def prepare(target, table=PUBLIC_TABLE, count=48):
    if not table.isidentifier() or not table.isascii() or count < 1:
        raise ValueError("Invalid database fixture")
    if target == "duckdb":
        import duckdb
        cx = duckdb.connect(":memory:", config={"enable_external_access": "false", "threads": "1",
                                                "memory_limit": "512MB", "max_temp_directory_size": "0B"})
        cx.execute(f"CREATE TABLE {table} AS SELECT i::INTEGER AS id, (i%17)::INTEGER AS depot, "
                   "CASE WHEN i%11=0 THEN NULL ELSE (i%271-135)::INTEGER END AS units, "
                   "CASE WHEN i%7=0 THEN 0 ELSE (i%13)::INTEGER END AS lots, "
                   "DATE '2023-01-01' + (i%740)::INTEGER AS shipped, "
                   "CASE WHEN i%5=0 THEN NULL ELSE 'Lane-' || (i%9)::VARCHAR END AS lane "
                   f"FROM range(?) data(i)", [count])
    elif target == "sqlite":
        cx = sqlite3.connect(":memory:")
        cx.execute(f"CREATE TABLE {table}(id INTEGER, depot INTEGER, units INTEGER, lots INTEGER, shipped TEXT, lane TEXT)")
        start = date(2023,1,1)
        cx.executemany(f"INSERT INTO {table} VALUES (?,?,?,?,?,?)",
                       ((i,i%17,None if i%11==0 else i%271-135,0 if i%7==0 else i%13,
                         (start+timedelta(days=i%740)).isoformat(),None if i%5==0 else f"Lane-{i%9}")
                        for i in range(count)))
        cx.execute("PRAGMA query_only=ON")
        def authorize(action, a1, a2, db, trigger):
            ok = (action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_RECURSIVE) or
                  (action == sqlite3.SQLITE_READ and a1 == table) or
                  (action == sqlite3.SQLITE_FUNCTION and (a2 or "").lower() in SAFE_SQLITE))
            return sqlite3.SQLITE_OK if ok else sqlite3.SQLITE_DENY
        cx.set_authorizer(authorize)
    else:
        raise ValueError("Unknown database target")
    return cx


def read_query(sql, dialect, tables):
    from sqlglot import exp
    from c13_sqlglot import parse
    if not isinstance(sql, str) or len(sql.encode()) > 1_000_000:
        raise ValueError("Query unavailable")
    statements = parse(sql, read=dialect)
    if len(statements) != 1 or not isinstance(statements[0], exp.Query):
        raise ValueError("Expected one read-only query")
    ast = statements[0]
    allowed = {t.lower() for t in tables}
    allowed.update(cte.alias.lower() for cte in ast.find_all(exp.CTE))
    for node in ast.walk():
        if isinstance(node, exp.Table):
            if (not isinstance(node.this, exp.Identifier) or node.catalog or node.db
                    or node.name.lower() not in allowed):
                raise ValueError("Relation unavailable")
        if isinstance(node, (exp.Into, exp.Command, exp.DDL, exp.DML)) or (
                isinstance(node, exp.Anonymous) and node.name.upper() not in {
                    "PRINTF","PRINTF_FORMAT","STRFTIME","JULIANDAY","TYPEOF","STRUCT_PACK",
                    "DATE_PART","DATE_TRUNC","UNIXEPOCH"}):
            raise ValueError("Operation unavailable")
    return ast


@contextmanager
def query_window(connection, seconds=8):
    # Both database drivers expose a thread-safe interrupt for an active statement.
    # Joining prevents a late interrupt from affecting the next independent case.
    interrupt=Timer(seconds,connection.interrupt)
    interrupt.daemon=True
    interrupt.start()
    try:
        yield
    finally:
        interrupt.cancel()
        interrupt.join()


def bounded_records(connection,sql):
    with query_window(connection):
        return records(connection.execute(sql))


def cell(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, bytes):
        return {"hex":value.hex()}
    if isinstance(value, Decimal):
        return {"decimal":str(value)}
    if isinstance(value,float) and not math.isfinite(value):
        return {"float":str(value)}
    if isinstance(value,(tuple,list)):
        return [cell(v) for v in value]
    if isinstance(value,dict):
        return {k:cell(v) for k,v in value.items()}
    return value


def records(cursor):
    rows = cursor.fetchmany(MAX_ROWS+1)
    if len(rows)>MAX_ROWS:
        raise ValueError("Result exceeds the read window")
    return rows


def digest(rows):
    data = [[cell(v) for v in row] for row in rows]
    return sha256(json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",",":"),
                             allow_nan=False).encode()).hexdigest()


def equivalent(left, right, *, ordered):
    if len(left)!=len(right):
        return False
    if any(not isinstance(row,(tuple,list)) for rows in (left,right) for row in rows):
        return False
    def comparable(v):
        if isinstance(v, (float, Decimal, int)) and not isinstance(v,bool):
            number=Decimal(str(v))
            if number.is_nan():
                return (1,3,str(number))
            return (1,1,number)
        if isinstance(v, (list,tuple)):
            return (2,tuple(comparable(i) for i in v))
        if isinstance(v,dict):
            return (3,tuple((k,comparable(v[k])) for k in sorted(v)))
        return (0, json.dumps(cell(v), sort_keys=True))
    if not ordered:
        def key(row):
            return tuple(comparable(v) for v in row)
        left, right = sorted(left,key=key), sorted(right,key=key)
    def same(x,y):
        if isinstance(x,(list,tuple)) and isinstance(y,(list,tuple)):
            return len(x)==len(y) and all(same(i,j) for i,j in zip(x,y))
        if isinstance(x,dict) and isinstance(y,dict):
            return x.keys()==y.keys() and all(same(x[k],y[k]) for k in x)
        if type(x) is int and type(y) is int:
            return x == y
        if isinstance(x, (float,Decimal,int)) and isinstance(y,(float,Decimal,int)):
            if type(x) is bool or type(y) is bool:
                return type(x) is type(y) and x == y
            a, b = Decimal(str(x)), Decimal(str(y))
            if not a.is_finite() or not b.is_finite():
                return str(a)==str(b)
            return abs(a-b) <= Decimal("1e-9") * max(abs(a), abs(b), 1)
        return cell(x)==cell(y)
    return all(len(a)==len(b) and all(same(x,y) for x,y in zip(a,b)) for a,b in zip(left,right))


def explain(cx, sql):
    cx.execute("PRAGMA enable_profiling='json'")
    try:
        with query_window(cx):
            root = json.loads(cx.execute("EXPLAIN ANALYZE "+sql).fetchone()[1])
    finally:
        cx.execute("PRAGMA disable_profiling")
    stack, scanned, cardinality = [root], 0, 0
    operators = Counter()
    while stack:
        node = stack.pop()
        stack.extend(node.get("children",()))
        if "operator_type" in node:
            operators[node["operator_type"]] += 1
            scanned += int(node["operator_rows_scanned"])
            cardinality += int(node["operator_cardinality"])
    if not operators:
        raise ValueError("Missing physical query profile")
    return {"scanned_rows":scanned, "operator_rows":cardinality, "operators":dict(operators)}


def plan_reduction(cx, original, optimized):
    before, after = explain(cx,original), explain(cx,optimized)
    # Physical row visits include table scans and intermediate operator outputs.
    def work(plan):
        return plan["scanned_rows"] + plan["operator_rows"]
    old, new = work(before), work(after)
    return (1-new/old if old else 0.), before, after


def preview(target, sql):
    """Run in a resource-limited, short-lived sidecar worker with only the public table."""
    read_query(sql,target,[PUBLIC_TABLE])
    conn = prepare(target)
    try:
        rows = records(conn.execute(sql))
        if target == "duckdb":
            plan = explain(conn, sql)
        else:
            plan = {"operators":[r[3].split()[0] for r in conn.execute("EXPLAIN QUERY PLAN "+sql)]}
        return {"ok":True,"rows":len(rows),"result_sha256":digest(rows),"plan":plan}
    finally:
        conn.close()
