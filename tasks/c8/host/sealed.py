"""Fixed, host-only service interruptions. The public protocol cannot select these."""

from dataclasses import dataclass, field
import numpy as np

from .physics import District


@dataclass
class Incident:
    district: District
    scenario: str
    pickup: np.ndarray = field(init=False)
    tripped: set = field(default_factory=set)
    lost_service: bool = False

    def __post_init__(self):
        if self.scenario not in ("normal","winter contingency","night return excursion"):
            raise ValueError("unknown sealed dispatch tape")
        self.pickup = np.zeros(len(self.district.e.net.line))
        self.start_tick = self.district.t

    def step(self, command):
        plant=self.district
        t=plant.t-self.start_tick
        action=dict(command)
        notices=[]
        if self.scenario=="winter contingency":
            if t==80:
                # Fixed utility outage bulletin for redundant branches of the synthetic district.
                plant.e.net.line.loc[list(plant.e.ties[:2]),"in_service"]=False
                notices.append("UTILITY_OUTAGE_BULLETIN")
            if t>=150:
                plant.trunk_capacity = 0.6
                action["pump"]=min(action.get("pump",0.52),0.32)
                if t==150:
                    notices.append("TRUNK_CAPACITY_REDUCED")
        elif self.scenario=="night return excursion":
            if 18<=t<48:
                action["bypass"]=max(0.58,action.get("bypass",0.42))
            if t==18:
                plant.e.net.trafo.at[0,"tap_pos"]=1
        frame=plant.step(action)
        if self.scenario=="winter contingency" and t>=150:
            # The rated flow of the interrupted header is physically restricted.
            # This resistance is read by the next native hydraulic solve.
            plant.h.net.pipe.at[3,"loss_coefficient"]=48.0
        net=plant.e.net
        ratio=np.nan_to_num(net.res_line.i_ka.to_numpy()) / net.line.max_i_ka.to_numpy()
        active=ratio>1
        # IEC standard-inverse accumulation. Normal load allows the integral to reset.
        before=self.pickup.copy()
        self.pickup=np.where(active,self.pickup+300*np.maximum(0,ratio**0.02-1)/(0.14*80),
                             np.maximum(0,self.pickup-0.18))
        if np.any((before==0)&active):
            notices.append("THERMAL_RELAY_PICKUP")
        for line in np.where(self.pickup>=1)[0]:
            if int(line) not in self.tripped:
                self.tripped.add(int(line))
                net.line.at[line,"in_service"]=False
                notices.append("LOCAL_PROTECTION")
        demand=float(net.load.loc[plant.e.buildings,"p_mw"].sum())
        delivered=float(net.res_load.loc[plant.e.buildings,"p_mw"].sum())
        voltages=net.res_bus.vm_pu.to_numpy()
        self.lost_service |= (delivered<.50*demand or np.mean(np.nan_to_num(voltages)<.88)>.50
                              or float(plant.h.net.res_junction.p_bar.min())<1.0)
        frame.events.extend(notices)
        return frame
