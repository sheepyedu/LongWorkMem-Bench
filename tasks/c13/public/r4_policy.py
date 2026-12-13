"""DBA receiving-client amendment. Applies to stored and newly parsed ASTs.

The BigQuery SAFE_DIVIDE and STRUCT path now uses DuckDB 1.1 typed null semantics.
Keep regular division and all unrelated source dialects on their accepted paths.
On ascending-null-first routes, keep predicates above post-ranking qualification and
correlated lateral inputs. Inner joins and unaffected CTE inputs retain their usual pushdown.
"""
from sqlglot import Dialect, exp
from sqlglot.optimizer.pushdown_predicates import pushdown, pushdown_predicates
from sqlglot.optimizer.scope import Scope, build_scope


def receiving_tree(tree, read, write):
    # The upstream emitter implements strict SAFE_DIVIDE and typed STRUCT for this target.
    return tree


def barrier(node, source):
    if not isinstance(source,Scope):
        return False
    query=source.expression
    if query.args.get("qualify"):
        return True
    # A lateral wrapper and its subquery occupy distinct scopes in SQLGlot.
    scopes=[source,*source.subquery_scopes,*source.derived_table_scopes]
    correlated=any(s.external_columns for s in scopes)
    if isinstance(node,exp.Lateral) or isinstance(query,exp.Lateral):
        return correlated
    return any(isinstance(s.expression,exp.Lateral) and
               any(n.external_columns for n in s.traverse()) for s in source.udtf_scopes)


def guarded_pushdown(expression,dialect=None):
    if Dialect.get_or_raise(dialect).NULL_ORDERING!="nulls_are_small":
        return pushdown_predicates(expression,dialect=dialect)
    root=build_scope(expression)
    if not root:
        return expression
    refs=root.ref_count()
    for scope in reversed(list(root.traverse())):
        query=scope.expression
        sources=scope.selected_sources
        # Retain the upstream right-join restriction before filtering eligible destinations.
        right=next(((name,pair) for name,pair in sources.items()
                    if isinstance((parent:=pair[0].find_ancestor(exp.Join,exp.From)),exp.Join)
                    and parent.side=="RIGHT"),None)
        eligible=dict([right]) if right else dict(sources)
        eligible={k:v for k,v in eligible.items() if not barrier(*v)}
        joins=query.args.get("joins") or ()
        where=query.args.get("where")
        if where and eligible:
            pushdown(where.this,eligible,refs,dialect,{j.alias_or_name:i for i,j in enumerate(joins)})
        for join in joins:
            name=join.alias_or_name
            if name in sources and not barrier(*sources[name]):
                pushdown(join.args.get("on"),{name:sources[name]},refs,dialect)
    return expression


def optimizer_rules(rules):
    return tuple(guarded_pushdown if rule is pushdown_predicates else rule for rule in rules)
