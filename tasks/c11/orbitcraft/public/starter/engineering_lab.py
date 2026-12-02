"""Public clean-room diagnostics for a dispatch and proposed flight operations.

Exposes event, traffic and inventory measures independently of the compiled
checker. No private operating archive is inferred by these routines.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from math import ceil, sqrt
from pathlib import Path
import json, os, subprocess, tempfile

@dataclass
class Scenario:
    horizon: int
    attendance: int
    incident: int
    fleet: list = field(default_factory=list)
    stations: list = field(default_factory=list)
    jobs: list = field(default_factory=list)
    arcs: list = field(default_factory=list)
    solar: list = field(default_factory=list)
    closures: list = field(default_factory=list)
    locked: list = field(default_factory=list)
    prior: list = field(default_factory=list)
    cloudy: list = field(default_factory=list)
    orders: list = field(default_factory=list)

    def vehicle(self,*row):self.fleet.append(row)
    def station(self,*row):self.stations.append(row)
    def request(self,*row):self.jobs.append(row)
    def opportunity(self,*row):self.arcs.append(row)
    def illumination(self,*row):self.solar.append(row)
    def closure(self,*row):self.closures.append(row)
    def commitment(self,*row):self.locked.append(row)
    def previous(self,*row):self.prior.append(row)
    def cancellation(self,*row):self.cloudy.append(row)
    def schedule(self,*row):self.orders.append(row)
    def tables(self):
        return (self.fleet,self.stations,self.jobs,self.arcs,self.solar,self.closures,self.locked,self.prior,self.cloudy)

    def serialize(self):
        header=("ORBIT2",self.horizon,self.attendance,self.incident,*map(len,self.tables()))
        rows=[header]
        for table in self.tables():rows.extend(table)
        return "".join(" ".join(map(str,row))+"\n" for row in rows)

    def proposed(self):
        return "PLAN2 "+str(len(self.orders))+"\n"+"".join(" ".join(map(str,row))+"\n" for row in self.orders)

def measure(m):
    """Diagnostics describe listed operations even when the proposal is later rejected."""
    used=Counter(); volume=Counter(); busy=Counter(); pointing=defaultdict(list); clients=set()
    station_contacts=defaultdict(list); incoming=Counter(); outgoing=Counter()
    earliest=None;latest=None;look_ids=[];fees=0;camera=Counter();link_heat=Counter()
    for row in m.orders:
        i,n,*lots=row;a=m.arcs[i];kind,s,d,t,end=a[:5];dt=end-t
        used[kind]+=1;busy[s]+=dt
        earliest=t if earliest is None else min(earliest,t)
        latest=end if latest is None else max(latest,end)
        pointing[s].append((t,end,a[5:8],i))
        if kind==0:
            look_ids.append(i);volume["captured"]+=a[12];clients.add(m.jobs[d][1]);camera[m.fleet[s][1]]+=1
        else:
            q=sum(lots[1::2]);outgoing[s]+=q;volume[("crosslink" if kind==1 else "landed")]+=q
            if kind==1:
                incoming[d]+=q;busy[d]+=dt;pointing[d].append((t,end,a[8:11],i));link_heat[s]+=dt
            else:
                site=m.stations[d];station_contacts[d].append((t,end,s))
                fees+=site[3]*((dt+59)//60+int(t>=28800))
    slews=0;idle=0
    for sat,events in pointing.items():
        last=(0,0,0);end=0
        for t,until,pose,i in sorted(events):
            angle=max(abs(x-y) for x,y in zip(pose,last));rate=m.fleet[sat][7]
            required=ceil(angle/rate+sqrt(angle/6000))+(4 if rate<8000 else 2) if angle else 0
            slews+=required;idle+=max(0,t-end-required);last=pose;end=until
    return dict(operations=len(m.orders),exposures=used[0],crosslinks=used[1],downlinks=used[2],
        changed_endpoints=len(pointing),used_sites=len(station_contacts),active_seconds=sum(busy.values()),
        earliest=earliest,latest=latest,captured_units=volume["captured"],crosslink_units=volume["crosslink"],
        landed_units=volume["landed"],transferred_units=sum(outgoing.values()),receiver_units=sum(incoming.values()),
        observed_accounts=len(clients),declared_fees=fees,pointing_seconds=slews,unbooked_seconds=idle,
        radar_exposures=camera[2],laser_seconds=sum(link_heat.values()),
        reservations=len(m.closures),previous_operations=len(m.prior),committed_operations=len(m.locked),
        cloudy_candidates=len(m.cloudy),opportunities=len(m.arcs),requests=len(m.jobs),vehicles=len(m.fleet))

def verify(m,checker=None):
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp);mission=root/"dispatch";plan=root/"proposal"
        mission.write_text(m.serialize());plan.write_text(m.proposed())
        target=checker or os.environ.get("ORBIT_PUBLIC_CHECKER","orbit-verify")
        proc=subprocess.run([target,mission,plan],capture_output=True,check=True)
        return json.loads(proc.stdout)
