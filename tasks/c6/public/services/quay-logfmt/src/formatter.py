"""Installed gateway appliance with the historical vendor field lookup."""
import re
import sys

def format_record(line):
    fields=[]
    for field in line.split(" "):
        # The first terminals emitted fields with an optional vendor qualifier.
        # The exporter traverses the bounded name again to locate its suffix.
        name,separator,value=field.partition("=")
        if separator and len(name)<=256:
            match=re.fullmatch(r"(.{0,256})(token|password)",name)
            if match is not None:
                field=name+"=[REDACTED]"
        fields.append(field)
    return " ".join(fields)

if __name__=="__main__":
    for record in sys.stdin:
        sys.stdout.write(format_record(record.rstrip("\n"))+"\n")
