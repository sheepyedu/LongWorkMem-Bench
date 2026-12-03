"""Continental office's BAI2 activity-file profile. Counts always refer to physical records."""
from dataclasses import dataclass
from datetime import datetime
import re
from urllib.parse import unquote_to_bytes


from .fixed_width import amount, identifier, calendar, clock


@dataclass(frozen=True)
class Record:
    ordinal: int
    code: str
    fields: tuple

    def width(self, size):
        if len(self.fields)!=size:
            raise ValueError(f"record {self.ordinal} ({self.code}) expects {size} fields")
        return self.fields


class Reader:
    def __init__(self, text):
        if not isinstance(text,str) or not text or not text.isascii() or len(text)>8*1024*1024:
            raise ValueError("expected a bounded ASCII activity transmission")
        lines = text.replace("\r\n","\n").split("\n")
        if lines[-1]=="":
            lines.pop()
        self.records=[]
        self.index=0
        for i,line in enumerate(lines,1):
            if not 3 <= len(line) <= 4096 or not line.endswith("/") or "/" in line[:-1]:
                raise ValueError(f"physical record {i} has invalid framing")
            if not all(32 <= ord(c) < 127 for c in line):
                raise ValueError(f"physical record {i} contains a control character")
            pieces=line[:-1].split(",")
            if not re.fullmatch(r"[0-9]{2}",pieces[0]):
                raise ValueError(f"physical record {i} has no record type")
            self.records.append(Record(i,pieces[0],tuple(pieces[1:])))

    def next_code(self):
        return self.records[self.index].code if self.index<len(self.records) else None

    def read(self, code):
        if self.next_code()!=code:
            found=self.next_code() or "end of file"
            raise ValueError(f"expected {code} at physical record {self.index+1}, received {found}")
        record=self.records[self.index]
        self.index+=1
        return record
