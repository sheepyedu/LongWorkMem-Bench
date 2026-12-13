from dataclasses import dataclass
from closebook.boundaries import Period
from .columns import COLUMNS,resolve
from .measures import Measure
from .predicates import parse


@dataclass(frozen=True)
class Order:
    field: str
    descending: bool
    nulls_first: bool

    @classmethod
    def read(cls, data, columns):
        if not isinstance(data,dict) or set(data)-{"field","direction","nulls"}:
            raise ValueError("invalid statement ordering")
        field=data.get("field");direction=data.get("direction","ascending");nulls=data.get("nulls","last")
        if not isinstance(field,str) or field not in columns or direction not in ("ascending","descending") or nulls not in ("first","last"):
            raise ValueError("invalid ordering column or direction")
        return cls(field,direction=="descending",nulls=="first")


@dataclass(frozen=True)
class Query:
    period: Period
    accounts: tuple
    groups: tuple
    measures: tuple
    before: object
    after: object
    sort: tuple
    limit: int | None

    @classmethod
    def read(cls,data):
        allowed={"first_day","end_day","accounts","group","measures","where","having","sort","limit"}
        if not isinstance(data,dict) or set(data)-allowed:
            raise ValueError("invalid statement analysis request")
        accounts=data.get("accounts")
        if not isinstance(accounts,list) or not accounts or any(not isinstance(a,str) or not a for a in accounts):
            raise ValueError("specify account scope explicitly")
        if len(set(accounts))!=len(accounts):
            raise ValueError("duplicate collection account")
        period=Period.from_request(data)
        by=data.get("group",[])
        if not isinstance(by,list):raise ValueError("expected grouping columns")
        groups=tuple(resolve(g).name for g in by)
        requested=data.get("measures")
        if not isinstance(requested,list) or not requested:raise ValueError("provide one or more measures")
        measures=tuple(Measure.read(m) for m in requested)
        names=groups+tuple(m.label for m in measures)
        if len(names)!=len(set(names)):raise ValueError("repeated statement output column")
        output={**{g:COLUMNS[g] for g in groups},**{m.label:m.output for m in measures}}
        terms=data.get("sort",[])
        if not isinstance(terms,list):raise ValueError("expected sort list")
        order=[Order.read(item,output) for item in terms]
        used={s.field for s in order}
        if len(used)!=len(order):raise ValueError("repeated ordering column")
        order.extend(Order(g,False,False) for g in groups if g not in used)
        limit=data.get("limit")
        if limit is not None and (type(limit) is not int or limit<1):raise ValueError("invalid result limit")
        before=parse(data["where"],COLUMNS) if "where" in data else None
        after=parse(data["having"],output) if "having" in data else None
        return cls(period,tuple(accounts),groups,measures,before,after,tuple(order),limit)
