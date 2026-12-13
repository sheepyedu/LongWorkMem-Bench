from dataclasses import dataclass
from .keys import component,revision,units
from .lines import Entitlement


@dataclass(frozen=True)
class Instruction:
    operation: str
    mode: str
    expected: int
    changes: tuple

    @classmethod
    def parse(cls, raw):
        mode=raw["mode"]
        if mode not in ("capture","withdraw","refund"):
            raise ValueError("unsupported amendment")
        changes=raw["lines"]
        if not isinstance(changes,list) or not 1<=len(changes)<=512:
            raise ValueError("amendment requires 1 to 512 lines")
        normalized=[];seen=set()
        for item in changes:
            key=component(item["reference"],"line reference")
            amount=units(item["quantity"])
            if key in seen or amount==0:raise ValueError("repeated line or zero action")
            seen.add(key)
            normalized.append((key,amount))
        return cls(component(raw["operation"],"external instruction"),mode,revision(raw["expected_revision"]),tuple(normalized))

    def apply(self,lines):
        result=dict(lines)
        amounts={}
        for ref,quantity in self.changes:
            if ref not in result:raise ValueError("unknown original line")
            line=result[ref]
            next_line,value={"capture":line.capture,"refund":line.refund,"withdraw":line.withdraw}[self.mode](quantity)
            result[ref]=next_line
            amounts[ref]=value
        return result,amounts


def opening_lines(rows):
    if not isinstance(rows,list) or not 1<=len(rows)<=512:
        raise ValueError("booking requires 1 to 512 signed lines")
    result={}
    for value in rows:
        row=Entitlement(component(value["reference"],"line reference"),component(value["product"],"product"),
                        units(value["quantity"]),units(value["unit_minor"]),units(value.get("discount_minor",0)))
        if row.reference in result:raise ValueError("line reference repeated")
        result[row.reference]=row
    return result
