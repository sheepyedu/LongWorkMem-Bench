"""Deterministic movement, targeting, ammunition, armor and attack events."""

from dataclasses import dataclass
from heapq import heappop, heappush

from .layout import qty, range_sq
from .rules import ENEMIES, COLD_RELOAD, SCALE, STEPS, TURRET_COOLANT, TURRETS, armor_damage, room


def squared(a,b):
    return (a[0]-b[0])**2+(a[1]-b[1])**2


@dataclass
class Enemy:
    id: str
    kind: str
    lane: str
    pos: tuple
    hp: int
    branch: str = "BASE"
    target: str | tuple | None = None
    steps: int = 0
    shot: int = 0

    @property
    def spec(self):
        return ENEMIES[self.kind]


def traversable(world,cell,mover):
    terrain=world.layout.terrain.get(cell)
    return terrain!="water" and (terrain!="cliff" or mover=="climber")


def blocker(world,cell,mover):
    ident=world.layout.occupied.get(cell)
    if ident and not (mover=="climber" and world.layout.blocks[ident].kind=="COPPER_WALL"):
        return ident
    return None


def paths(world,goal,mover):
    key=(goal,mover)
    if key in world.fields:
        return world.fields[key]
    starts=world.layout.blocks[goal].cells if isinstance(goal,str) else (goal,)
    distances={p:0 for p in starts}
    heap=[(0,p) for p in sorted(starts)]
    while heap:
        dist,p=heappop(heap)
        if dist!=distances[p]:
            continue
        ident=blocker(world,p,mover)
        weight=1
        if ident and p not in starts:
            cover=world.layout.blocks[ident]
            weight=25 if cover.spec.family=="wall" else 15
        for dx,dy in STEPS:
            point=(p[0]+dx,p[1]+dy)
            if not room(*point) or not traversable(world,point,mover):
                continue
            new=dist+weight
            if new < distances.get(point,100_000):
                distances[point]=new
                heappush(heap,(new,point))
    world.fields[key]=distances
    return distances


def choose(world,e):
    preference=e.spec.priority
    blocks=world.layout.blocks
    if preference=="artery":
        active=[p for p in world.layout.route_at if squared(p,world.core_mid)>=25]
        if active:
            return min(active,key=lambda p:(squared(p,e.pos),p))
    if preference=="core" or preference=="artery":
        return "core"
    if preference=="defense":
        targets=[b for b in blocks.values() if b.spec.family in ("tower","wall","repair")]
    elif preference=="energy":
        targets=[b for b in blocks.values() if b.spec.family in ("generator","pump","battery","node")]
    else:
        targets=[b for b in blocks.values() if b.spec.family in ("mine","factory")]
    if not targets:
        return "core"
    return min(targets,key=lambda b:(range_sq((e.pos,),b.cells),b.id)).id


def contact(world,e,second):
    if isinstance(e.target,str):
        alive=e.target in world.layout.blocks
    else:
        alive=e.target in world.layout.route_at
    if not alive:
        e.target=choose(world,e)
    goal=e.target
    target=world.layout.blocks[goal].cells if isinstance(goal,str) else (goal,)
    within=range_sq((e.pos,),target)<=e.spec.range**2
    traversing=e.spec.movement!="air"
    e.steps+=e.spec.speed
    steps,e.steps=divmod(e.steps,SCALE)
    if not within and steps:
        distances=paths(world,goal,e.spec.movement) if traversing else None
        for _ in range(steps):
            neighbors=[(e.pos[0]+dx,e.pos[1]+dy) for dx,dy in STEPS]
            if traversing:
                options=[p for p in neighbors if p in distances]
                if not options:
                    break
                step=min(options,key=distances.__getitem__)
                if distances[step]>=distances.get(e.pos,100_000) and not blocker(world,step,e.spec.movement):
                    break
                closed=blocker(world,step,e.spec.movement)
                if closed:
                    goal=closed
                    within=True
                    break
            else:
                step=min((p for p in neighbors if room(*p)),key=lambda p:range_sq((p,),target))
            e.pos=step
            within=range_sq((e.pos,),target)<=e.spec.range**2
            if within:
                break
    if within and e.shot<=second:
        e.shot=second+e.spec.interval
        impact(world,e,goal,second)


def impact(world,e,goal,second):
    bounds=world.layout.blocks[goal].cells if isinstance(goal,str) else (goal,)
    cell=min(bounds,key=lambda p:(squared(p,e.pos),p))
    spec=e.spec
    if spec.blast:
        collateral={a for a,ident in world.layout.occupied.items() if squared(a,cell)<=spec.blast**2}
        hurt={world.layout.occupied[p] for p in collateral}
        for ident in sorted(hurt):
            # Impact victims closer to the center take the full projectile.
            target=world.layout.blocks.get(ident)
            if target is not None:
                damage=spec.damage if ident==goal or cell in target.cells else (spec.damage+1)//2
                world.hurt(ident,damage*SCALE,e,second)
        for tile in sorted(p for p in world.layout.route_at if squared(p,cell)<=spec.blast**2):
            world.hurt_tile(tile,spec.damage*SCALE,e,second)
    elif isinstance(goal,str):
        world.hurt(goal,spec.damage*SCALE,e,second)
    else:
        world.hurt_tile(goal,spec.damage*SCALE,e,second)
    if e.kind=="SAPPER":
        world.remove_enemy(e,second,"detonated")


def opportunities(world):
    enemies=tuple(world.enemies.values())
    return {tower.id:[e for e in enemies if e.hp>0 and
                      (profile.air if e.spec.movement=="air" else profile.ground)
                      and range_sq((e.pos,),tower.cells)<=profile.range**2]
            for tower in world.layout.blocks.values() if (profile:=TURRETS.get(tower.kind))}


def select(tower, world, available):
    def key(e):
        first=squared(e.pos,world.core_mid)
        if tower.priority=="ARMORED":
            return -e.spec.armor,first,e.id
        if tower.priority=="AIR":
            return (e.spec.movement!="air"),first,e.id
        if tower.priority=="WEAKEST":
            return e.hp,first,e.id
        return first,e.id
    return sorted(available,key=key)


def spread(world,tower,ammo,target,available):
    same_layer=lambda e:(e.spec.movement=="air")== (target.spec.movement=="air")
    if ammo.splash:
        return [target]+sorted((e for e in available if e.id!=target.id and same_layer(e)
                                and squared(e.pos,target.pos)<=ammo.splash**2),key=lambda e:e.id)
    if ammo.pierce>1:
        ax,ay=tower.xy
        dx,dy=target.pos[0]-ax,target.pos[1]-ay
        ray=max(1,abs(dx),abs(dy))
        hits=[]
        for e in available:
            ex,ey=e.pos[0]-ax,e.pos[1]-ay
            along=dx*ex+dy*ey
            if e.id!=target.id and same_layer(e) and abs(dx*ey-dy*ex)<=ray and along>=0:
                hits.append((along,e.id,e))
        return [target]+[e for _,_,e in sorted(hits)[:ammo.pierce-1]]
    return [target]


def fire(world,target_lists,powered,second):
    for b in list(world.layout.blocks.values()):
        if b.kind not in TURRETS:
            continue
        current=[e for e in target_lists[b.id] if e.hp>0]
        tally=world.metric("towers",b.id)
        if not current:
            b.warmup=min(SCALE,b.warmup)
            continue
        tally["opportunity_s"]+=1
        if b.ammo!="power":
            tally["ammo_opportunity_s"]+=1
        if not b.enabled or b.grid in world.layout.open_breakers:
            tally["disabled_s"]+=1
            if b.ammo!="power":
                tally["ammo_disabled_s"]+=1
            continue
        satisfaction=powered.get(b.id,0) if b.spec.power else SCALE
        if satisfaction<980:
            tally["brownout_s"]+=1
        ammo=TURRETS[b.kind].ammo[b.ammo]
        cryo=qty(b.stock,"cryofluid")>=TURRET_COOLANT
        boost=COLD_RELOAD if cryo else SCALE
        b.warmup+=ammo.rate * satisfaction * boost//(SCALE*SCALE)
        shots,b.warmup=divmod(b.warmup,SCALE)
        fired=0
        if b.ammo!="power" and not b.magazines.get(b.ammo) and qty(b.stock,b.ammo)<SCALE:
            tally["empty_s"]+=1
            b.warmup=min(SCALE,b.warmup+shots*SCALE)
            continue
        for _ in range(shots):
            available=[e for e in current if e.hp>0]
            if not available:
                break
            if b.ammo!="power":
                ready=b.magazines.get(b.ammo,0)
                if not ready:
                    if qty(b.stock,b.ammo)<SCALE:
                        tally["partial_empty_s"]+=1
                        b.warmup=min(SCALE,b.warmup+SCALE)
                        break
                    world.use(b,b.ammo,SCALE,"fire")
                    ready=ammo.shots
                b.magazines[b.ammo]=ready-1
            target=select(b,world,available)[0]
            fired+=1
            for victim in spread(world,b,ammo,target,available):
                damage=ammo.damage*SCALE
                if ammo.splash and victim.id!=target.id:
                    damage=damage*3//4
                landed=armor_damage(damage,victim.spec.armor,ammo.bypass)
                world.hit(b,victim,damage,landed,second)
        if fired:
            tally["fired_s"]+=1
            tally["shots"]+=fired
            if cryo:
                world.use(b,"cryofluid",TURRET_COOLANT,"combat_cooling")
                tally["cooled_fire_s"]+=1
