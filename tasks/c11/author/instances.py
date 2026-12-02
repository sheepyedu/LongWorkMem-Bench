"""Deterministic civil Earth-observation contact plans. The public wire contains
opportunities and nominal platform specifications, never a distribution label."""
from dataclasses import dataclass, replace
import math
from pathlib import Path
import random


@dataclass(frozen=True)
class Mission:
    horizon: int
    sites: int
    fleet: tuple
    jobs: tuple
    windows: tuple
    locked: tuple = ()
    cancelled: tuple = ()

    def write(self, path):
        header = ("ORBIT1", self.horizon, self.sites, len(self.fleet), len(self.jobs),
                  len(self.windows), len(self.locked), len(self.cancelled))
        with Path(path).open("w") as f:
            for row in (header, *self.fleet, *self.jobs, *self.windows, self.locked, self.cancelled):
                print(*row, file=f)


# Density, storage pressure, stereo fraction, observing opportunities per request.
PROFILES = {
    "A": (0.83, 0.28, 0.07, 6),
    "B": (0.12, 0.87, 0.09, 5),
    "C": (0.64, 0.54, 0.57, 7),
    "D": (0.48, 0.49, 0.26, 6),
}


def generate(seed, family, satellites=60, requests=1500, sites=18, horizon=43200):
    if not (2 <= satellites <= 120 and 1 <= requests <= 4000 and 1 <= sites <= 18 and 600 <= horizon <= 43200):
        raise ValueError("instance outside the published domain")
    rng = random.Random(seed)
    if family in PROFILES:
        density, pressure, stereo, visits = PROFILES[family]
    elif family in ("E","F"):
        left, right = rng.sample(list(PROFILES.values()), 2)
        mix = rng.uniform(.28,.72)
        density,pressure,stereo,visits = [a*mix+b*(1-mix) for a,b in zip(left,right)]
        visits=round(visits)
    else:
        raise ValueError("unknown development family")
    fleet = []
    for s in range(satellites):
        period = rng.randrange(5200,6010)
        cap = rng.randrange(14800,20700)
        fleet.append((cap,cap*9//10,cap//5,rng.randrange(55,110),4,1,rng.randrange(period),
                      period,round(period*(.29+.12*pressure)),rng.randrange(1600,2600),
                      rng.randrange(25,80) if stereo>.3 else rng.randrange(8,38)))
    centres = [(rng.randrange(satellites),rng.randrange(100,horizon-100),
                rng.randrange(-30000,30001),rng.randrange(-22000,22001)) for _ in range(max(5,satellites//4))]
    windows, jobs = [], []
    for j in range(requests):
        plane, centre, roll, pitch = rng.choice(centres)
        if rng.random() > density:
            plane,centre=rng.randrange(satellites),rng.randrange(50,horizon-80)
        first = min(horizon-70,max(22,centre+rng.randrange(-90,91)))
        duration = rng.randrange(7,25)
        size=rng.randrange(2,9); looks=1+(rng.random()<stereo)
        priority=round(12+min(700,14*rng.paretovariate(1.5)))
        service_span=round(6200-3000*density-1600*pressure)
        jobs.append((priority,size,min(horizon,first+rng.randrange(200,min(service_span,horizon))),looks))
        seen=set()
        for n in range(visits):
            sat=(plane+(n if n<2 else rng.randrange(-5,6)))%satellites
            delay=rng.randrange(-20,60) if n<2 else rng.randrange(30,min(round(3200-1800*density),horizon-20))
            start=max(20,min(horizon-duration-1,first+delay))
            if (sat,start) in seen:continue
            seen.add((sat,start))
            windows.append(("I",sat,j,start,start+duration,roll+rng.randrange(-2000,2001),
                            pitch+rng.randrange(-2500,2501),rng.randrange(9,25),size))
    for s in range(satellites):
        # Some orbital planes have few direct contacts; adjacent crosslinks carry bursts.
        direct_gap=round((450+950*pressure)*(2.8 if pressure>.65 and s%4 else 1))
        for k,start in enumerate(range(rng.randrange(60,min(horizon-20,direct_gap)),horizon-55,direct_gap)):
            if pressure>.65 and s%5 not in (0,1) and k%6!=0:continue
            ground=(s+3*k)%sites
            windows.append(("G",s,ground,start,start+rng.randrange(15,46),0,0,19,rng.randrange(14,50)))
        link_gap=round(800-470*pressure)
        for k,start in enumerate(range(rng.randrange(40,link_gap),horizon-32,link_gap)):
            receiver=(s+(-1 if pressure>.65 or k%2 else 1))%satellites
            windows.append(("X",s,receiver,start,start+rng.randrange(8,30),0,0,15,rng.randrange(8,27)))
    rng.shuffle(windows)
    return Mission(horizon,sites,tuple(fleet),tuple(jobs),tuple(windows))


def disrupted(mission, seed, accepted, prefix_time):
    """Already dispatched operations are immutable. Only future imaging can be clouded."""
    rng=random.Random(seed)
    locked=tuple(sorted(i for i in accepted if mission.windows[i][3]<prefix_time))
    available=[i for i,w in enumerate(mission.windows) if w[0]=="I" and w[3]>=prefix_time]
    clouds=tuple(sorted(rng.sample(available,len(available)//5)))
    return replace(mission,locked=locked,cancelled=clouds)


def relaxation(mission):
    """A separable observation LP relaxation: each request earns at most its weight;
    impossible or unmatched stereo requests have a zero variable upper bound."""
    options=[[] for _ in mission.jobs]
    cancelled=set(mission.cancelled)
    for i,(kind,s,j,t,end,*_) in enumerate(mission.windows):
        if kind=="I" and i not in cancelled and end<=mission.jobs[j][2]:options[j].append((t,s))
    upper=0
    for options_j,(value,_,_,looks) in zip(options,mission.jobs):
        possible=bool(options_j)
        if looks==2:
            possible=any(abs(t-u)<=90 and s!=v for l,(t,s) in enumerate(options_j) for u,v in options_j[:l])
        if possible:upper+=value
    return upper


def revised_shift(mission, seed, accepted, now, new_count):
    """Publish an amended shift with stable IDs, added requests, immutable history."""
    if len(mission.jobs)+new_count>4000:raise ValueError("too many requests")
    if not 0<now<mission.horizon-150:raise ValueError("invalid amendment time")
    updated=disrupted(mission,seed,accepted,now)
    locks=set(updated.locked)
    past={i for i,w in enumerate(mission.windows) if w[3]<now and i not in locks}
    rng=random.Random(seed+97)
    jobs=list(mission.jobs); windows=list(mission.windows); ns=len(mission.fleet)
    for _ in range(new_count):
        j=len(jobs); first=rng.randrange(now+5,mission.horizon-100)
        size=rng.randrange(3,9);anchor=rng.randrange(ns)
        jobs.append((rng.randrange(65,175),size,min(mission.horizon,first+2200),1))
        for k in range(4):
            start=min(mission.horizon-30,first+rng.randrange(0,90+k*75))
            windows.append(("I",(anchor+k)%ns,j,start,start+15,1000*k,-4000,15,size))
    return replace(updated, jobs=tuple(jobs), windows=tuple(windows),
                   cancelled=tuple(sorted(set(updated.cancelled)|past)))
