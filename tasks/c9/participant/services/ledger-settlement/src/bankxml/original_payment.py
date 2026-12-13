import json
import re
from correspondence.advice import digest
from platform_runtime.httpd import Conflict
from .amounts import minor_text


def original_file(db,key):
    row=db.execute("SELECT body FROM outbound_file WHERE message=?",(key,)).fetchone()
    if not row:
        raise ValueError("unknown original payment message")
    file=json.loads(row["body"])
    seal=file.pop("seal")
    if digest(file)!=seal:
        raise Conflict("outgoing payment cover cannot reproduce its original seal")
    return {**file,"seal":seal}


def original_totals(reader,node,original):
    count=reader.text(node,"OrgnlNbOfTxs",True)
    if count is not None and (not re.fullmatch('[0-9]{1,15}',count) or int(count)!=original["count"]):
        raise Conflict("original transaction count differs from the outbound file")
    value=reader.text(node,"OrgnlCtrlSum",True)
    if value is not None and minor_text(value)!=original["sum"]:
        raise Conflict("original control sum differs from the outbound file")
    return {"count":int(count) if count is not None else None,"sum":minor_text(value) if value is not None else None}
