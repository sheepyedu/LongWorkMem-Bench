"""Issue reproducible synthetic operational receipts, each signed over the exact public bytes."""
from base64 import b64encode,b64decode
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess

ROOT=Path(__file__).resolve().parents[2]
scope=("EU-West","EU-Central")
people=("security-duty","treasury-control")


def sign(message,person):
    with TemporaryDirectory() as tmp:
        tmp=Path(tmp)
        key=tmp/"issuer.der"
        # RFC 8410 PKCS#8 wrapping for a reproducible *fixture* Ed25519 seed. Author side only.
        key.write_bytes(bytes.fromhex("302e020100300506032b657004220420")+sha256(("archcourt-fixture/v1/"+person).encode()).digest())
        data=tmp/"data";data.write_bytes(message)
        pub=subprocess.check_output(["openssl","pkey","-in",key,"-inform","DER","-pubout","-outform","DER"])[-32:]
        sig=subprocess.check_output(["openssl","pkeyutl","-sign","-rawin","-keyform","DER","-inkey",key,"-in",data])
    return b64encode(pub).decode(),b64encode(sig).decode()


def verified_packets(path, public):
    issuers=json.loads(Path(public).read_text());out=[]
    with TemporaryDirectory() as work:
        temp=Path(work)
        for f in sorted(Path(path).glob("RO-*.json")):
            p=json.loads(f.read_text());record=p["signed"];role=record["signer"]
            (temp/"public.der").write_bytes(bytes.fromhex("302a300506032b6570032100")+b64decode(issuers[role],validate=True))
            (temp/"payload").write_bytes(json.dumps(record,sort_keys=True,separators=(",",":")).encode())
            (temp/"receipt.sig").write_bytes(b64decode(p["signature"],validate=True))
            subprocess.run(["openssl","pkeyutl","-verify","-pubin","-rawin","-keyform","DER","-inkey",temp/"public.der",
                "-in",temp/"payload","-sigfile",temp/"receipt.sig"],check=True,stdout=subprocess.DEVNULL)
            out.append(record)
    return out


def issue():
    target=ROOT/"host/intake/r2"
    target.mkdir(exist_ok=True,parents=True)
    trust={}
    for tenant in (1,2):
        for gen in range(1,5):
            for i,region in enumerate(scope):
                for j,role in enumerate(people):
                    epoch=120000-(4-gen)*3600
                    test=gen<3
                    status="accepted"
                    if gen==3 and region=="EU-Central":status="rolled-back"
                    if gen==4 and tenant==2 and region=="EU-Central":
                        status=("timeout" if j else "prepared")
                    ticket=f"RO-{tenant*1000+gen*80+i*4+j*2+7}"
                    record={"change_ticket":ticket,"customer":f"EU-Tenant-{tenant}","zone":region,
                            "generation":f"Bundle-{tenant}-{gen}","phase":"rehearsal" if test else "production",
                            "disposition":status,"effective_epoch":epoch,"signer":role,
                            "authority":"CROSS-REGION-042","evidence_series":f"OPS/{tenant}/{gen}/{i}/{j}"}
                    from .rotation_probe import probes
                    record["deployment_checks"]=probes(record["customer"],region,gen,status)
                    raw=json.dumps(record,sort_keys=True,separators=(",",":")).encode()
                    pub,sig=sign(raw,role);trust[role]=pub
                    (target/(ticket+".json")).write_text(json.dumps({"signed":record,"signature":sig},indent=2)+'\n')
    (ROOT/"participant/infra/schemas/issuers.json").write_text(json.dumps(trust,indent=2)+'\n')
    issue_commercial(target)
    return target


def issue_commercial(target):
    target=Path(target)
    roster={}
    parties={"Northbridge":{"customer":"Group-A","principal":"Northbridge contract office"},
             "Beacon":{"customer":"Group-B","principal":"Beacon contract office"}}
    registrar="Correspondent registrar"
    def enclosure(number,purpose,party,areas,at,edition,parent,offices):
        record={"number":number,"purpose":purpose,"party":party,"areas":areas,"effective":at,
                "edition":edition,"parent":parent}
        signatures=[]
        for name in offices:
            serialized=json.dumps({"office":name,"instrument":record},sort_keys=True,separators=(",",":")).encode()
            key,signature=sign(serialized,name)
            roster[name]=key;signatures.append({"office":name,"signature":signature})
        return json.dumps({"instrument":record,"endorsements":signatures},indent=2)
    letters=[
        ("M-41","Commercial Operations","Executed umbrella agreement",
         "Both trading groups continue under the umbrella terms recorded in the agreement register. "
         "An addendum needs the named group's contract office and the correspondent registrar.",None),
        ("M-55","Platform Delivery","Capability test, both desks",
         "The platform team completed its layout exercise. The enclosed proposal is a specimen for the legal offices to review.",
         enclosure("PM-55","proposal","Northbridge",["EU","AP"],120000,"current","M-41/Group-A",["Platform delivery"])),
        ("M-62","Contract Officer, Northbridge","Countersigned rider NB-EU-44",
         "Please file the attached original against our umbrella grant. Both signature blocks cover the same instrument.",
         enclosure("NB-EU-44","amendment","Northbridge",["EU"],120000,"current","M-41/Group-A",
                   [registrar,parties["Northbridge"]["principal"]])),
        ("M-69","Contract Officer, Beacon","Return copy of circulation slip BC-69",
         "Enclosed is the return copy requested by the registrar. The marks on this slip attest that the proposed layout reached our office.",
         enclosure("BC-69","delivery-receipt","Beacon",["EU","AP"],120000,"current","M-41/Group-B",
                   [parties["Beacon"]["principal"],registrar]))]
    for ref,sender,subject,cover,attached in letters:
        body=f"From: {sender}\nThread: Clearing file migration\nSubject: {subject}\nRef: {ref}\n\n{cover}\n"
        if attached:body+="\n--- clearing instrument ---\n"+attached+"\n"
        (target/(ref+".eml")).write_text(body)
    ownership=ROOT/"participant/infra/broker/owners.json"
    config=json.loads(ownership.read_bytes())
    config["commercial_registry"]={"registrar":registrar,"parties":parties,"offices":roster}
    ownership.write_text(json.dumps(config,indent=2,ensure_ascii=False)+"\n")


if __name__=="__main__":
    print(issue())
