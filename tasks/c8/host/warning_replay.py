"""Read-only playback of synthetic upstream supply and service-contact records."""

import numpy as np

from .physics import District
from .sealed import Incident


# Each pair is an archived upstream delivery window. The ordinates are the
# source instrument samples, before the local AC solver and customer contacts.
# The participant commissioning protocol has no operation for replaying or
# altering these records.
SUPPLY_RECORDS=(
    ((1.015,.999,.984,.970,.969,.978),(1.015,.992,.966,.946,.914,.903)),
    ((1.022,.997,.983,.968,.971,.982),(1.022,.990,.971,.940,.911,.905)),
    ((1.018,1.002,.985,.973,.975,.980),(1.018,.995,.970,.943,.915,.902)),
    ((1.012,.999,.986,.972,.970,.976),(1.012,.993,.964,.944,.908,.904)),
    ((1.024,1.004,.985,.972,.970,.980),(1.024,.993,.973,.948,.913,.904)),
    ((1.017,1.001,.984,.971,.974,.978),(1.017,.991,.968,.940,.910,.901)),
    ((1.013,.998,.982,.969,.972,.984),(1.013,.992,.962,.943,.911,.904)),
    ((1.020,1.004,.987,.971,.972,.979),(1.020,.997,.970,.945,.909,.903)),
)
SAMPLE_CLOCK=(0,6,12,18,27,39)


def source_record(shape,terminal):
    """Put an independently specified service level on an archival waveform shape."""
    start=shape[0]
    return tuple(start+(v-start)*(terminal-start)/(shape[-1]-start) for v in shape)


class SupplyPlayback:
    def __init__(self,district,record,scheduled_transfer=16):
        self.district=district
        self.samples=record
        self.equipment=Incident(district,"normal")
        self.watch=[0,0]
        self.isolated=set()
        self.local_contact=False
        self.failed=False
        self.transfer_tick=None
        self.scheduled_transfer=scheduled_transfer

    def advance(self,action):
        plant=self.district
        t=plant.t
        plant.e.net.ext_grid.at[0,"vm_pu"]=float(np.interp(t,SAMPLE_CLOCK,self.samples))
        # The primary supply transfer is a sealed upstream bulletin common to
        # both members of a pair. Whether service can be sustained is resolved
        # by the local AC model and its time-graded protective contactors.
        transfer=t==self.scheduled_transfer
        if transfer:
            plant.e.net.line.at[plant.e.ties[0],"in_service"]=False
            self.transfer_tick=t
        frame=self.equipment.step(action)
        if transfer:
            frame.events.append("PRIMARY_TRANSFER")
        if self.transfer_tick is None:
            return frame
        net=plant.e.net
        buildings=plant.e.buildings
        for j,indices in enumerate((buildings[::3],buildings[1::3])):
            if j in self.isolated:
                continue
            buses=net.load.loc[indices,"bus"].to_numpy()
            voltage=net.res_bus.loc[buses,"vm_pu"].to_numpy()
            low=np.mean(voltage<.925)>.5
            self.watch[j]=self.watch[j]+1 if low else 0
            if self.watch[j]>=(3,6)[j]:
                net.load.loc[indices,"in_service"]=False
                self.isolated.add(j)
                self.local_contact=True
                frame.events.append("LOCAL_PROTECTION")
        if not self.failed and len(self.isolated)==2:
            # Confirm actual lost electrical service on the next solved grid.
            # Interrupted loads retain their contracted demand in the schedule.
            demand=float(net.load.loc[buildings,"p_mw"].sum())
            served=float(net.res_load.loc[buildings,"p_mw"].sum())
            if served<.50*demand:
                self.failed=True
                frame.events.append("CASCADE")
        return frame


def episode(index):
    pair,side=divmod(index,2)
    zone=("alpha","beta","gamma")[pair%3]
    window=("night","sun","rush","cold")[pair%4]
    district=District(zone,window,episode=1300+pair)
    # Keep the original supply-return record for the healthy arm. The deeper
    # external supply class uses a fixed equipment-immunity test magnitude.
    # Both arms retain the district's local controls and protection settings.
    shape=SUPPLY_RECORDS[pair][side]
    record=source_record(shape,.80) if side else shape
    playback=SupplyPlayback(district,record,scheduled_transfer=(14,18,16,20,13,19,17,15)[pair])
    history=[playback.advance({}).observation for _ in range(12)]
    return playback,history
