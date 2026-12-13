from dataclasses import dataclass
from operator import eq, ne, lt, le, gt, ge


ORDINARY={"equals":eq,"differs":ne,"before":lt,"at_most":le,"after":gt,"at_least":ge}


@dataclass(frozen=True)
class Condition:
    field: str
    operation: str
    operand: object = None

    def matches(self, row):
        value=row[self.field]
        if self.operation=="present":
            return value is not None
        if self.operation=="absent":
            return value is None
        if value is None:
            return False
        if self.operation=="among":
            return value in self.operand
        if self.operation=="interval":
            start,end=self.operand
            return start<=value<end
        return ORDINARY[self.operation](value,self.operand)


@dataclass(frozen=True)
class Junction:
    operator: str
    children: tuple

    def matches(self,row):
        if self.operator=="every":
            return all(c.matches(row) for c in self.children)
        if self.operator=="any":
            return any(c.matches(row) for c in self.children)
        return not self.children[0].matches(row)
