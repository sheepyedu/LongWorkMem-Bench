from datetime import datetime, timezone
from correspondence.advice import label


VERSIONS={"urn:iso:std:iso:20022:tech:xsd:pain.002.001.03":"03"}


STATES={"ACTC","ACCP","PDNG","ACSP","ACSC","RJCT"}


FINAL={"ACSC","RJCT"}


def message_id(value,field):
    value=label(value,field)
    if len(value)>35:
        raise ValueError(field+" exceeds the bank's identifier width")
    return value


def instant(value):
    if not isinstance(value,str) or 'T' not in value:
        raise ValueError("status report requires a bank timestamp")
    parsed=datetime.fromisoformat(value.replace("Z","+00:00"))
    if parsed.utcoffset() is None:
        raise ValueError("the receiving office requires an offset on bank reports")
    try:
        return parsed.astimezone(timezone.utc).isoformat(timespec="microseconds")
    except OverflowError as error:
        raise ValueError("bank time outside supported UTC dates") from error


def disposition(reader,node,path,*,aggregate):
    value=reader.text(node,path,True)
    if value is None:
        return None
    if value not in STATES and not (aggregate and value=="PART"):
        raise ValueError("unrecognized status at "+path)
    return value


def reasons(reader,node):
    output=[]
    for reason in reader.all(node,"StsRsnInf"):
        code=reader.choice(reason,("Rsn/Cd","Rsn/Prtry"))
        prose=[]
        for note in reader.all(reason,"AddtlInf"):
            if len(note) or not note.text or not note.text.strip():
                raise ValueError("empty additional bank explanation")
            prose.append(note.text.strip())
        output.append({"reason":code,"information":prose})
    return output
