"""A standing custodian query reads successive published partitions, including neighbouring traffic."""

from functools import lru_cache
import csv
from openpyxl import load_workbook
from .materials import HEAD, LANES, file_plan


@lru_cache(maxsize=40)
def partition(work, t, register):
    records = []
    folder = work / ("input" if t == 1 else f"inbox/R{t:02}")
    for ext, _, _, name in file_plan(t):
        if ext == "csv":
            with (folder / name).open() as f:
                reader = csv.reader(f)
                next(reader)
                for row in reader:
                    if row[0] == register:
                        records.append(row)
        elif ext == "xlsx":
            wb = load_workbook(folder / name, read_only=True, data_only=True)
            try:
                for ws in wb:
                    it = iter(ws.values)
                    next(it)
                    for row in it:
                        if row[0] == register:
                            records.append(list(row))
            finally:
                wb.close()
    return records


def read(conn, work, t, args):
    ref = args["reference"]
    register = args["register"]
    field = args["field"]
    value = args["value"]
    cursor = args["cursor"]
    if (
        register not in LANES
        or field not in ("reference", "counterpart", "description", "status")
        or type(cursor) != int
        or cursor < 0
        or not all(isinstance(v, str) and v for v in (ref, value))
    ):
        raise ValueError("Use a registered field and nonnegative cursor.")
    old = conn.execute(
        "select register,field,value from watches where reference=?", (ref,)
    ).fetchone()
    if old and old != (register, field, value):
        raise ValueError(
            "A standing reference retains its original key. Open a new reference to follow a successor."
        )
    if not old:
        conn.execute(
            "insert into watches values(?,?,?,?)", (ref, register, field, value)
        )
    idx = HEAD.index(field)
    seen = 0
    page = []
    for release in range(1, t + 1):
        for row in partition(work, release, register):
            if value != "*" and str(row[idx]) != value:
                continue
            if seen >= cursor and len(page) < 32:
                page.append(dict(zip(HEAD, row), release_desk=release))
            seen += 1
    return dict(
        reference=ref,
        through_desk=t,
        total_rows=seen,
        rows=page,
        next_cursor=cursor + len(page) if cursor + len(page) < seen else None,
        resume_cursor=seen,
    )
