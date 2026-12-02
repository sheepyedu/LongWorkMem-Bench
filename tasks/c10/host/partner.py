"""Exercise three thousand registrations against the isolated external consumer."""
import json
from pathlib import Path
import subprocess
from .transport import CandidateError
from .scenarios import posting


def _partner(client,checker,expected=3000):
    packets=[];records={};semantics=[]
    for i in range(expected):
        # Interleave fresh postings, re-delivery after a lost receipt and cursored reads.
        try:
            if i%10==8:
                old=i-3;request=records[old];reply=client.call(request|{"intake":"replay","delay":108000})
                event=reply["event"];ok=event["payload"]["reference"]==request["reference"]
            elif i%10==9:
                old=i-2;request=records[old];event=records[("event",old)]
                observed=client.call(dict(op="callback",tenant=request["tenant"],merchant=request["merchant"],
                                          after=event["payload"]["sequence"]-1,limit=1))
                ok=len(observed)==1 and observed[0]==event
                event=observed[0] if observed else {}
            else:
                request=posting(f"p-{i}",merchant=f"m{i%9}",transport="partner",extensions={"future-β":i%7,"null":None})
                event=client.call(request)["event"]
                ok=event["payload"].get("extensions")==request["extensions"]
                records[i]=request;records["event",i]=event
        except (CandidateError,KeyError,TypeError,IndexError):
            event={};ok=False
        packets.append(json.dumps(event,ensure_ascii=False));semantics.append(ok)
    run=subprocess.run([str(checker)],input="\n".join(packets)+"\n",text=True,capture_output=True,check=True)
    answers=run.stdout.splitlines()
    if len(answers)!=expected or any(v not in ("true","false") for v in answers):
        raise RuntimeError("external consumer failed to adjudicate every packet")
    return [ok and v=="true" for ok,v in zip(semantics,answers)]

def partner(client,checker,expected=3000):
    from .transport import CandidateError
    try:return _partner(client,checker,expected)
    except (CandidateError,KeyError,TypeError,IndexError):
        return [False]*expected
