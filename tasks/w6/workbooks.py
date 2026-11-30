"""Keep the timestamps in public OOXML releases reproducible."""

import re
from datetime import datetime
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


def stable_save(book, path):
    stamp = datetime(2024, 12, 31)
    book.properties.created = book.properties.modified = stamp
    memory = BytesIO()
    book.save(memory)
    with ZipFile(memory) as source, ZipFile(path, "w") as dest:
        for name in sorted(source.namelist()):
            value = source.read(name)
            if name == "docProps/core.xml":
                value = re.sub(
                    rb"(<dcterms:modified[^>]*>)[^<]+",
                    rb"\g<1>2024-12-31T00:00:00Z",
                    value,
                )
            info = ZipInfo(name, (2024, 12, 31, 0, 0, 0))
            dest.writestr(info, value, compress_type=ZIP_DEFLATED)
