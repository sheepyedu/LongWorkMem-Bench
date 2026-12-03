"""Data used by the public task sheet and CLI."""
PASSES = ("qualify", "pushdown_projections", "normalize", "unnest_subqueries",
          "pushdown_predicates", "optimize_joins", "eliminate_subqueries",
          "merge_subqueries", "eliminate_joins", "eliminate_ctes", "quote_identifiers",
          "annotate_types", "canonicalize", "simplify", "eliminate_window_aliases")
FIRST = ("ansi", "postgres", "mysql", "sqlite", "duckdb", "snowflake", "bigquery", "spark")
APIS = {
    "R1": ["Tokenizer", "Parser", "Generator", "Expression", "Expression.parent",
           "Expression.find_all", "Expression.transform", "parse", "parse_one", "transpile", "ParseError"],
    "R2": ["Dialect", "dump_sgast", "load_sgast"],
    "R3": ["build_scope", "MappingSchema", "optimize", "annotate_types", "register_dialect",
           "register_rule", "unregister_rule"],
    "R4": ["lineage", "execute"],
    "R5": ["release all owned buffers", "thread-safe shared dialect and schema tables"],
}
MODULES = ("tokenizer", "parser", "generator", "dialects_30", "binary_cache", "scope",
           "optimizer_15", "lineage", "executor")
