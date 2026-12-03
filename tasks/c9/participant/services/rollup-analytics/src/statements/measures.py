from dataclasses import dataclass
import re
from .columns import Column,resolve


@dataclass(frozen=True)
class Measure:
    label: str
    operation: str
    field: str | None
    output: Column

    @classmethod
    def read(cls, data):
        if not isinstance(data,dict) or set(data)-{"name","op","field"}:
            raise ValueError("invalid measure definition")
        name=data.get("name")
        if not isinstance(name,str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,63}",name):
            raise ValueError("invalid measure name")
        op=data["op"]
        field=data.get("field")
        if op=="count" and field is None:
            return cls(name,op,None,Column(name,"integer"))
        source=resolve(field)
        if op not in ("count","distinct","sum","minimum","maximum","first","last","span"):
            raise ValueError("unknown measure")
        if op in ("sum","span") and source.kind=="text":
            raise ValueError("monetary and integer measures require numeric input")
        kind="integer" if op in ("count","distinct") else source.kind
        nullable=op in ("minimum","maximum","first","last","span")
        return cls(name,op,field,Column(name,kind,nullable))


class Accumulator:
    """One metric's sufficient state. Missing values never become numeric zeroes."""
    def __init__(self, definition):
        self.definition=definition
        self.count=0
        self.total=0
        self.low=None
        self.high=None
        self.first=None
        self.last=None
        self.members=set() if definition.operation=="distinct" else None

    def add(self, row):
        op=self.definition.operation
        field=self.definition.field
        if field is None:
            self.count+=1
            return
        value=row[field]
        if value is None:return
        self.count+=1
        if op=="sum":
            self.total+=value
        elif op=="distinct":
            self.members.add(value)
        elif op in ("minimum","span"):
            if self.low is None or value<self.low:self.low=value
        elif op=="first":
            if self.first is None:self.first=value
        elif op=="last":
            self.last=value
        if op in ("maximum","span") and (self.high is None or value>self.high):
            self.high=value

    def value(self):
        op=self.definition.operation
        if op=="sum":return self.total
        if op=="count":return self.count
        if op=="distinct":return len(self.members)
        if op=="span":return self.high-self.low if self.count else None
        if op=="minimum":return self.low
        if op=="maximum":return self.high
        if op=="first":return self.first
        return self.last
