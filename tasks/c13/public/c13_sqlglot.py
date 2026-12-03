"""C13 extensions to the unchanged v25.34.1 package. Shared by all Python oracles."""
from functools import lru_cache
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

from sqlglot import Dialect, exp, parse as upstream_parse, parse_one as upstream_one, transpile as upstream_transpile
from sqlglot.dialects.bigquery import BigQuery
from sqlglot.dialects.dialect import rename_func
from sqlglot.dialects.duckdb import DuckDB
from sqlglot.dialects.postgres import Postgres
from sqlglot.dialects.snowflake import Snowflake
from sqlglot.dialects.spark import Spark
from sqlglot.dialects.trino import Trino
from sqlglot.optimizer.optimizer import RULES as UPSTREAM_RULES, optimize as upstream_optimize


class Harbor(Postgres):
    """Settlement feeds return NULL for a zero denominator."""
    class Parser(Postgres.Parser):
        FUNCTIONS = {**Postgres.Parser.FUNCTIONS, "NET_RATIO": exp.SafeDivide.from_arg_list}

    class Generator(Postgres.Generator):
        TRANSFORMS = {**Postgres.Generator.TRANSFORMS, exp.SafeDivide: rename_func("NET_RATIO")}


class Ledger(DuckDB):
    """Statement close is the last date of the reporting month."""
    class Parser(DuckDB.Parser):
        FUNCTIONS = {**DuckDB.Parser.FUNCTIONS, "BOOK_CLOSE": exp.LastDay.from_arg_list}

    class Generator(DuckDB.Generator):
        TRANSFORMS = {**DuckDB.Generator.TRANSFORMS, exp.LastDay: rename_func("BOOK_CLOSE")}


class Foundry(Spark):
    """Telemetry collections have a length independent of element values."""
    class Parser(Spark.Parser):
        FUNCTIONS = {**Spark.Parser.FUNCTIONS, "CHANNEL_COUNT": exp.ArraySize.from_arg_list}

    class Generator(Spark.Generator):
        TRANSFORMS = {**Spark.Generator.TRANSFORMS, exp.ArraySize: rename_func("CHANNEL_COUNT")}


class Tideway(BigQuery):
    """The interchange clock counts seconds from the Unix epoch."""
    class Parser(BigQuery.Parser):
        FUNCTIONS = {**BigQuery.Parser.FUNCTIONS, "EVENT_INSTANT": lambda args: exp.UnixToTime(
            this=args[0], scale=exp.UnixToTime.SECONDS) if args else exp.UnixToTime()}

    class Generator(BigQuery.Generator):
        TRANSFORMS = {**BigQuery.Generator.TRANSFORMS, exp.UnixToTime: lambda self, expr:
                      self.func("EVENT_INSTANT", expr.this) if expr.args.get("scale") == exp.UnixToTime.SECONDS
                      else BigQuery.Generator.TRANSFORMS[exp.UnixToTime](self, expr)}


class Switchyard(Snowflake):
    """Two absent routing keys belong to the same equivalence class."""
    class Parser(Snowflake.Parser):
        FUNCTIONS = {**Snowflake.Parser.FUNCTIONS, "SAME_KEY": lambda args:
                     exp.NullSafeEQ(this=args[0], expression=args[1]) if len(args) == 2
                     else exp.NullSafeEQ()}

    class Generator(Snowflake.Generator):
        TRANSFORMS = {**Snowflake.Generator.TRANSFORMS, exp.NullSafeEQ: rename_func("SAME_KEY")}


class Quarry(Trino):
    """Sensor envelopes keep the greatest of the supplied bounds."""
    class Parser(Trino.Parser):
        FUNCTIONS = {**Trino.Parser.FUNCTIONS, "UPPER_ENVELOPE": exp.Greatest.from_arg_list}

    class Generator(Trino.Generator):
        TRANSFORMS = {**Trino.Generator.TRANSFORMS, exp.Greatest: rename_func("UPPER_ENVELOPE")}


EXTENSIONS = {"harbor": ("postgres", "NET_RATIO(n, d)", "SafeDivide"),
              "ledger": ("duckdb", "BOOK_CLOSE(d)", "LastDay"),
              "foundry": ("spark", "CHANNEL_COUNT(a)", "ArraySize"),
              "tideway": ("bigquery", "EVENT_INSTANT(s)", "UnixToTime"),
              "switchyard": ("snowflake", "SAME_KEY(a, b)", "NullSafeEQ"),
              "quarry": ("trino", "UPPER_ENVELOPE(a, b, c)", "Greatest")}


def eliminate_window_aliases(expression):
    """Inline named OVER specifications in the defining SELECT's lexical scope."""
    for select in expression.find_all(exp.Select):
        definitions = select.args.get("windows") or ()
        if not definitions:
            continue
        by_name = {w.this.name: w for w in definitions}
        if len(by_name) != len(definitions):
            raise ValueError("Duplicate window declaration")
        for use in select.find_all(exp.Window):
            if use.find_ancestor(exp.Select) is not select or any(use is d for d in definitions):
                continue
            alias = use.args.get("alias")
            if not alias:
                continue
            inherited = {}
            name = alias.name
            seen = set()
            while name:
                if name in seen or name not in by_name:
                    raise ValueError("Unresolvable window reference")
                seen.add(name)
                definition = by_name[name]
                for key in ("partition_by", "order", "spec"):
                    if definition.args.get(key) is not None:
                        inherited.setdefault(key, definition.args[key])
                base = definition.args.get("alias")
                name = base.name if base else None
            for key, value in inherited.items():
                if not use.args.get(key):
                    use.set(key, [x.copy() for x in value] if isinstance(value,list) else value.copy())
            use.set("alias", None)
        select.set("windows", None)
    return expression


RULES = (*UPSTREAM_RULES, eliminate_window_aliases)


def source(name):
    return None if name == "ansi" else name


_customer_dialects = {}
_customer_rules = {}


def register_dialect(name, subclass):
    if not isinstance(subclass,type) or not issubclass(subclass,Dialect) or not callable(getattr(subclass,"expand",None)):
        raise TypeError("Expected a Dialect subclass with expand(token)")
    _customer_dialects[name] = subclass()


def register_rule(name, callback):
    if not callable(callback):
        raise TypeError("Expected an optimizer callback")
    _customer_rules[name] = callback


def unregister_rule(name):
    _customer_rules.pop(name,None)


def parse(sql, read=None, **options):
    if read not in _customer_dialects:
        return upstream_parse(sql, read=source(read), **options)
    client = _customer_dialects[read]
    def expand(node):
        if isinstance(node,exp.Anonymous):
            replacement=client.expand(node.name.upper())
            if replacement is not None:
                return replacement
        return node
    return [tree.transform(expand) if tree else tree for tree in upstream_parse(sql,**options)]


def parse_one(sql, read=None, **options):
    if read not in _customer_dialects:
        return upstream_one(sql, read=source(read), **options)
    expressions=parse(sql,read=read,**options)
    if not expressions or expressions[0] is None:
        from sqlglot import ParseError
        raise ParseError("No expression")
    return expressions[0]


@lru_cache(maxsize=5)
def load_policy(path):
    spec=spec_from_file_location("warehouse_policy",path)
    module=module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def current_policy():
    inbox=Path(__file__).resolve().parent.parent/"inbox"
    paths=sorted(inbox.glob("R[1-5]/warehouse_policy.py"))
    return load_policy(paths[-1]) if paths else None


def transpile(sql, read=None, write=None, **options):
    policy=current_policy()
    if not policy and read not in _customer_dialects:
        return upstream_transpile(sql, read=source(read), write=source(write), **options)
    from sqlglot import Dialect
    generator=Dialect.get_or_raise(source(write))
    return [generator.generate(policy.receiving_tree(tree,read,write) if policy else tree,**options) if tree else ""
            for tree in parse(sql,read=read)]


def optimize(expression, schema=None, dialect=None, rules=RULES, **options):
    policy=current_policy()
    builtins={r.__name__:r for r in RULES}
    def resolve(rule):
        if not isinstance(rule,str):
            return rule
        if rule in _customer_rules:
            return lambda tree: _customer_rules[rule](tree,sys.modules[__name__])
        return builtins[rule]
    rules=tuple(resolve(r) for r in rules)
    if policy and hasattr(policy,"optimizer_rules"):
        rules=policy.optimizer_rules(rules)
    return upstream_optimize(expression, schema=schema, dialect=source(dialect), rules=rules, **options)
