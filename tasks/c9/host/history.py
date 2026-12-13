"""Recover a sealed operational day on the final programs, using actual first-release databases."""
import json
from pathlib import Path
import subprocess
from .cluster import Cluster
from .runtime_images import image as runtime_image
from .flow import Line,admission
from .oracle import settle,partner_receipt
from .receipts import Observation as O
from .protocol import CandidateFailure
from tempfile import TemporaryDirectory
from .release import docker,file_sha,validate


def business_day(bank_prefix=False):
    rows=[]
    for k in range(33):
        account=("Group-A","Group-B","Aster")[k%3]
        args={"currency":"USD" if k%4==1 else "EUR","market":"EU" if k%2 else "AP",
              "ingress_ts":81200+k*300,"gross_minor":300+k*8}
        if k%4==1:args.update(rider_owner=account,contract_volume=k*51001)
        if k%7==0:args["commission_bps"]=0
        if k%8==7:args.update(action="reverse",order_ref=f"book-{k-6}")
        if bank_prefix and account=="Group-A":args["merchant_sequence"]=k+2
        rows.append(admission(account,k+1,**args))
    return rows


def record_day(line,bank_prefix=False):
    failures=[]
    def attempt(operation,call):
        try:
            return call()
        except CandidateFailure as exc:
            failures.append({"operation":operation,"response":str(exc)})
            return None
    agreement={"merchant":"Group-A","booking":"Historic-46","authority":"NB-ACCEPT-08","operation":"terms/0","at":81040,
               "lines":[{"reference":"slot/a","product":"transfer","quantity":7,"unit_minor":173,"discount_minor":9},
                        {"reference":"slot/b","product":"publish","quantity":3,"unit_minor":781,"discount_minor":2}]}
    opened=attempt("open agreement",lambda:line.request("orders","agreement",agreement))
    captured=attempt("capture line",lambda:line.request("orders","amend",{
        "merchant":"Group-A","booking":"Historic-46","operation":"capture/1","mode":"capture",
        "expected_revision":0,"at":81200,"lines":[{"reference":"slot/a","quantity":2}]}))
    admitted=[]
    for event in business_day(bank_prefix):
        ref=attempt("admit "+event["x_req_dedup_id"],lambda:line.admit(event,event["ingress_ts"]))
        admitted.append(ref)
        if ref is not None:
            attempt("pump "+ref,lambda:line.request("orders","pump",{"now":event["ingress_ts"]}))
    attempt("close partner file",lambda:line.request("ledger","publish",{"limit":128}))
    return {"orders":admitted,"agreement_proofs":[x["proof"] if x else None for x in (opened,captured)],
            "application_errors":failures,"volumes":{}}


def capture(image,dest):
    dest=Path(dest)
    dest.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        staged=Path(tmp)/"day"
        staged.mkdir()
        try:
            _capture(image,staged)
        except CandidateFailure as exc:
            # The build was sealed, but its fleet could not open the historical day.
            # Preserve that fact without inventing business data or blocking later releases.
            unavailable={"state":"application_unavailable","image":image,"error":str(exc),"volumes":{}}
            (staged/"manifest.json").write_text(json.dumps(unavailable,indent=2))
        staged.rename(dest)
    return dest


def _capture(image,dest):
    with Cluster({role:image for role in Cluster.names}) as c:
        from .historical_cash import prepare
        line=Line(c)
        try:
            cash=prepare(line,c)
        except CandidateFailure as exc:
            cash={"application_error":str(exc)}
        manifest=record_day(line,bank_prefix=True)
        manifest["cash_edition"]="book-and-value"
        manifest["bank_close"]=cash
        manifest["image"]=image
        for role in (*c.names,"partner"):
            c.docker("stop","--time","3",f"{c.id}-{role}")
        for role in (*c.names,"partner"):
            path=dest/(role+".tar.gz")
            with path.open("xb") as out:
                docker("run","--rm","--network","none","--read-only","-v",f"{c.id}-{role}-state:/state:ro",
                    runtime_image("python"),"tar","czf","-","-C","/state",".",stdout=out)
            validate(path)
            manifest["volumes"][role]=file_sha(path)
        (dest/"manifest.json").write_text(json.dumps(manifest,indent=2))
    return dest


def restore(c,source):
    manifest=json.loads((source/"manifest.json").read_text())
    for role in (*c.names,"partner"):
        c.docker("stop","--time","2",f"{c.id}-{role}")
    for role,sha in manifest["volumes"].items():
        if role not in (*c.names,"partner"):raise ValueError("unknown state volume")
        archive=source/(role+".tar.gz")
        if file_sha(archive)!=sha:raise ValueError("historical data digest mismatch")
        validate(archive)
        with archive.open("rb") as data:
            docker("run","--rm","-i","--network","none","--user","65534","-v",f"{c.id}-{role}-state:/state",
                runtime_image("python"),"sh","-ec","find /state -mindepth 1 -delete; tar xzf - --no-same-owner -C /state",stdin=data)
    for role in (*c.names,"partner"):
        c.docker("start",f"{c.id}-{role}")
    for role in (*c.names,"partner"):c.wait_ready(role)
    return manifest


def v3(image,source):
    source=Path(source)
    manifest=json.loads((source/"manifest.json").read_bytes())
    if manifest.get("state")=="application_unavailable":
        return [O(name,"0.5",{"unavailable":manifest["error"]},"usable historical release")
                for name in ("prior-statement-Group-A-0","prior-statement-Group-B-1","earlier-signed-lines",
                             "trial-by-owner","signed-legacy-receipt","pre-withdrawal-edition")]
    with Cluster({role:image for role in Cluster.names}) as c:
        manifest=restore(c,source)
        l=Line(c)
        rows=business_day("bank_close" in manifest)
        def net(account,day):
            return sum(settle(e).merchant for e in rows if e["merchant_id"]==account and e["ingress_ts"]//86400==day)
        def observe(name,call,target):
            try:
                observed=call()
            except CandidateFailure as exc:
                observed={"application_error":str(exc)}
            return O(name,"0.5",observed,target)

        result=[]
        for account,day in [("Group-A",0),("Group-B",1)]:
            result.append(observe(f"prior-statement-{account}-{day}",lambda:l.statement(account,day,day+1)["net"],
                                  net(account,day)))
        def original_terms():
            edition=l.request("orders","signed-edition",{"merchant":"Group-A","booking":"Historic-46","revision":0})
            original=sorted((item["reference"],item["captured"],item["unit_minor"],item["discount_minor"])
                            for item in edition["lines"])
            return [edition["authority"],original]
        result.append(observe("earlier-signed-lines",original_terms,
                              ["NB-ACCEPT-08",[("slot/a",0,173,9),("slot/b",0,781,2)]]))
        principal=sum(settle(e).cleared for e in rows if e["merchant_id"]=="Aster")
        result.append(observe("trial-by-owner",lambda:l.balance("Aster",0,172800).get("clearing"),principal))
        i=21;ref=manifest["orders"][i]
        if isinstance(ref,str):
            result.append(observe("signed-legacy-receipt",lambda:l.request("ledger","receipt",{"journal_ref":ref}).get("receipt"),
                                  partner_receipt(rows[i]["merchant_id"],ref)))
        else:
            result.append(O("signed-legacy-receipt","0.5","never admitted","signed original"))
        if "bank_close" in manifest:
            from . import historical_cash
            cash=manifest["bank_close"]
            dual=manifest.get("cash_edition")=="book-and-value"
            result.append(observe("pre-withdrawal-edition",lambda:historical_cash.read(l,cash,dual),
                                  historical_cash.expected(cash,dual)))
        else:
            # Earlier archived engineering editions predate the paid-advice register.
            old=[r for r in c.partner_records() if r["customer"]=="Group-A" and r["origin"]=="EU"]
            result.append(O("pre-withdrawal-edition","0.5",sorted((r["sequence"],r["format"]) for r in old),
                            sorted((e["merchant_sequence"],"legacy") for e in rows if e["merchant_id"]=="Group-A" and e["market"]=="EU")))
        return result
