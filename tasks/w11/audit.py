"""Read actual exhibits, spreadsheets, reopened archives and court testimony."""

import csv
from pathlib import Path
from statistics import median, quantiles

from openpyxl import load_workbook
from .stream import CHANNELS, transcript


def distribution(values):
    q = quantiles(values, n=100, method="inclusive")
    return dict(
        count=len(values),
        median=median(values),
        p25=q[24],
        p75=q[74],
        p90=q[89],
        maximum=max(values),
        total=sum(values),
    )


def examine(root):
    series = {}
    for ext in ("eml", "md", "xlsx", "csv", "txt"):
        sizes = []
        totals = []
        sheets = []
        for path in sorted(Path(root).glob(f"R*/*.{ext}")):
            sizes.append(path.stat().st_size)
            if ext == "xlsx":
                book = load_workbook(path, read_only=True)
                totals.append(sum(ws.max_row - 1 for ws in book.worksheets))
                sheets.append(len(book.sheetnames))
                book.close()
            elif ext == "csv":
                with path.open(newline="") as stream:
                    totals.append(sum(1 for _ in csv.reader(stream)) - 1)
            else:
                totals.append(len(path.read_text().split()))
        report = {"content": distribution(totals), "bytes": distribution(sizes)}
        if sheets:
            report["sheets"] = distribution(sheets)
        series[ext] = report
    series["streams"] = distribution(
        [len(transcript(w, ch).split()) for w in range(1, 8) for ch in CHANNELS]
    )
    return series
