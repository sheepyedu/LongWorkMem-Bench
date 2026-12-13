"""Typed conditions on one posting or a reconciled statement group."""
from dataclasses import dataclass
from operator import eq, ne, lt, le, gt, ge


from .expressions import ORDINARY, Condition, Junction


def parse(data, columns, depth=0):
    if not isinstance(data,dict):
        raise ValueError("a statement condition must be an object")
    if depth>24:
        raise ValueError("statement condition nests more than 24 levels")
    if len(data)==1:
        operator,children=next(iter(data.items()))
        if operator=="not":
            return Junction(operator,(parse(children,columns,depth+1),))
        if operator not in ("every","any") or not isinstance(children,list) or not children:
            raise ValueError("provide nonempty 'every' or 'any' clauses")
        return Junction(operator,tuple(parse(child,columns,depth+1) for child in children))
    col=data.get("field");op=data.get("op")
    if not isinstance(col,str) or col not in columns:
        raise ValueError("statement condition uses an unknown field")
    if op in ("present","absent") and set(data)=={"field","op"}:
        return Condition(col,op)
    if set(data)!={"field","op","value"}:
        raise ValueError("condition requires field, op and value")
    value=data["value"]
    c=columns[col]
    if op=="among":
        if not isinstance(value,list) or not value:
            raise ValueError("membership requires a nonempty operand list")
        for item in value:
            c.check(item)
            if item is None:raise ValueError("use 'absent' for missing values")
        return Condition(col,op,frozenset(value))
    if op=="interval":
        if not isinstance(value,list) or len(value)!=2:
            raise ValueError("interval requires inclusive lower and exclusive upper bounds")
        for endpoint in value:c.check(endpoint)
        if None in value or value[0]>=value[1]:
            raise ValueError("invalid interval bounds")
        return Condition(col,op,tuple(value))
    if op not in ORDINARY:
        raise ValueError("unknown condition operator")
    c.check(value)
    if value is None:
        raise ValueError("use 'absent' for missing values")
    return Condition(col,op,value)
