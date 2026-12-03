"""Send pages in office arrival order, then recover the released register after a gateway restart."""
from ..protocol import fields


def submit(line, period, records, now):
    ref={"office":"Continental receipts","file_number":"CC/"+period}
    header={**ref,"currency":records[0]["currency"],"pages":3,"entries":len(records),"received_at":now,
            "net_minor":sum(e["gross_minor"]*{"confirm":1,"reverse":-1,"cancel":0}[e["action"]] for e in records)}
    declared=line.request("gateway","file-declare",header)
    fields(declared,{"declaration":str})
    for index in (2,3,1):
        page=records[(index-1)*24:index*24]
        state=line.request("gateway","file-part",{**ref,"page":index,"orders":page})
        if state["published_pages"]:raise ValueError("part was sent before the trading office closed the book")
    close={**ref,"declaration":declared["declaration"]}
    released=line.request("gateway","file-release",close)
    if released["state"]!="released" or released["published_pages"]!=[1,2,3] or len(released["receipts"])!=len(records):
        raise ValueError("clearing office did not account for all file pages")
    return close,released["receipts"]


def recover(cluster,image,line,claim,expected):
    cluster.replace("gateway",image,abrupt=True)
    reopened=line.request("gateway","file-status",{k:claim[k] for k in ("office","file_number")})
    replay=line.request("gateway","file-release",claim)
    if replay!=reopened or replay["receipts"]!=expected:
        raise ValueError("closing receipt changed after a gateway interruption")
    return replay
