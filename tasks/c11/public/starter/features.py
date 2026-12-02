"""Nominal, inference-time descriptors available without a hidden cohort label."""
from collections import Counter,defaultdict
from statistics import mean

def summarize(m):
    hits=Counter(a[2] for a in m.arcs if a[0]==0)
    targets=Counter(j[0] for j in m.jobs)
    lasers=[a for a in m.arcs if a[0]==1];contacts=[a for a in m.arcs if a[0]==2]
    ground=Counter((a[2],a[3]//60) for a in contacts)
    dark=total=0;events=defaultdict(list)
    for sat,t,k in m.solar:events[sat].append((t,k))
    for ev in events.values():
        for (a,k),b in zip(ev,[j[0] for j in ev[1:]]+[m.horizon]):
            total+=b-a;dark+=(b-a)*(k==0)
    client_net=Counter(j[7] for j in m.jobs)
    station_slots=Counter();all_dishes=sum(s[2] for s in m.stations)
    for s in m.stations:station_slots[s[1]]+=s[2]
    imbalance=sum(abs(client_net[k]/len(m.jobs)-station_slots[k]/all_dishes) for k in range(5))/2
    return dict(spatial_concentration=sum((v/len(m.jobs))**2 for v in targets.values()),
        observation_scarcity=sum(hits[i]<=2 for i in range(len(m.jobs)))/len(m.jobs),
        stereo_fraction=mean(j[5]==2 for j in m.jobs),deadline_load=mean(j[4]/m.horizon for j in m.jobs),
        eclipse_fraction=dark/max(1,total),relay_density=len(lasers)/max(1,len(m.arcs)),
        custody_mix=imbalance,antenna_contention=mean(ground.values()) if ground else 0,
        storage_pressure=sum(j[3] for j in m.jobs)/sum(s[6] for s in m.fleet),
        weather_pressure=len(m.cancelled)/max(1,sum(a[0]==0 for a in m.arcs)))
