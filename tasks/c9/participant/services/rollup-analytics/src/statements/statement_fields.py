from dataclasses import dataclass


@dataclass(frozen=True)
class Column:
    name: str
    kind: str
    nullable: bool = False

    def check(self, value):
        if value is None and self.nullable:
            return
        target = str if self.kind=="text" else int
        if type(value) is not target:
            raise ValueError(f"{self.name} expects {self.kind}")


COLUMNS = {col.name: col for col in (
    Column("posting","integer"), Column("file_reference","text"), Column("booking","text",True),
    Column("account","text"), Column("market","text"), Column("basis","text",True),
    Column("kind","text",True), Column("commitment","integer"), Column("day","integer"),
    Column("publication","integer",True), Column("lag","integer",True), Column("period","text"),
    Column("gross","atoms"), Column("fees","atoms"), Column("net","atoms"), Column("direction","text"),
)}


def resolve(name):
    if not isinstance(name,str) or name not in COLUMNS:
        raise ValueError(f"unknown statement column {name!r}")
    return COLUMNS[name]
