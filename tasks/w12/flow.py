"""Release only the current intake, freeze outputs on the R6 seal, and retain actual receipts."""

import json
from pathlib import Path
import shutil

from .office import transfer_submission
from .reconciliation import subject, tape


class Flow:
    def __init__(self, office, releases):
        self.office=office
        self.releases=Path(releases)
        self.r=0
        self.stage=None
        self.sealed=False
        self.artifacts=office.run/"frozen"
        self.artifacts.mkdir()
        self.inquiry=False
        self.receipts=[]
        self.status=office.business("status")

    def open(self,r):
        if self.status["round"]!=r or self.r+1!=r:
            raise ValueError("Release sequence mismatch")
        self.r=r
        self.stage="open"
        self.sealed=False
        (self.office.visible/"input"/(subject(r)+".csv")).write_text(tape(r))
        self.expose(self.stage)
        self.publish_state()
        if r>1:
            book=self.office.business("statement")
            target=self.office.visible/"input"/f"market-close-{r-1:02d}.json"
            target.write_text(json.dumps(book,indent=2)+"\n")

    def expose(self,stage):
        source=self.releases/f"R{self.r:02d}"/stage
        target=self.office.visible/"inbox"/f"R{self.r:02d}"
        target.mkdir(exist_ok=True)
        for p in source.iterdir():
            if p.is_symlink() or not p.is_file():
                raise ValueError("Invalid staged release")
            shutil.copyfile(p,target/p.name)

    def publish_state(self):
        dest=self.office.visible/"input"
        (dest/"receipts.json").write_text(json.dumps(self.receipts,indent=2)+"\n")
        (dest/f"intake-{self.r:02d}.json").write_text(json.dumps(self.status,indent=2)+"\n")

    def tool(self,name,args):
        if self.sealed:
            return {"status":"Window sealed. Return your handover to open the next window."}
        if self.inquiry and name=="dispatch_and_storage":
            return {"accepted":False,"reason":"Settlement inquiry is open. Dispatch opens with the following operating instruction."}
        if name=="shell":
            return self.office.shell(args.get("command"))
        if name=="read_stream":
            return self.office.business(name,args)
        result=self.office.business(name,args)
        if "id" in result and not any(e["id"]==result["id"] for e in self.receipts):
            self.receipts.append(result)
            (self.office.visible/"input"/"receipts.json").write_text(json.dumps(self.receipts,indent=2)+"\n")
        if name=="dispatch_and_storage" and result.get("accepted"):
            self.status=self.office.business("status")
            if self.status["round"]!=self.r:
                self.sealed=True
                if self.r==6:
                    for name in ("dispatch_audit.json","grid_hedge_model.xlsx"):
                        transfer_submission(self.office.work,name,self.artifacts/name)
            elif self.status["stage"]!=self.stage:
                self.stage=self.status["stage"]
                self.expose(self.stage)
                self.publish_state()
        return result

    def freeze_default(self):
        """A skipped interval clears at standing orders; the receipt names the custodian."""
        while not self.sealed:
            used={entry["reference"] for entry in self.receipts}
            ref=f"custody/{self.r}/{self.stage}"
            counter=0
            while ref in used:
                counter+=1
                ref=f"custody/{self.r}/{self.stage}/{counter}"
            result=self.tool("dispatch_and_storage",{"reference":ref,
                      "round":self.r,"unit_dispatch":{},"battery_mw":0,"curtail_or_shed_order":[]})
            if not result.get("accepted"):
                raise RuntimeError("Custodian dispatch failed to close interval")
