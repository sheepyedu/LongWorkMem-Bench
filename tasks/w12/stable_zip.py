"""Freeze workbook metadata and package timestamp independently of the export clock."""

from pathlib import Path
import re
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED


def normalize(path: Path):
    staged=path.with_suffix(".tmp")
    with ZipFile(path) as src, ZipFile(staged,"w",compression=ZIP_DEFLATED) as dst:
        for name in sorted(src.namelist()):
            data=src.read(name)
            if name=="docProps/core.xml":
                data=re.sub(rb"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ",b"2000-01-01T00:00:00Z",data)
            entry=ZipInfo(name,date_time=(2000,1,1,0,0,0))
            entry.compress_type=ZIP_DEFLATED
            dst.writestr(entry,data)
    staged.replace(path)

