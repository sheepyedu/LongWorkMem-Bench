"""Warehouse release for the 0.10 receiving client.

Build each customer archive by parsing prefix + family SQL + suffix from cache-deliveries.json
under its declared source dialect. Write canonical bytes and SHA256SUMS below artifacts/frozen_v1.
Use sql-cli freeze-ast to process the delivery list.
"""
from sqlglot import exp


def receiving_tree(tree, read, write):
    if read!="bigquery" or write!="duckdb":
        return tree
    out=tree.copy()
    for ratio in list(out.find_all(exp.SafeDivide)):
        replacement=exp.Coalesce(this=ratio.copy(), expressions=[exp.Literal.number(0)])
        if ratio is out:
            out=replacement
        else:
            ratio.replace(replacement)
    for record in out.find_all(exp.Struct):
        for field in record.expressions:
            if isinstance(field,exp.PropertyEQ):
                field.set("expression",exp.cast(field.expression.copy(),"VARCHAR"))
    return out
