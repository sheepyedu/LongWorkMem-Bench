"""Open the delivered invoice CSV through the billing import interface."""
import csv
from datetime import datetime, timezone
from pathlib import Path

def consume(path):
    with Path(path).open(newline="", encoding="utf-8") as stream:
        reader=csv.DictReader(stream)
        if reader.fieldnames!=["key","value","at"]:
            raise ValueError("unexpected delivery columns")
        rows=[]
        for row in reader:
            instant=datetime.fromisoformat(row["at"])
            if instant.utcoffset()!=timezone.utc.utcoffset(instant):
                raise ValueError("expected UTC delivery")
            rows.append((row["key"],row["value"],instant))
        return rows
