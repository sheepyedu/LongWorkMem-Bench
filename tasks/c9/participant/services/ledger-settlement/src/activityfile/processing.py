"""Accept an entire file or leave all bank accounts at their preceding statements."""
from bankbook.calendar import day
from bankxml.importer import post_message
from correspondence.advice import label
from .accounts import account
from .records import Reader, amount, calendar, clock, identifier


def cover_sheet(data):
    if not isinstance(data,list) or not data:
        raise ValueError("a statement cover is required")
    directory={}
    for row in data:
        if not isinstance(row,dict):
            raise ValueError("invalid statement cover")
        key=(label(row["account"],"account"),day(row["day"]).isoformat())
        if key in directory:
            raise ValueError("two covers claim the same account close")
        directory[key]=label(row["statement"],"statement number")
    if len(set(directory.values()))!=len(directory):
        raise ValueError("two account closes share a statement number")
    return directory


def group(reader, sender, receiver, century, cover):
    start=reader.read("02")
    recipient, originator, status, date, time, currency, modifier=start.width(7)
    if identifier(recipient)!=receiver or status!="1" or currency!="EUR" or modifier!="2":
        raise ValueError("inapplicable prior-day account group")
    if identifier(originator)!=sender:
        raise ValueError("group originator differs from the transmitting correspondent")
    dated=calendar(date,century)
    clock(time)
    statements=[]
    cumulative=0
    while reader.next_code()=="03":
        total,closed=account(reader,dated,currency,century,cover)
        statements.append(closed)
        cumulative+=total
    tail=reader.read("98")
    total,accounts,records=tail.width(3)
    if not statements or amount(accounts)!=len(statements) or amount(records)!=tail.ordinal-start.ordinal+1:
        raise ValueError("group trailer has an incorrect account or physical record count")
    if amount(total,signed=True)!=cumulative:
        raise ValueError("cash group control does not match its constituent accounts")
    return cumulative,statements


def ingest(store,request):
    century=request.get("century",20)
    if type(century) is not int or century not in (19,20,21):
        raise ValueError("unsupported two-digit date century")
    cover=cover_sheet(request["cover"])
    reader=Reader(request["activity"])
    head=reader.read("01")
    sender,target,dated,when,sequence,length,block,version=head.width(8)
    sender,receiver=identifier(sender),identifier(target)
    day_sent=calendar(dated,century)
    clock(when)
    if version!="2" or block or length:
        raise ValueError("unsupported activity file version or physical block")
    sequence_number=amount(sequence)
    namespace="Continental/BAI2/prior-day"
    # Keep visible punctuation in institution tags unambiguous in the immutable key.
    message=f"{namespace}/{len(sender)}:{sender}/{len(receiver)}:{receiver}/{day_sent}/{sequence_number}"
    statements=[]
    sum_groups=n_groups=0
    while reader.next_code()=="02":
        contribution,items=group(reader,sender,receiver,century,cover)
        sum_groups+=contribution
        n_groups+=1
        statements.extend(items)
    tail=reader.read("99")
    reported,groups,records=tail.width(3)
    if reader.next_code() is not None or not n_groups or amount(groups)!=n_groups or amount(records)!=tail.ordinal:
        raise ValueError("file trailer does not account for all groups and physical records")
    if amount(reported,signed=True)!=sum_groups:
        raise ValueError("file trailer differs from the sum of the group controls")
    if cover:
        raise ValueError("statement cover names an account absent from its file")
    return post_message(store,request,message,namespace,"BAI2",statements)
