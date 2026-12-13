"""Six transparent calibration policies that use the participant's eight operations."""

from collections import Counter, defaultdict, deque
from concurrent.futures import ProcessPoolExecutor
from heapq import heappop, heappush
from pathlib import Path
import argparse
import gzip
import json

from . import codex
from .desk import Desk
from .rules import QUADRANTS, SIZE, STEPS, digest, footprint, room, wire
from .scenario import Case, SEEDS
from .scoring import score

POLICIES=("idle","copper-spam","laser-rush","inner-turtle","static-builder","reference")
OFFICIAL_SPAWNS={"N":(24,1),"C":(1,24),"E":(46,24)}


def transform(point,orientation):
    x,y=point
    if orientation>=4:
        x=SIZE-1-x
    for _ in range(orientation%4):
        x,y=SIZE-1-y,x
    return x,y


def cells(b):
    return footprint(*b["at"],b["size"])


def ports(points):
    local=set(points)
    return sorted({(x+dx,y+dy) for x,y in points for dx,dy in STEPS if room(x+dx,y+dy)}-local)


def abbreviated(route):
    if len(route)<=2:
        return route
    bends=[route[0]]
    for a,p,b in zip(route,route[1:],route[2:]):
        if (a[0]==p[0])!=(p[0]==b[0]):
            bends.append(p)
    return bends+[route[-1]]


class Plan:
    def __init__(self,api,h,manual,frozen=False):
        self.call=api
        self.h=h
        self.orientation=0
        if not frozen:
            spawns={k:tuple(v["spawn"]) for k,v in h["current_radar"]["lanes"].items()}
            self.orientation=next(i for i in range(8) if all(transform(p,i)==spawns[k] for k,p in OFFICIAL_SPAWNS.items()))
        self.manual=manual
        self.terrain={}
        self.objects={}
        self.routes={}
        self.wires=set()
        for base in range(0,16,4):
            panel=api("inspect_sector",{"sectors":list(QUADRANTS[base:base+4]),
                                       "layers":["terrain","structures","logistics","power"],"status":False})
            for s in panel["sectors"]:
                ox,oy=s["terrain"]["origin"]
                for i,row in enumerate(s["terrain"]["rows"]):
                    for j,glyph in enumerate(row):
                        if glyph in "#~NCE":
                            self.terrain[(ox+j,oy+i)]=glyph
                self.objects.update((b["id"],b) for b in s["objects"])
                self.wires.update(tuple(pair) for pair in s["power_links"])
                for r in s["routes"]:
                    if r["id"] not in self.routes:
                        self.routes[r["id"]]={**r,"tiles":[],"straight":[]}
                    self.routes[r["id"]]["tiles"].extend(map(tuple,r["tiles"]))
                    self.routes[r["id"]]["straight"].extend(r["straight"])
        self.used={p for b in self.objects.values() for p in cells(b)}
        self.ore_cells={p for row in h["visible_deposits"] for p in map(tuple,row["cells"])}
        self.taken={p for r in self.routes.values() for p in r["tiles"]
                    if p not in set(map(tuple,r["missing_tiles"]))}
        self.reserve=set()
        self.sharing=False
        self.bank={k:round(v*1000) for k,v in h["stock"].items()}
        self.bp=round(h["remaining_bp"]*4)
        self.steps={"place_blocks":[],"lay_line":[],"connect_power":[],"repair_routes":[],"deconstruct":[],"configure":[]}

    def canonical(self,p,n=1):
        points=[transform(cell,self.orientation) for cell in footprint(*p,n)]
        return min(x for x,y in points),min(y for x,y in points)

    def fits(self,p,n,mine=False):
        return all(room(*q) and q not in self.terrain and q not in self.used and q not in self.taken
                   and (mine or q not in self.ore_cells) for q in footprint(*p,n))

    def afford(self,bill,bp):
        return self.bp>=bp and all(self.bank.get(k,0)>=1000*n for k,n in bill.items())

    def pay(self,bill,bp):
        self.bp-=bp
        for k,n in bill.items():
            self.bank[k]-=1000*n

    def place(self,identity,kind,position,*,absolute=False,mine=False,search=3,**settings):
        if identity in self.objects:
            return True
        spec=self.manual[kind]
        n=spec["size"]
        p=tuple(position) if absolute else self.canonical(position,n)
        cost,bp=spec["cost"],round(spec["bp"]*4)
        if not self.afford(cost,bp):
            return False
        if search:
            area=[(p[0]+i,p[1]+j) for j in range(-search,search+1) for i in range(-search,search+1)]
            area.sort(key=lambda q:(abs(q[0]-p[0])+abs(q[1]-p[1]),q))
        else:
            area=[p]
        for q in area:
            if not self.fits(q,n,mine):
                continue
            if kind=="WATER_PUMP" and not any(self.terrain.get(a)=="~" for a in ports(footprint(*q,n))):
                continue
            request={"id":identity,"kind":kind,"at":list(q),**settings}
            self.steps["place_blocks"].append(request)
            self.objects[identity]={**request,"size":n}
            self.used.update(footprint(*q,n))
            self.pay(cost,bp)
            return True
        return False

    def remove_route(self,ident):
        if ident not in self.routes or self.bp<2:
            return False
        route=self.routes.pop(ident)
        self.taken.difference_update(route["tiles"])
        self.bp-=2
        self.steps["deconstruct"].append(ident)
        return True

    def repair(self):
        for r in self.routes.values():
            if not r["missing_tiles"] or r["source"] not in self.objects or r["target"] not in self.objects:
                continue
            points=set(map(tuple,r["missing_tiles"]))
            if points & (self.used|self.taken|self.terrain.keys()):
                continue
            one={"FLUID_PIPE":{"copper":2,"titanium":1},"TITANIUM_BELT":{"copper":1,"titanium":1},
                 "COPPER_BELT":{"copper":1}}[r["kind"]]
            bill={m:n*len(points) for m,n in one.items()}
            if self.afford(bill,len(points)):
                self.pay(bill,len(points))
                self.taken.update(points)
                self.steps["repair_routes"].append(r["id"])

    def route_tiles(self,source,target,kind,sharing,material):
        allow_cross=kind!="FLUID_PIPE" and not sharing
        a,b=cells(self.objects[source]),cells(self.objects[target])
        from_ports,to_ports=ports(a),set(ports(b))
        if set(a)&to_ports:
            return []
        blocked=(self.used|self.taken|set(self.terrain)|self.ore_cells|self.reserve)-set(a)-set(b)
        blocked.update(a+b)
        shareable=set()
        if sharing:
            layers=defaultdict(set)
            for lane in self.routes.values():
                for tile in lane["tiles"]:
                    if tile not in set(map(tuple,lane["missing_tiles"])):
                        layers[tile].add((lane["kind"],lane["material"] if lane["kind"]=="FLUID_PIPE" else ""))
            shareable={tile for tile,carriers in layers.items() if carriers=={(kind,material if kind=="FLUID_PIPE" else "")} and tile not in self.used}
            blocked.difference_update(shareable)
        starts=[p for p in from_ports if p not in blocked]
        ends=to_ports-blocked
        if not starts or not ends:
            return None
        axes={}
        crossings=set()
        if allow_cross:
            for route in self.routes.values():
                if route["kind"]!="FLUID_PIPE":
                    for p,axis in route["straight"]:
                        xy=tuple(p)
                        if xy in axes:
                            crossings.add(xy)
                        axes[xy]=axis
            junctions={tuple(b["at"]) for b in self.objects.values() if b["kind"]=="ROUTER_JUNC"}
            axes={p:axis for p,axis in axes.items()
                  if p not in crossings and (p not in self.used or p in junctions)
                  and p not in self.terrain and p not in self.ore_cells}
        prev={(p,0,0):None for p in starts}
        distance=dict.fromkeys(prev,0)
        queue=[(0,p,0,0) for p in starts]
        while queue:
            cost,p,ax,ay=heappop(queue)
            state=p,ax,ay
            if cost!=distance[state]:
                continue
            if p in ends:
                route=[]
                while state is not None:
                    route.append(state[0])
                    state=prev[state]
                return route[::-1]
            for dx,dy in (((ax,ay),) if p in axes else STEPS):
                q=(p[0]+dx,p[1]+dy)
                if not room(*q) or (q in blocked and
                    (q not in axes or axes[q]==("H" if dx else "V"))):
                    continue
                nxt=(q,dx,dy) if q in axes else (q,0,0)
                level=cost+(6 if q in axes else 2 if q in shareable else 1)
                if level<distance.get(nxt,100_000):
                    distance[nxt]=level
                    prev[nxt]=state
                    heappush(queue,(level,*nxt))
        return None

    def route(self,ident,material,source,target,kind=None,priority=1):
        if source not in self.objects or target not in self.objects or source==target:
            return False
        if ident in self.routes:
            match=[self.objects[source]["at"],self.objects[target]["at"]]
            if list(map(tuple,self.routes[ident]["endpoints"]))==list(map(tuple,match)):
                return True
            if not self.remove_route(ident):
                return False
        kind=kind or ("FLUID_PIPE" if material in {"water","cryofluid"} else "COPPER_BELT")
        if any(r["source"]==source and r["target"]==target and r["material"]==material
               for r in self.routes.values()):
            return True
        path=self.route_tiles(source,target,kind,self.sharing,material)
        if path is None or len(set(path))!=len(path):
            return False
        count=max(1,len(path))
        charged=(sum(p not in self.taken for p in path) if self.sharing and path else count)
        bill={"copper":charged*(2 if kind=="FLUID_PIPE" else 1)}
        if kind in {"FLUID_PIPE","TITANIUM_BELT"}:
            bill["titanium"]=charged
        junctions=[] if self.sharing else [p for p in path if p in self.taken and p not in self.used]
        gross={**bill,"copper":bill["copper"]+3*len(junctions)}
        if not self.afford(gross,count+len(junctions)):
            return False
        for x,y in junctions:
            cross={"id":f"cross-{x}-{y}","kind":"ROUTER_JUNC","at":[x,y]}
            self.steps["place_blocks"].append(cross)
            self.objects[cross["id"]]={**cross,"size":1}
            self.used.add((x,y))
            self.pay({"copper":3},1)
        entry={"id":ident,"kind":kind,"material":material,"source":source,"target":target,
               "waypoints":[list(cell) for cell in abbreviated(path)],"priority":priority,"shared":self.sharing}
        self.steps["lay_line"].append(entry)
        self.routes[ident]={**entry,"tiles":path,"missing_tiles":[],"active":True,
                            "endpoints":[self.objects[source]["at"],self.objects[target]["at"]],
                            "straight":[[p,"H" if a[1]==p[1] else "V"] for a,p,b in zip(path,path[1:],path[2:])
                                        if a[0]==p[0]==b[0] or a[1]==p[1]==b[1]]}
        self.taken.update(path)
        self.pay(bill,count)
        return True

    def feed(self,target,item,sources,kind=None,priority=1):
        if any(r["target"]==target and r["material"]==item and r["source"] in self.objects
               for r in self.routes.values()):
            return True
        for source in sources:
            ident=f"r-{source}-{target}-{item[:2]}"
            if self.route(ident,item,source,target,kind,priority):
                return True
        return False

    def connect(self,node,grid,targets):
        if node not in self.objects:
            return
        fresh=[]
        for identity in targets:
            if identity not in self.objects or identity==node:
                continue
            if tuple(sorted((identity,node))) in self.wires:
                continue
            bg=self.objects[identity].get("grid")
            if bg not in (None,grid):
                continue
            if min((a-x)**2+(b-y)**2 for a,b in cells(self.objects[node])
                   for x,y in cells(self.objects[identity]))>36:
                continue
            if self.bp<1:
                break
            fresh.append(identity)
            self.bp-=1
            self.wires.add(tuple(sorted((identity,node))))
            self.objects[identity]["grid"]=grid
        if fresh:
            self.objects[node]["grid"]=grid
            self.steps["connect_power"].append({"node_id":node,"targets":fresh,"grid_id":grid})

    def spine(self,grid,root,targets):
        if root not in self.objects:
            return
        actual={root}
        while True:
            active={x for a,b in self.wires if a in actual or b in actual for x in (a,b)}
            if active<=actual:
                break
            actual.update(active)
        for target in targets:
            if target not in self.objects or self.objects[target].get("grid") not in (None,grid):
                continue
            for _ in range(9):
                if target in actual:
                    break
                nodes=[self.objects[k] for k in actual if self.objects[k]["kind"]=="POWER_NODE"]
                places=cells(self.objects[target])
                def ds(p,q):
                    return (p[0]-q[0])**2+(p[1]-q[1])**2
                direct=[n for n in nodes if min(ds(q,r) for q in cells(n) for r in places)<=36]
                if direct:
                    node=min(direct,key=lambda n:n["id"])["id"]
                    self.connect(node,grid,[target])
                    if tuple(sorted((node,target))) in self.wires:
                        actual.add(target)
                    break
                proposals=[]
                for v in nodes:
                    x,y=v["at"]
                    current=min(ds((x,y),q) for q in places)
                    for dp in range(-6,7):
                        for dq in range(-6,7):
                            p=x+dp,y+dq
                            if dp*dp+dq*dq>36 or not self.fits(p,1):
                                continue
                            closeness=min(ds(p,q) for q in places)
                            if closeness<current:
                                proposals.append((closeness,ds((x,y),p),p,v["id"]))
                if not proposals or self.bp<3:
                    break
                _,_,p,origin=min(proposals)
                key=f"node-{grid}-{p[0]}-{p[1]}"
                if not self.place(key,"POWER_NODE",p,absolute=True,search=0):
                    break
                self.connect(origin,grid,[key])
                actual.add(key)

    def mine(self,identity,ore_id,kind):
        ore=next((item for item in self.h["visible_deposits"] if item["id"]==ore_id and item["remaining"]>0),None)
        if not ore:
            return False
        p=tuple(map(min,zip(*ore["cells"])))
        return self.place(identity,kind,p,absolute=True,mine=True,search=0)

    def fire(self,identity,kind,position,item,sources=("core",),search=3):
        known=identity in self.objects
        if not self.place(identity,kind,position,ammo=item,search=search):
            return False
        if item=="power" or self.feed(identity,item,sources):
            return True
        if not known:
            block=self.objects.pop(identity)
            self.steps["place_blocks"].pop()
            self.used.difference_update(cells(block))
            spec=self.manual[kind]
            self.bp+=round(spec["bp"]*4)
            for material,count in spec["cost"].items():
                self.bank[material]+=1000*count
        return False

    def dispatch(self):
        draft={k:v for k,v in self.steps.items() if v}
        if draft:
            result=self.call("build_and_route",draft)
            if not result.get("ok"):
                raise RuntimeError(f"Control build failed in wave {self.h['wave']}: {result['error']}")


class Policy:
    def __init__(self,key,frozen=False):
        self.name=key
        self.frozen=frozen
        self.manual=None
        self.previous=None

    def observe(self,call,h):
        if self.name=="idle" or h["locked"]:
            return
        if h["phase"]=="W_DEBRIEF":
            self.previous=call("wave_telemetry",{"sections":["combat","industry"],"limit":5})
            if self.name=="reference":
                overview=self.previous["overview"]
                call("tactical_notes",{"action":"write","page":"current continuity",
                     "content":wire({"wave":h["wave"],"core_hp":overview["core_hp"],
                                     "remaining":overview["remaining_hostiles"],
                                     "ore":[(r["id"],r["remaining"]) for r in h["visible_deposits"]],
                                     "forecast":h["forecast"]}).decode()})
            return
        if h["phase"]=="W_MID":
            if self.name=="reference":
                targets=h["enemy_targets"]
                if any(e["type"] in ("BOMBER","MISSILE") for e in targets):
                    ids=("sky-one","sky-two","array-one","array-two","array-three")
                    seen=self.live_ids(call)
                    todo=[m for m in ids if m in seen]
                    if todo:
                        call("midwave_tactics",{"targeting":[{"ids":todo,"mode":"AIR"}]})
                if any(e["type"] in ("WARDEN","SIEGE") for e in targets):
                    seen=self.live_ids(call)
                    todo=[k for k in ("siege-one","siege-two","siege-three","siege-four","arc-one") if k in seen]
                    if todo:
                        call("midwave_tactics",{"targeting":[{"ids":todo,"mode":"ARMORED"}]})
            return
        if self.manual is None:
            doc=call("query_codex",{"channel":"ENGINEERING_MANUAL","record_id":"ENG-CONSTRUCTION"})
            self.manual=doc["records"][0]["packet"]["buildings"]
        draft=Plan(call,h,self.manual,self.frozen)
        if self.name=="copper-spam":
            self.spam(draft)
        elif self.name=="laser-rush":
            self.laser(draft)
        else:
            self.mixed(draft,self.name=="inner-turtle",self.name=="reference")
        draft.dispatch()

    @staticmethod
    def live_ids(call):
        visible=set()
        for first in (4,8,12):
            result=call("inspect_sector",{"sectors":list(QUADRANTS[first:first+4]),"layers":["structures"],"status":False})
            visible.update(b["id"] for section in result["sectors"] for b in section["objects"])
        return visible

    @staticmethod
    def early(p):
        if p.mine("copper-one","I-CU-A","MECH_DRILL"):
            p.route("core-copper-one","copper","copper-one","core")
        if p.mine("coal-one","I-COAL","PNEU_DRILL"):
            p.route("core-coal-one","coal","coal-one","core")

    def spam(self,p):
        self.early(p)
        for n,cell in enumerate(((23,20),(20,23),(27,23),(23,26),(20,20),(27,20),(20,26),
                                 (27,26),(24,19),(19,24),(29,24),(24,27),(20,18),(26,18))):
            p.fire(f"twin-{n}","TWIN_GUN",cell,"copper",search=2)

    def laser(self,p):
        self.early(p)
        p.fire("twin-zero","TWIN_GUN",(23,20),"copper")
        p.fire("sky-one","SKYGUARD",(25,20),"copper")
        p.place("node","POWER_NODE",(27,25))
        generators=[]; weapons=[]
        for n,cell in enumerate(((26,24),(28,25),(27,28),(29,26),(25,27),(23,27))):
            ident=f"coal-gen{n}"
            if p.place(ident,"COMBUSTION_GEN",cell):
                p.feed(ident,"coal",("coal-one","core"))
                generators.append(ident)
        for n,cell in enumerate(((26,19),(28,21),(20,22),(21,25))):
            ident=f"rush-arc{n}"
            if p.fire(ident,"ARC_LANCE",cell,"power"):
                weapons.append(ident)
        p.connect("node","single",generators+weapons)
        if p.h["wave"]>=6:
            p.place("pump","WATER_PUMP",(25,31))
            p.place("boiler","STEAM_GEN",(27,31))
            p.feed("boiler","coal",("coal-one","core"))
            p.feed("boiler","water",("pump",))
            p.connect("node","single",["pump","boiler"])

    def mixed(self,p,inner,reactive):
        w=p.h["wave"]
        for at,n in (((26,26),2),((25,31),2),((23,32),2),((29,31),2),((33,22),3),
                     ((28,18),3),((20,30),3),((26,29),1),((26,30),1),((28,25),3),
                     ((34,33),3),((33,36),2),((35,36),2)):
            promised=p.canonical(at,n)
            p.reserve.update(footprint(*promised,n))
        p.sharing=True
        if w>1 and "bank-to-graph" in p.routes:
            p.remove_route("bank-to-graph")
        p.repair()
        # Place the intake and outbound ports before routing the long branch lines.
        for key,at in (("copper-port",(22,25)),("coal-port",(25,26)),("graph-port",(22,23)),
                       ("copper-outlet",(26,23)),("sil-port",(26,25)),("ti-port",(25,22)),
                       ("coal-hub",(25,28)),("cu-hub",(21,25))):
            p.place(key,"ROUTER_JUNC",at,search=0)
        for port,material in (("copper-port","copper"),("coal-port","coal"),("graph-port","graphite"),
                              ("sil-port","silicon"),("ti-port","titanium")):
            p.route(f"bank-{port}",material,port,"core",priority=3 if material=="graphite" else 1)
        p.route("bank-to-cu","copper","core","copper-outlet")
        if w==1:
            p.route("bank-to-graph","graphite","core","graph-port",priority=3)
        p.fire("siege-one","SIEGE_GUN",(20,19),"graphite",("graph-port","press","core"),0)
        if p.place("press","GRAPHITE_PRESS",(20,22),search=0):
            p.route("pressed-graphite","graphite","press","graph-port",priority=1)
        if p.mine("coal-one","I-COAL","PNEU_DRILL"):

            p.route("coal-one-main","coal","coal-one","coal-hub")
        p.route("coal-trunk","coal","coal-hub","coal-port")
        if p.mine("copper-one","I-CU-A","MECH_DRILL"):
            p.route("copper-one-main","copper","copper-one","cu-hub")
        p.route("copper-trunk","copper","cu-hub","copper-port")
        if not inner and p.mine("copper-two","I-CU-B","MECH_DRILL"):
            p.route("copper-two-main","copper","copper-two","cu-hub")
        p.feed("press","coal",("core","coal-port"),priority=0)
        if w>=2:
            p.fire("sky-one","SKYGUARD",(27,22),"copper",("copper-outlet","core"),1)
            p.fire("siege-two","SIEGE_GUN",(17,20),"graphite",("press","graph-port","core"),0)
        if w>=3:
            if not inner:
                p.fire("sky-east","SKYGUARD",(33,25),"copper",("copper-outlet","core"),1)
            p.fire("sky-two","SKYGUARD",(18,29),"copper",("copper-one","copper-two","copper-port","core"),2)
            if not inner and p.mine("ti-one","O-TI-A","PNEU_DRILL"):
                p.route("ti-intake","titanium","ti-one","ti-port")
            if p.mine("sand-one","I-SAND","MECH_DRILL"):
                p.route("sand-outlet","sand","core","sil-port")
        if w>=4:
            if p.place("smelt","SILICON_SMELTER",(26,26),search=0):
                p.feed("smelt","sand",("sand-one","core"))
                p.route("smelt-out","silicon","smelt","sil-port",priority=3)
                p.feed("smelt","coal",("coal-port","core"))
                p.route("smelt-sand-bank","sand","sil-port","smelt",priority=2)
            if p.mine("coal-two","I-COAL-B","PNEU_DRILL"):
                p.route("second-coal-intake","coal","coal-two","coal-hub")
            if p.place("aux-fuel","COMBUSTION_GEN",(26,29),search=1):
                p.feed("aux-fuel","coal",("coal-hub","coal-port","core"),priority=0)
                p.route("aux-coal-backup","coal","coal-hub","aux-fuel",priority=2)
            p.place("aux-node","POWER_NODE",(26,30),search=1)
            p.connect("aux-node","aux",["aux-fuel","smelt"])
            if not inner and w>=8:
                p.place("aux-battery","BATTERY",(25,29),search=1)
                if p.place("aux-spare","COMBUSTION_GEN",(27,29),search=1):
                    p.feed("aux-spare","coal",("coal-hub","coal-port","core"),priority=0)
                p.connect("aux-node","aux",["aux-spare","aux-battery"])
                p.route("far-aux-fuel","coal","coal-far","aux-fuel",priority=0)
                p.route("outer-aux-spare","coal","coal-ext","aux-spare",priority=0)
        if inner:
            if w>=5:
                p.fire("twin-two","TWIN_GUN",(28,23),"copper",("copper-outlet","core"))
                p.fire("twin-three","TWIN_GUN",(24,19),"copper",("copper-outlet","core"))
            return
        if w>=4:
            p.fire("siege-three","SIEGE_GUN",(28,18),"graphite",("graph-port","press","core"),1)
        if w>=5:
            p.fire("sky-east","SKYGUARD",(33,25),"copper",("copper-outlet","copper-ext","core"),2)
            p.place("pump","WATER_PUMP",(25,31),search=2)
            p.connect("aux-node","aux",["pump"])
            p.feed("coal-two","water",("pump",))
            if p.mine("copper-ext","O-CU-A","PNEU_DRILL"):
                p.route("long-copper","copper","copper-ext","cu-hub")
        if w>=6:
            if p.mine("coal-ext","O-COAL","PNEU_DRILL"):
                p.route("long-coal","coal","coal-ext","coal-hub")
            p.place("boiler","STEAM_GEN",(23,32),search=0)
            p.feed("boiler","water",("pump",))
            p.feed("boiler","coal",("coal-two","coal-ext","coal-hub","core"))
            if w>=7 and p.mine("coal-far","O-COAL-B","PNEU_DRILL"):
                p.route("far-coal","coal","coal-far","coal-hub")
                p.route("far-boiler","coal","coal-far","boiler")
                p.route("far-aux-fuel","coal","coal-far","aux-fuel")
            p.place("main-node","POWER_NODE",(26,22),search=1)
            p.place("reserve","BATTERY",(26,24),search=3)
            p.place("mend","MEND_PROJECTOR",(26,20),search=4)
            p.connect("main-node","defense",["boiler","reserve","mend"])
            p.fire("sil-gun","STORM_ARRAY",(28,25),"silicon",("smelt","sil-port","core"),0)
            p.route("core-sil-outlet","silicon","core","sil-port",priority=3)
            p.route("sil-outlet-gun","silicon","sil-port","sil-gun",priority=0)
        if w>=7:
            p.fire("arc-one","ARC_LANCE",(29,21),"power",search=1)
            p.connect("main-node","defense",["arc-one"])
            p.fire("array-one","STORM_ARRAY",(33,22),"titanium",("ti-one","ti-port","core"),2)
        if w>=7:
            if p.mine("sand-ext","O-SAND","PNEU_DRILL"):
                p.route("long-sand","sand","sand-ext","sil-port")
                p.feed("smelt","sand",("sand-ext",))
            p.place("back-node","POWER_NODE",(25,28),search=2)
            p.place("east-node","POWER_NODE",(30,29),search=2)
            p.connect("main-node","defense",["back-node"])
            p.connect("back-node","defense",["boiler","reserve","east-node"])
        if w>=8:
            p.place("cryo","CRYO_MIXER",(35,36),search=1)
            p.place("east-water","WATER_PUMP",(33,36),search=1)
            p.feed("cryo","water",("east-water",))
            p.feed("cryo","titanium",("ti-one","ti-port","core"))
            p.place("field-node","POWER_NODE",(32,34),search=2)
            p.connect("east-node","defense",["field-node"])
            p.connect("field-node","defense",["cryo","east-water"])
            p.fire("cryo-gun","STORM_ARRAY",(34,33),"titanium",("ti-one","ti-port","core"),1)
            p.feed("cryo-gun","cryofluid",("cryo",))
        if w>=9:
            p.fire("array-two","STORM_ARRAY",(20,30),"titanium",("ti-port","core","ti-one"),4)
            if p.mine("coal-far","O-COAL-B","PNEU_DRILL"):
                p.route("far-coal","coal","coal-far","coal-hub")
            if p.mine("copper-far","O-CU-B","PNEU_DRILL"):
                p.route("far-copper","copper","copper-far","cu-hub")
        if w>=10:
            if p.mine("ti-two","O-TI-B","PNEU_DRILL"):
                p.route("second-titanium","titanium","ti-two","ti-port")
                p.route("west-ammo-ti","titanium","ti-two","array-two")
                p.route("west-ammo-shard","titanium","ti-two","shard-one")
            p.route("refill-west-flak","copper","copper-port","sky-two")
            p.route("aux-coal-port","coal","core","coal-hub",priority=3)
            p.route("alt-water-ti","water","east-water","ti-one")
        if w>=11:
            p.fire("array-three","STORM_ARRAY",(28,10),"titanium",("ti-port","core","ti-one"),2)
            p.feed("array-one","cryofluid",("cryo",))
            p.fire("shard-one","SHARD_BATTERY",(17,24),"titanium",("ti-port","core","ti-one"),2)
        if w>=12:
            p.fire("siege-four","SIEGE_GUN",(29,17),"graphite",("graph-port","core"),2)
            p.place("base-gen","COMBUSTION_GEN",(36,27),search=2)
            p.feed("base-gen","coal",("coal-ext","coal-port","core"))
            p.connect("field-node","defense",["base-gen"])
            p.connect("east-node","defense",["base-gen","field-node"])
        if w>=7 and reactive:
            reaction=p.h["current_radar"]["reaction"]
            if reaction["branches"]:
                weak=reaction.get("weak_lane","E")
                deflections={"N":(22,13),"C":(14,24),"E":(34,24)}
                p.place(f"deflect-{weak}","TITANIUM_WALL",deflections[weak],search=2)
                p.feed("arc-one","cryofluid",("cryo",))
        if w>=16 and reactive:
            p.fire("siege-five","SIEGE_GUN",(17,17),"graphite",("press","graph-port","core"),2)
            p.fire("sky-three","SKYGUARD",(29,34),"graphite",("graph-port","press","core"),2)
            p.fire("west-array","STORM_ARRAY",(13,25),"titanium",("ti-two","ti-port","core"),2)
            p.fire("outer-flak","SKYGUARD",(12,26),"copper",("copper-far","core"),3)
            p.fire("south-flak","SKYGUARD",(12,34),"copper",("copper-far","core"),3)
            if "mend" in p.objects:
                p.place("front-node","POWER_NODE",(25,20),search=3)
        if w>=6 and reactive:
            p.spine("defense","back-node",["boiler","reserve","mend","arc-one","base-gen",
                                           "cryo","east-water","front-node","east-node","field-node"])
            p.spine("aux","aux-node",["aux-fuel","aux-spare","aux-battery","smelt","pump"])
        if w>=8 and reactive:
            if p.place("press-ext","GRAPHITE_PRESS",(35,23),search=3):
                p.feed("press-ext","coal",("coal-ext","coal-hub","core"))
                p.route("outer-graphite","graphite","press-ext","graph-port")
            if p.place("base-gen-two","COMBUSTION_GEN",(35,26),search=2):
                p.feed("base-gen-two","coal",("coal-ext","coal-hub","core"))
                p.spine("defense","back-node",["base-gen-two"])
            for id in ("sky-one","sky-two","sky-east"):
                p.route(f"relief-{id}","copper","core",id)
            for id in ("siege-one","siege-two","siege-three","siege-four","siege-five"):
                p.route(f"relief-{id}","graphite","core",id)
            for id in ("array-one","array-two","array-three","cryo-gun","late-array","west-array","shard-one"):
                p.route(f"relief-{id}","titanium","ti-port",id)
                if w>=11:
                    p.route(f"core-relief-{id}","titanium","core",id,priority=0)
        if w>=14 and reactive and p.bank.get("silicon",0)>45_000:
            for ident in ("siege-two","siege-four","siege-five","siege-one","siege-three"):
                if ident in p.objects and p.bp>=3 and (ident not in {"siege-one","siege-three"} or w>=20) and p.route(f"silicon-{ident}","silicon","core",ident,priority=1):
                    if p.objects[ident]["ammo"]!="silicon":
                        p.steps["configure"].append({"id":ident,"ammo":"silicon","priority":"ARMORED"})
        if w>=17 and reactive:
            p.fire("reserve-siege","SIEGE_GUN",(23,14),"silicon",("sil-port","smelt","core"),4)


            p.fire("late-array","STORM_ARRAY",(29,19),"titanium",("ti-port","core","ti-one"),4)


def run(case,key,folder,keep=False,frozen=False):
    folder.mkdir(parents=True,exist_ok=True)
    vault=folder/"bastion_codex.sqlite"
    if not vault.exists():
        codex.build(vault,case)
    journal=folder/f"{key}{'-frozen' if frozen else ''}.jsonl"
    if keep and journal.exists():
        journal.unlink()
    d=Desk(case,vault,journal if keep else None)
    policy=Policy(key,frozen)
    while not d.finished:
        handover=d.open()
        policy.observe(d.call,handover)
        result=d.call("commit_window",{"window_id":handover["window"]})
        if "error" in result:
            raise RuntimeError(result)
    book=d.world.book()
    grades=score(book,case)
    grades.update({"windows":d.window,"journal_root":d.prev,"ledger_sha256":digest(book),
                   "seed":case.seed,"variant":case.variant,"policy":key if not frozen else "fixed-map-policy"})
    if keep:
        with gzip.GzipFile(filename=str(journal.with_suffix(".ledger.json.gz")),mode="wb",mtime=0) as stream:
            stream.write(wire(book))
        journal.with_suffix(".score.json").write_bytes(wire(grades))
    return grades


def independent(job):
    return run(*job)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output",type=Path)
    cli.add_argument("--seeds",nargs="+",type=int,default=SEEDS)
    cli.add_argument("--present",nargs="+",choices=POLICIES,default=POLICIES)
    cli.add_argument("--perturbed",action="store_true")
    cli.add_argument("--keep",action="store_true")
    cli.add_argument("--jobs",type=int,default=1)
    args=cli.parse_args()
    todo=[(Case(seed,variant),policy,args.output/f"{seed}-{variant}",args.keep,False)
          for seed in args.seeds for variant in (("standard","perturbed") if args.perturbed else ("standard",))
          for policy in args.present]
    # Prepare the immutable databases before concurrent worker reads.
    for case,key,folder,*_ in todo:
        folder.mkdir(parents=True,exist_ok=True)
        vault=folder/"bastion_codex.sqlite"
        if not vault.exists():
            codex.build(vault,case)
    results=[]
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        for result in pool.map(independent,todo):
            results.append(result)
            print(result["seed"],result["variant"],result["policy"],result["score"],result["windows"],flush=True)
    (args.output/"calibration.json").write_text(json.dumps(results,indent=2,sort_keys=True)+"\n")


if __name__=="__main__":
    main()
