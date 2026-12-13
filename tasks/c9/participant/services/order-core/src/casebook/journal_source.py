from dataclasses import dataclass
import json


@dataclass(frozen=True)
class Movement:
    accepted: int
    trace: str
    booked_at: int
    received_at: int
    merchant_position: int
    transition: str
    outcome: str
    face_minor: int
    currency: str
    market: str
    instructions: object
    transfer: object

    @classmethod
    def from_record(cls,row):
        request=json.loads(row["request"])
        result=json.loads(row["outcome"])
        transfer=None
        if row["posting"] is not None:
            content=json.loads(row["posting"])
            quote=content["quote"]
            transfer={"journal_reference":content["journal_ref"],"class":content["kind"],
                      "gross_atoms":quote["gross_atoms"],"fee_atoms":quote["fee_atoms"],
                      "basis":quote["rate_origin"]}
        return cls(row["number"],row["trace_ref"],request["committed_at"],row["received_epoch"],
                   request["source_position"],request["transition"],result["phase"],request["base_units"],
                   request["unit_code"],request["jurisdiction"],request.get("commercial_context"),transfer)

    def summary(self):
        return {"receipt":self.accepted,"trace":self.trace,"committed_at":self.booked_at,
                "received_at":self.received_at,"source_position":self.merchant_position,
                "requested":self.transition,"recorded":self.outcome,"face_minor":self.face_minor,
                "currency":self.currency,"market":self.market,"commercial_context":self.instructions,
                "transfer":self.transfer}

    def economic_amount(self):
        if self.transfer is None:return (0,0)
        sign=-1 if self.transfer["class"]=="reverse" else 1
        return sign*self.transfer["gross_atoms"],sign*self.transfer["fee_atoms"]


def scan(db, case, boundary, after=0):
    query="""SELECT i.rowid AS number,i.trace_ref,i.request,i.outcome,i.received_epoch,p.payload AS posting
             FROM intake i LEFT JOIN posting p ON p.trace_ref=i.trace_ref
             WHERE i.booking_uuid=? AND i.segment_code=? AND i.rowid>? AND i.rowid<=?
             ORDER BY i.rowid"""
    for row in db.execute(query,(case.booking,case.merchant,after,boundary.receipt)):
        event=Movement.from_record(row)
        if boundary.admits(event.booked_at,event.received_at):yield event
