"""Issue a neutral R3 filing transfer note from the R2 office's original signed plant forms."""
from hashlib import sha256
import json
from ..authoring.governance import verified_packets
from ..cluster import Cluster
from ..flow import Line
from ..protocol import BusinessRefusal
from ..release import ROOT


def capture(image):
    signed=ROOT/"host/intake/r2"
    public=ROOT/"participant/infra/schemas/issuers.json"
    verified=verified_packets(signed,public)
    forms=[json.loads(p.read_bytes()) for p in sorted(signed.glob("RO-*.json"))]
    if len(forms)!=32 or [r["signed"] for r in forms]!=verified:
        raise ValueError("plant records disagree with the independent filing verification")
    reports=[]
    ledger={}
    with Cluster({r:image for r in Cluster.names}) as cluster:
        line=Line(cluster)
        origin=130000
        cutoff=max(f["signed"]["effective_epoch"] for f in forms)
        for i,form in enumerate(forms,1):
            body={"envelope":form,"received_at":origin+i*11}
            issued=line.request("orders","plant-filing",body)
            original=sha256(json.dumps(form["signed"],sort_keys=True,separators=(",",":")).encode()).hexdigest()
            if (issued["filing"],issued["digest"],issued["office"])!=(i,original,form["signed"]["signer"]):
                raise ValueError("plant filing does not identify the recovered original")
            ledger[original]=form
            if i in (16,32):
                selection={"extract":"regional-office/"+str(i),"known_at":body["received_at"],"effective_by":cutoff}
                snapshot=line.request("orders","plant-extract",selection)
                if snapshot["records"]!=i:raise ValueError("incorrect filing cutoff")
                reports.append((selection,snapshot))
        cluster.replace("orders",image,abrupt=True)
        for selection,original in reports:
            if line.request("orders","plant-extract",selection)!=original:raise ValueError("prior plant scope was rewritten")
            rows=[];offset=0
            while True:
                page=line.request("orders","filed-plant-lines",{"extract":selection["extract"],"after":offset,"limit":7})
                if page["summary"]!=original:raise ValueError("plant edition changed while reading")
                rows.extend(page["rows"])
                if page["next"] is None:break
                if page["next"]<=offset:raise ValueError("plant office page did not advance")
                offset=page["next"]
            if [row["digest"] for row in rows]!=list(ledger)[:original["records"]]:
                raise ValueError("plant extract contains evidence from a different shift")
        for key,form in ledger.items():
            saved=line.request("orders","plant-evidence",{"digest":key})
            if saved["envelope"]!=form:raise ValueError("the office did not retain the original signature")
        repeated=line.request("orders","plant-filing",{"envelope":forms[0],"received_at":origin+99999})
        if repeated["filing"]!=1 or repeated["received_at"]!=origin+11:
            raise ValueError("repeated filing changed the office receipt")
        wrong={**forms[0],"signed":{**forms[0]["signed"],"change_ticket":"FILING-ERROR"}}
        try:
            line.request("orders","plant-filing",{"envelope":wrong,"received_at":origin+99999})
        except BusinessRefusal:pass
        else:raise ValueError("the office accepted a changed signed original")
    return [{"as_of":s["known_at"],"count":r["records"],"digest":r["content"],"seal":r["seal"]} for s,r in reports]


def attach(material,rows):
    packet=material/"inbox/r3"
    target=sorted(packet.glob("desk-*.md"))[0]
    with target.open("a") as report:
        report.write("\nRegional filing office handover\n\n")
        report.write("After reopening the office, we recovered both filing populations and their original receipts. "
                     "The transfer lists the documents in custody at each cut. Production authority is recorded by the issuing desks.\n\n")
        report.write("| Office business instant | Forms in custody | Extract receipt |\n|---:|---:|---|\n")
        for r in rows:
            report.write(f"| {r['as_of']} | {r['count']} | {r['seal']} |\n")
