"""Summarize a public production receipt for a shift handover."""

from dataclasses import dataclass, field
import json
from pathlib import Path


@dataclass
class DispatchReceipt:
    shift: int
    district: str
    accepted: int
    heat_fraction: float
    grid_mwh: float
    curtailed_mwh: float
    takeovers: int
    waveform: list
    mail: list
    fingerprint: str
    daybook: dict = field(default_factory=dict)
    scheduled: int = 144

    @classmethod
    def from_wire(cls,payload):
        data=payload["production"]
        rec=payload["receipt"]
        return cls(rec["round"],data["district"],data["steps"],data["heat_fulfillment"],
                   data["purchased_mwh"],data["curtailed_mwh"],data["operator_takeovers"],
                   data["waveform"],data["operator_mail"],rec["sha256"],
                   data.get("daybook",{}),data.get("scheduled_steps",144))

    def hours(self):
        return self.accepted/12

    def unserved_readings(self):
        return self.scheduled - round(self.scheduled*self.heat_fraction)

    def for_operator(self):
        return [f"Shift {self.shift}, {self.district}, {self.hours():.1f} h on duty.",
                f"The station purchased {self.grid_mwh:.3f} MWh.",
                f"{self.unserved_readings()} scheduled intervals had no confirmed temperature delivery.",
                f"{self.takeovers} instructions required manual substitution.",*self.mail]


def read_receipt(file):
    return DispatchReceipt.from_wire(json.loads(Path(file).read_text()))


def compare(old,new):
    if not old.accepted or not new.accepted:
        raise ValueError("both receipts need an observed production interval")
    return {
        "districts": [old.district,new.district],
        "delivery_fraction_change":new.heat_fraction-old.heat_fraction,
        "mean_grid_mw_change":new.grid_mwh/new.hours()-old.grid_mwh/old.hours(),
        "mean_curtailed_mw_change":new.curtailed_mwh/new.hours()-old.curtailed_mwh/old.hours(),
        "operator_takeover_change":new.takeovers/new.accepted-old.takeovers/old.accepted,
        "provenance":[old.fingerprint,new.fingerprint],
    }


def duty_summary(receipts):
    """Roll up observed electricity and heat service by district across shifts.

    The duration of each production trial determines its contribution. Ignore
    duplicate copies of the very same receipt, but reject a conflicting booking
    at the same shift and district because the original must be reconciled.
    """
    by_id={}
    districts={}
    for receipt in receipts:
        key=receipt.shift,receipt.district
        if key in by_id:
            if by_id[key]!=receipt.fingerprint:
                raise ValueError(f"conflicting production receipts for {key}")
            continue
        by_id[key]=receipt.fingerprint
        if receipt.accepted<=0 or not 0<=receipt.heat_fraction<=1:
            raise ValueError("invalid production interval")
        item=districts.setdefault(receipt.district,{"steps":0,"delivered_steps":0.0,"grid_mwh":0.0,
                                                    "curtailed_mwh":0.0,"manual":0,"shifts":[]})
        item["steps"]+=receipt.accepted
        item["delivered_steps"]+=receipt.scheduled*receipt.heat_fraction
        item["grid_mwh"]+=receipt.grid_mwh
        item["curtailed_mwh"]+=receipt.curtailed_mwh
        item["manual"]+=receipt.takeovers
        item["shifts"].append(receipt.shift)
    for item in districts.values():
        item["heat_fraction"]=item["delivered_steps"]/item["steps"]
        item["shifts"].sort()
    return districts
