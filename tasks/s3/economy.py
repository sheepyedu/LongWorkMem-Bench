"""Scheduled packet flow, power components and resource transformations."""

from collections import defaultdict

from .layout import capacity, put, qty, take
from .rules import (BATTERY_ENERGY, BATTERY_RATE, DRILL_BOOST, DRILL_COOLANT,
                    GENERATORS, MINE_RATES, PUMP_RATE, RECIPES, SCALE, STORM_POWER,
                    STORM_WATER)


def tile_channels(layout,lane,cell):
    building=layout.occupied.get(cell)
    if lane.kind!="FLUID_PIPE" and building and layout.blocks[building].kind=="ROUTER_JUNC":
        axis=layout.axis(lane.cells,cell)
        # A turn or a one-tile passage can compete with either track.
        return tuple((cell,lane.kind,track) for track in ((axis,) if axis else ("H","V")))
    return ((cell,lane.kind),)


def transport_channels(layout,lane):
    if not lane.cells:
        return ((lane.source,lane.target,lane.kind),)
    return tuple(channel for cell in lane.cells for channel in tile_channels(layout,lane,cell))


def flow(world):
    groups = defaultdict(list)
    outlet_budget={}
    active=(lane for lane in world.layout.routes.values() if lane.id in world.valid_routes)
    for lane in sorted(active,key=lambda r:(r.priority,r.last_delivered,r.id)):
        target = world.layout.blocks.get(lane.target)
        source = world.layout.blocks.get(lane.source)
        retained = []
        speed = lane.rate * STORM_WATER // SCALE if lane.material=="water" and world.cold else lane.rate
        trace = world.metric("routes", lane.id)
        outlet=(tile_channels(world.layout,lane,lane.cells[-1]) if lane.cells else
                ((lane.source,lane.target,lane.kind),))
        for due, lots in lane.in_transit:
            if due > world.clock:
                retained.append((due,lots))
                continue
            can_accept=min(max(0,capacity(target,lane.material)),
                           *(outlet_budget.setdefault(channel,speed) for channel in outlet))
            if not can_accept:
                retained.append((due,lots))
                continue
            delivered={}
            for origin, amount in lots.items():
                moved=min(amount,can_accept)
                if moved:
                    delivered[origin]=moved
                    lots[origin]-=moved
                    can_accept-=moved
                    if target.id=="core":
                        world.stats["stock_delivered"][f"{lane.material}:{origin}"] += moved
            put(target.stock,lane.material,delivered)
            if delivered:
                lane.last_delivered=world.clock
                moved_total=sum(delivered.values())
                trace["delivered"]+=moved_total
                for channel in outlet:
                    outlet_budget[channel]-=moved_total
            if any(lots.values()):
                retained.append((due,lots))
        lane.in_transit=retained
        groups[lane.priority].append((lane,source,target,speed))
    # Lower ranks serve first across sources. The least recently served route
    # leads among ties, regardless of unrelated routes elsewhere on the map.
    junction_budget={}
    belt_budget={}
    for _,candidates in sorted(groups.items()):
        candidates.sort(key=lambda entry:(entry[0].last_sent,entry[0].id))
        for lane,source,target,speed in candidates:
            trace = world.metric("routes",lane.id)
            trace["seconds"] += 1
            carry=sum(sum(lots.values()) for _,lots in lane.in_transit)
            backlog=max(0,speed * (lane.delay + 1)-carry)
            available=qty(source.stock,lane.material)
            rate=min(speed,available,backlog,max(0,capacity(target,lane.material)-carry))
            if rate:
                channels=transport_channels(world.layout,lane)
                rate=min(rate,*(belt_budget.setdefault(ch,speed) for ch in channels))
            if source.spec.family=="junction":
                rate=min(rate,junction_budget.setdefault(source.id,11*SCALE))
                junction_budget[source.id]-=rate
            if rate:
                for ch in channels:
                    belt_budget[ch]-=rate
                lots=take(source.stock,lane.material,rate)
                lane.in_transit.append((world.clock+lane.delay,lots))
                lane.last_sent=world.clock
                trace["sent"]+=rate
                if source.id=="core":
                    for origin,amount in lots.items():
                        world.stats["stock_dispatched"][f"{lane.material}:{origin}"]+=amount
            trace["peak_permille"]=max(trace["peak_permille"],rate*SCALE//speed)
            if rate>=speed:
                trace["saturated_s"]+=1
            if available>rate and rate<speed:
                trace["backpressure_s"]+=1


def demand(world,b,targets,include_interrupted=False):
    if not include_interrupted and (not b.enabled or b.grid in world.layout.open_breakers):
        return 0
    rated=b.spec.power
    if rated==0:
        return 0
    if b.spec.family=="tower" and not targets.get(b.id):
        return 0
    if b.kind in RECIPES:
        inputs, output, amount, _ = RECIPES[b.kind]
        if capacity(b,output)<amount*SCALE or any(qty(b.stock,k)<n*SCALE for k,n in inputs.items()):
            return 0
    if b.kind=="WATER_PUMP" and capacity(b,"water") < PUMP_RATE//2:
        return 0
    if b.kind=="MEND_PROJECTOR":
        close=world.near_repair(b)
        if not any(item.hp<item.spec.hp*SCALE for item in close):
            return 0
        if b.overdrive > world.clock:
            rated*=2
    return rated * (STORM_POWER if world.cold and b.spec.family!="tower" else SCALE)


def gen_cap(block):
    if not block.enabled:
        return 0
    rating,inputs=GENERATORS[block.kind]
    fraction=min(SCALE,*(qty(block.stock,item)*SCALE//need for item,need in inputs.items()))
    return rating*fraction


def electricity(world, targets, combat):
    powered={}
    panel=[]
    for group in world.components:
        prefix=next((b.grid for b in group if b.grid),"unwired")
        circuit=f"{prefix}/{group[0].id}"
        watts={b.id:demand(world,b,targets) for b in group}
        requested=sum(watts.values())
        interrupted=sum(demand(world,b,targets,include_interrupted=True) for b in group
                        if b.spec.family in ("tower","repair","pump")
                        and (not b.enabled or b.grid in world.layout.open_breakers))
        batteries=[b for b in group if b.kind=="BATTERY" and b.enabled and b.grid not in world.layout.open_breakers]
        gens=[(b,gen_cap(b)) for b in group
              if b.kind in GENERATORS and b.grid not in world.layout.open_breakers]
        firm=sum(amount for _,amount in gens)
        charge_room=sum(min(BATTERY_RATE,BATTERY_ENERGY-b.energy) for b in batteries)
        requested_generation=min(firm,requested+charge_room)
        left=requested_generation
        for b,available in gens:
            use=min(left,available)
            if use:
                rating,inputs=GENERATORS[b.kind]
                for item,need in inputs.items():
                    world.use(b,item,(need*use+rating*SCALE-1)//(rating*SCALE),"generation")
                left-=use
        balance=requested_generation-requested
        for battery in batteries:
            if balance>=0:
                stored=min(balance,BATTERY_RATE,BATTERY_ENERGY-battery.energy)
                battery.energy+=stored
                balance-=stored
            else:
                released=min(-balance,BATTERY_RATE,battery.energy)
                battery.energy-=released
                balance+=released
        served=requested+min(0,balance)
        ratio=served*SCALE//requested if requested else SCALE
        for b in group:
            if watts[b.id]:
                powered[b.id]=ratio
        if combat or world.cold:
            trace=world.metric("power",circuit)
            trace["requested"]+=requested
            trace["served"]+=served
            if interrupted:
                trace["interrupted_critical"]+=interrupted
            trace["load_s"]+=bool(requested)
            trace["low_s"]+=bool(requested and ratio<980)
            required=requested+interrupted
            trace["low_streak_s"] = trace["low_streak_s"]+1 if required and served*4<3*required else 0
            trace["worst_streak_s"]=max(trace["worst_streak_s"],trace["low_streak_s"])
        panel.append({"id":circuit,"demand":requested,"unbuffered_supply":firm,"actual":served,
                      "ratio":ratio,"interrupted_critical":interrupted,
                      "stored":sum(b.energy for b in batteries),"members":[b.id for b in group]})
    world.power_panel=panel
    return powered


def process(world,powered):
    for b in world.layout.blocks.values():
        if not b.enabled or b.grid in world.layout.open_breakers:
            continue
        factor = powered.get(b.id,0) if b.spec.power else SCALE
        if b.kind in MINE_RATES:
            deposit=world.layout.deposits[b.ore]
            ore=deposit.material
            possible=min(deposit.remaining,capacity(b,ore))
            if possible<=0:
                continue
            cool=qty(b.stock,"water")>=DRILL_COOLANT
            rate=MINE_RATES[b.kind]*(DRILL_BOOST if cool else SCALE)//SCALE
            extracted=min(possible,rate)
            if cool and extracted>MINE_RATES[b.kind]:
                world.use(b,"water",DRILL_COOLANT,"mining_coolant")
            deposit.remaining-=extracted
            put(b.stock,ore,{deposit.zone:extracted})
            world.stats["mined"][f"{ore}:{deposit.zone}"]+=extracted
            world.stats["by_deposit"][deposit.id]+=extracted
            world.metric("industry",b.id)["output"]+=extracted
        elif b.kind=="WATER_PUMP" and factor:
            extracted=max(0,min(capacity(b,"water"),PUMP_RATE*factor//SCALE))
            put(b.stock,"water",{"made":extracted})
            world.metric("industry",b.id)["output"]+=extracted
        elif b.kind in RECIPES:
            inputs,product,amount,seconds=RECIPES[b.kind]
            possible=min(qty(b.stock,k)//(n*SCALE) for k,n in inputs.items())
            space=capacity(b,product)//(amount*SCALE)
            if possible<=0 or space<=0:
                continue
            b.warmup+=factor
            rounds=min(b.warmup//seconds,possible,space)
            if rounds:
                b.warmup-=rounds*seconds
                for item,count in inputs.items():
                    world.use(b,item,count*rounds*SCALE,"processing")
                put(b.stock,product,{"made":amount*rounds*SCALE})
                world.stats["crafted"][product]+=amount*rounds*SCALE
                world.metric("industry",b.id)["output"]+=amount*rounds*SCALE
        elif b.kind=="MEND_PROJECTOR" and factor:
            boost=2 if b.overdrive>world.clock else 1
            for target in world.near_repair(b):
                missing=target.spec.hp*SCALE-target.hp
                heal=min(missing,target.spec.hp*25*factor*boost//SCALE)
                if heal:
                    target.hp+=heal
                    world.metric("repairs",b.id)[target.id]+=heal
