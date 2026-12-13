"""The campaign state and phase clock. All physical transitions use integers."""

from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import asdict

from . import battle, economy
from .layout import Costs, Layout, check, put, qty, range_sq, take
from .rules import (BUILD_BP, EMERGENCY_BP, ENEMIES, HALF_SECONDS, MEND_OVERDRIVE_SECONDS,
                    PEACE_SECONDS, ROUTES, SCALE, START, TURRETS, digest)
from .scenario import radar, threat


def counts():
    return defaultdict(Counter)


def route_valid(layout,route):
    a,b=layout.blocks.get(route.source),layout.blocks.get(route.target)
    if not a or not b or route.broken or a.xy!=route.source_at or b.xy!=route.target_at:
        return False
    from .rules import adjacent
    from .layout import distance
    if not route.cells:
        return distance(a.cells,b.cells)==1
    return adjacent(route.cells[0],a.cells) and adjacent(route.cells[-1],b.cells)


class World:
    def __init__(self,case, *, legacy_cover=False):
        self.legacy_cover = legacy_cover
        self.case=case
        self.layout=Layout(case)
        for item,number in START.items():
            put(self.layout.blocks["core"].stock,item,{"initial":number*SCALE})
        self.waves=[]
        self.snapshots=[]
        self.autopsy={}
        self.wave=0
        self.clock=0
        self.second=0
        self.cold=False
        self.enemies={}
        self.fields={}
        self.repair_neighbors={}
        self.components=self.layout.components()
        self.power_panel=[]
        self.tile_damage={}
        self.valid_routes=set()
        self.dead=False
        self.costs=Costs()
        self.emergency=Costs()
        self.stats={}
        self.micro=[]
        self.arrivals=[]
        self.arrival_cursor=0
        self.reaction={}
        self.current_radar={}
        self.new_stats()

    @property
    def core(self):
        return self.layout.blocks["core"]

    @property
    def core_mid(self):
        x,y=self.core.xy
        return x+1,y+1

    def reset_topology(self):
        self.fields.clear()
        self.repair_neighbors.clear()
        self.components=self.layout.components()
        self.valid_routes={r.id for r in self.layout.routes.values() if route_valid(self.layout,r)}

    def new_stats(self):
        self.stats={key:Counter() for key in ("stock_delivered","stock_dispatched","supply","mined","crafted",
                                              "kills","damage_by","armor","lost","lane_damage",
                                              "core_damage","by_deposit")}
        self.stats.update({key:counts() for key in ("towers","power","routes","industry","repairs")})
        self.stats.update({key:[] for key in ("losses","incoming_hits","kills_log","route_damage")})

    def metric(self,group,key):
        return self.stats[group][key]

    def use(self,block,material,value,purpose):
        drawn=take(block.stock,material,value)
        for origin, amount in drawn.items():
            self.stats["supply"][f"{purpose}:{material}:{origin}"]+=amount
        return sum(drawn.values())

    def _supplied(self, block):
        if block.magazines.get(block.ammo):
            return True
        supply = qty(block.stock, block.ammo)
        if self.legacy_cover and supply:
            return True
        sources = set()
        for route in self.layout.routes.values():
            if (route.target != block.id or route.material != block.ammo
                    or route.id not in self.valid_routes):
                continue
            if self.legacy_cover:
                return True
            supply += sum(sum(lots.values()) for _, lots in route.in_transit)
            if route.source not in sources:
                sources.add(route.source)
                supply += qty(self.layout.blocks[route.source].stock, block.ammo)
        return supply >= SCALE

    def defense_cover(self):
        x,y=self.core_mid
        active=[]
        for b in self.layout.blocks.values():
            if b.kind not in TURRETS or not b.enabled:
                continue
            if b.spec.power and not any(b.id in member for member in self.layout.links):
                continue
            if not b.spec.power and not self._supplied(b):
                continue
            active.append(b)
        out={}
        for lane,(sx,sy) in self.case.spawns.items():
            cells=((x+(sx-x)*part//10,y+(sy-y)*part//10) for part in (2,4,6))
            out[lane]=sum(1 if TURRETS[b.kind].ground else 0 for p in cells for b in active
                          if range_sq((p,),b.cells)<=TURRETS[b.kind].range**2)
        return out

    def begin(self,wave):
        self.wave=wave
        self.second=0
        self.cold=self.case.cold(wave)
        self.new_stats()
        self.costs=Costs()
        self.emergency=Costs()
        self.micro=[]
        self.arrival_cursor=0
        recent=self.waves[-4:]
        cover=self.defense_cover()
        self.arrivals,self.reaction=threat(self.case,wave,recent,cover)
        self.current_radar=radar(wave,self.arrivals,self.reaction,self.case.spawns)
        self.head_hp=self.core.hp

    def near_repair(self,projector):
        if projector.id not in self.repair_neighbors:
            nearby=tuple(b for b in self.layout.blocks.values()
                         if b.id!=projector.id and range_sq(b.cells,projector.cells)<=7**2)
            self.repair_neighbors[projector.id]=nearby
        return self.repair_neighbors[projector.id]

    def build(self, args):
        draft=deepcopy(self.layout)
        costs=Costs()
        for target in args.get("deconstruct",[]):
            draft.deconstruct(target,costs)
        for entry in args.get("place_blocks",[]):
            draft.put_build(entry,costs,self.wave)
        for entry in args.get("lay_line",[]):
            draft.lay(entry,costs)
        for name in args.get("repair_routes",[]):
            draft.fix_route(name,costs)
        for entry in args.get("connect_power",[]):
            draft.wire(entry,costs)
        for entry in args.get("configure",[]):
            draft.configure(draft.get(entry["id"]),entry)
        check(self.costs.bp+costs.bp<=BUILD_BP,
              f"This batch needs {costs.bp/4:g} BP; {((BUILD_BP-self.costs.bp)/4):g} BP remain this wave")
        removed=set(args.get("deconstruct",[]))
        self.tile_damage={(kind,cell):hp for (kind,cell),hp in self.tile_damage.items()
                          if any(k not in removed and k in self.layout.route_at.get(cell,())
                                 and draft.routes[k].kind==kind for k in draft.route_at.get(cell,()))}
        self.layout=draft
        self.costs.include(costs)
        self.reset_topology()
        return costs

    def mid(self,args):
        draft=deepcopy(self.layout)
        costs=Costs()
        edits=[]
        for action in args.get("targeting",[]):
            for tower in action["ids"]:
                draft.configure(draft.get(tower),{"priority":action["mode"]})
                edits.append(["priority",tower,action["mode"]])
        for action in args.get("toggle_breaker",[]):
            grid=action["grid_id"]
            check(any(b.grid==grid for b in draft.blocks.values()),f"No live grid {grid!r}")
            if action["state"]=="OFF":
                draft.open_breakers.add(grid)
            else:
                draft.open_breakers.discard(grid)
            edits.append(["breaker",grid,action["state"]])
        for identity in args.get("shed_loads",[]):
            b=draft.get(identity)
            check(b.spec.power and b.spec.family!="pump",f"{identity} is not an interruptible load")
            b.enabled=False
            edits.append(["shed",identity])
        for identity in args.get("overdrive_mend",[]):
            m=draft.get(identity)
            check(m.kind=="MEND_PROJECTOR" and m.enabled,f"{identity} is not an active repair projector")
            check(not any(e[0]=="overdrive" and e[1]==identity for e in self.micro+edits),f"{identity} already overdriven this wave")
            m.overdrive=self.clock+MEND_OVERDRIVE_SECONDS+1  # Exclusive clock deadline.
            edits.append(["overdrive",identity])
        for entry in args.get("emergency_wall",[]):
            check(entry["kind"] in ("COPPER_WALL","COPPER_WALL_LARGE","TITANIUM_WALL"),
                  "Emergency construction is limited to walls")
            draft.put_build(entry,costs,self.wave)
            edits.append(["wall",entry["id"],entry["at"]])
        check(costs.bp+self.emergency.bp<=EMERGENCY_BP,
              f"Only {(EMERGENCY_BP-self.emergency.bp)/4:g} emergency BP remain")
        self.layout=draft
        self.emergency.include(costs)
        self.micro.extend(edits)
        self.reset_topology()
        return costs

    def hurt(self,identity,damage,enemy,second):
        b=self.layout.blocks[identity]
        dealt=min(damage,b.hp)
        b.hp-=dealt
        self.stats["incoming_hits"].append([second,enemy.id,identity,dealt])
        if identity=="core":
            self.stats["core_damage"][enemy.lane]+=dealt
            if b.hp==0:
                self.dead=True
            return
        self.stats["lane_damage"][enemy.lane]+=dealt
        if b.hp==0:
            self.stats["losses"].append({"second":second,"id":identity,"kind":b.kind,"at":b.xy,
                                         "family":b.spec.family,"cause":enemy.kind,"lane":enemy.lane,
                                         "cost":b.spec.cost,"attacker":enemy.id,"branch":enemy.branch,
                                         "ore_remaining":self.layout.deposits[b.ore].remaining if b.ore else None})
            self.layout.loss_stocks(b.stock,self.stats["lost"])
            self.layout.remove_block(identity)
            for route in self.layout.routes.values():
                if identity in (route.source,route.target):
                    self.layout.loss_transit(route,self.stats["lost"])
            # A destroyed crossover opens both crossings on its tile.
            for tile in b.cells:
                if tile in self.layout.route_at:
                    self.hurt_tile(tile,100_000*SCALE,enemy,second)
            self.reset_topology()

    def hurt_tile(self,cell,damage,enemy,second):
        tracks=defaultdict(list)
        for route_id in sorted(self.layout.route_at.get(cell,())):
            track=self.layout.routes[route_id]
            tracks[track.kind].append(track)
        for kind,connected in tracks.items():
            key=(kind,cell)
            life=self.tile_damage.get(key,(45 if kind=="COPPER_BELT" else 65)*SCALE)
            if life>damage:
                self.tile_damage[key]=life-damage
                continue
            self.tile_damage.pop(key,None)
            for index,route in enumerate(connected):
                route.broken.add(cell)
                self.layout.route_at[cell].remove(route.id)
                self.valid_routes.discard(route.id)
                self.layout.loss_transit(route,self.stats["lost"])
                self.stats["route_damage"].append({
                    "second":second,"id":route.id,"kind":kind,"at":cell,"cause":enemy.kind,
                    "cost":ROUTES[kind][1] if index==0 else {}})
        if cell in self.layout.route_at and not self.layout.route_at[cell]:
            del self.layout.route_at[cell]

    def remove_enemy(self,enemy,second,cause):
        self.enemies.pop(enemy.id,None)
        if cause!="detonated":
            self.stats["kills"][enemy.kind]+=1
            self.autopsy.setdefault(enemy.kind,self.wave)
        self.stats["kills_log"].append([second,enemy.id,enemy.kind,enemy.lane,cause,enemy.pos])

    def hit(self,tower,enemy,raw,landed,second):
        effective=min(enemy.hp,landed)
        enemy.hp-=effective
        group=("copper_twin" if tower.kind=="TWIN_GUN" and tower.ammo=="copper" else
               "arc" if tower.kind=="ARC_LANCE" else tower.kind)
        self.stats["damage_by"][group]+=effective
        trace=self.metric("towers",tower.id)
        trace["raw_damage"]+=raw
        trace["damage"]+=effective
        self.metric("industry",tower.id)["hits"]+=1
        if enemy.spec.armor>=3:
            self.stats["armor"]["effective"]+=effective
            self.stats["armor"]["comparable_raw"]+=(effective*raw+landed-1)//landed
        if enemy.hp==0:
            trace["kills"]+=1
            self.remove_enemy(enemy,second,tower.id)

    def tick(self,second,combat):
        if self.dead:
            return
        self.clock+=1
        if combat:
            self.second=second
            while self.arrival_cursor<len(self.arrivals) and self.arrivals[self.arrival_cursor].second==second:
                order=self.arrivals[self.arrival_cursor]
                self.arrival_cursor+=1
                x=f"w{self.wave:02}e{self.arrival_cursor:03}"
                enemy=battle.Enemy(x,order.unit,order.lane,self.case.spawns[order.lane],
                                   battle.ENEMIES[order.unit].hp*SCALE,branch=order.branch)
                self.enemies[x]=enemy
        economy.flow(self)
        target_lists=battle.opportunities(self) if combat else {}
        powered=economy.electricity(self,target_lists,combat)
        economy.process(self,powered)
        if combat:
            battle.fire(self,target_lists,powered,second)
            for enemy in list(self.enemies.values()):
                battle.contact(self,enemy,second)
                if self.dead:
                    break

    def run_first(self):
        for _ in range(PEACE_SECONDS):
            self.tick(0,False)
        for second in range(1,HALF_SECONDS+1):
            self.tick(second,True)

    def finish(self):
        for second in range(HALF_SECONDS+1,2*HALF_SECONDS+1):
            self.tick(second,True)
        # Survivors withdraw at the deadline. Preserve their final state for the debrief.
        survivors=[{"id":e.id,"kind":e.kind,"lane":e.lane,"hp":e.hp} for e in self.enemies.values()]
        pending=Counter(order.unit for order in self.arrivals[self.arrival_cursor:])
        unresolved=Counter(e["kind"] for e in survivors)+pending
        clear=not self.dead and not unresolved
        report={"wave":self.wave,"seconds_fought":self.second,"cold":self.cold,"clear":clear,
                "core_hp":self.core.hp,"core_health_before":self.head_hp,
                "unresolved":dict(unresolved),"surviving_contacts":survivors,"unspawned_hostiles":dict(pending),
                "planned_hostile_hp":sum(ENEMIES[order.unit].hp*SCALE for order in self.arrivals),
                "radar":self.current_radar,
                "build":self.costs.record(),"emergency":self.emergency.record(),
                "micro":self.micro,"ore_left":{k:o.remaining for k,o in self.layout.deposits.items()},
                **self.stats}
        self.waves.append(report)
        self.enemies.clear()
        return report

    def serial(self):
        blocks=[asdict(b) for b in self.layout.blocks.values()]
        routes=[{"id":r.id,"kind":r.kind,"material":r.material,"source":r.source,"target":r.target,
                 "endpoints":[r.source_at,r.target_at],"cells":r.cells,"shared":r.shared,
                 "broken":sorted(r.broken),"in_transit":r.in_transit,"priority":r.priority,
                 "last_sent":r.last_sent,"last_delivered":r.last_delivered}
                for r in self.layout.routes.values()]
        return {"wave":self.wave,"second":self.second,"clock":self.clock,"core":self.core.hp,
                "blocks":blocks,"routes":routes,"ore":{k:o.remaining for k,o in self.layout.deposits.items()},
                "edges":sorted(self.layout.links),"breakers":sorted(self.layout.open_breakers),
                "dead":self.dead,"enemies":[asdict(e) for e in self.enemies.values()],
                "route_hull":[[kind,xy,hp] for (kind,xy),hp in sorted(self.tile_damage.items())]}

    def book(self):
        return {"case":self.case.identity,"waves":self.waves,"state":self.serial(),
                "autopsies":self.autopsy,"timeline":self.snapshots}

    def state_digest(self):
        return digest({"layout":self.serial(),"reports":self.waves,
                       "active_stats":self.stats if self.enemies or self.second==30 else {},
                       "micro":self.micro,"adaptation":self.reaction})
