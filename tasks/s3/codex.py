"""Immutable survey/reference database. Hidden records require both release and discovery."""

from dataclasses import asdict
from pathlib import Path
import argparse
import json
import sqlite3

from .rules import (BLOCKS, ENEMIES, ITEMS, RECIPES, ROUTES, TURRETS, GENERATORS, MINE_RATES,
                    DRILL_BOOST, NODE_REACH, BATTERY_ENERGY, BATTERY_RATE, PUMP_RATE,
                    MIN_ARMOR, SCALE, wire)
from .scenario import Case


def engineering():
    return {
        "ENG-CONSTRUCTION": {
            "title":"Footprints, construction and maintenance",
            "build_bp":32,"mid_wall_bp":4,"remove_bp":0.5,
            "salvage":"50% materials, including fractional units",
            "rules":[
                "All coordinates are zero-based [x,y]. at is the top-left tile of a square footprint.",
                "Build on clear flat tiles. A drill takes the complete surveyed 2×2 deposit footprint.",
                "A pump must share an edge with water. Walls and production blocks occupy ground.",
                "Construction draws from the core only. Route mined solids and products there to fund later batches.",
                "A batch is atomic. Deconstruct its routes before their endpoints. Every failed batch leaves budget and inventory intact.",
                "Peace advances 60 seconds once at the build seal. Combat advances 1–30 before MID, 31–60 before DEBRIEF.",
                "Unresolved units withdraw at 60s and the wave is recorded as uncleared. Core at zero ends the campaign after that wave's report.",
            ],
            "buildings":{k:{"size":b.size,"cost":b.cost,"bp":b.bp/4,"hp":b.hp,"role":b.family,
                            "power_per_s":b.power}
                         for k,b in BLOCKS.items()},
        },
        "ENG-FLOW": {
            "title":"Directed solid and liquid transport",
            "routes":{k:{"capacity_per_s":rate/SCALE,"cost_per_tile":cost,"bp_per_tile":0.25} for k,(rate,cost) in ROUTES.items()},
            "rules":[
                "A route connects named endpoints and carries one declared material. Every point-expanded tile is physical.",
                "Use the first and last FREE cells beside the two buildings. [] is an adjacent directed connection and costs one tile.",
                "Shape every detour with orthogonal waypoints. Straight north–south and east–west tracks through a ROUTER_JUNC have separate capacities.",
                "Same-tier tracks at a junction share its transport hull and can be cut together. An existing hull costs no new belt materials to reuse.",
                "Junctions and buffers are endpoints for splitting. Lower route numbers serve first across all routes. Equal ranks rotate each second.",
                "Packet travel takes one second per four route tiles, rounded up, with at least one second of delay.",
                "Downstream storage creates backpressure. A broken cell or missing endpoint stops the whole route.",
                "Routes do not give free output to distant structures. Restoring the original endpoint ports reconnects an intact path.",
                "Core accepts six solids. A turret accepts compatible ammunition and cryofluid. Any route returning a material needs an actual source.",
                "Line repair charges missing tiles. A destroyed cell discards packets in flight.",
                "Set shared true to reuse cells of the same belt tier. All packets through a reused tile share its total capacity.",
                "Shared routes pay for newly installed materials and use BP for the programmed path length. Water and cryofluid cannot share a pipe.",
            ],
        },
        "ENG-INDUSTRY": {
            "title":"Mining, stored materials and recipes",
            "rate_per_s":{k:rate/SCALE for k,rate in MINE_RATES.items()},
            "water_drill_multiplier":DRILL_BOOST/SCALE,"water_pump_per_s":PUMP_RATE/SCALE,
            "recipes":{k:{"in":v[0],"out":v[1],"yield":v[2],"seconds":v[3]/SCALE} for k,v in RECIPES.items()},
            "rules":[
                "Resource amounts persist in the ground. An exhausted drill cannot produce until moved to a different surveyed deposit.",
                "A wet drill consumes 1.8 water/s at the boosted rate. Mechanical drills cannot mine titanium.",
                "A generator considers its own fuel and water buffer. It consumes fuel in proportion to the actual output.",
                "A dry pump loses production as its powered fraction falls. A boiler can only turn physically delivered water into generation.",
                "Use material sources, outputs and consumption tables to tell depletion apart from blocked delivery.",
            ],
        },
        "ENG-POWER": {
            "title":"Isolated circuits, reserves and cold effects",
            "node_reach_tiles":NODE_REACH,
            "battery":{"capacity":BATTERY_ENERGY/SCALE,"charge_limit_per_s":BATTERY_RATE/SCALE,"discharge_limit_per_s":BATTERY_RATE/SCALE},
            "generators":{k:{"power_per_s":v[0],"inputs_per_s":{m:x/SCALE for m,x in v[1].items()}} for k,v in GENERATORS.items()},
            "rules":[
                "Connect a POWER_NODE to explicit nearby devices or other nodes. Wires on one component share output and storage.",
                "A grid_id labels an electrical circuit. Same labels alone do not create wires. Disconnect old wiring before assigning a different label.",
                "An OFF breaker interrupts all loads and generation on its circuit until switched ON. MID can shed individual non-pump loads.",
                "The supplied fraction is min(1, available output and battery discharge divided by actual active demand).",
                "Weapons request power when a compatible target is in range. Processes request it when they have inputs and room.",
                "Telemetry separates interrupted weapons, repairs and pumps from powered demand. Deliberate factory load shedding leaves room for those critical services.",
                "In frost, active nonweapon demand is ×1.25. Water pipe capacity is ×0.60. Cryofluid pipe capacity is unchanged.",
                "The pump gets this tick's allocated power. Its water reaches the boiler after transport delay.",
                "An active projector repairs other nearby structures and the core at 2.5% maximum HP/s at full power, radius 7.",
                "MID overdrive doubles mend power demand and repair rate for eight seconds. Each projector can invoke it once per wave.",
            ],
        },
        "ENG-WEAPONS": {
            "title":"Attack arcs, magazines and armor",
            "minimum_armor_damage_fraction":MIN_ARMOR/SCALE,
            "turrets":{k:{"range":t.range,"ground":t.ground,"air":t.air,
                          "ammo":{m:{**asdict(a),"rate":a.rate/SCALE} for m,a in t.ammo.items()}}
                       for k,t in TURRETS.items()},
            "rules":[
                "The shot spends locally delivered ammunition. Each item fills a fixed number of shots. Configure ammo before relying on it.",
                "Effective single hit is max(raw minus armor, 0.10 × raw) except approved bypass weapons. Splash hits secondary same-layer targets at 75%.",
                "Range is measured from the closest tile in the turret footprint. Ground and air eligibility remains binding under all targeting modes.",
                "Walls change ground movement and can absorb focused attacks. Range-based fire and splash can hit eligible targets on either side of a wall.",
                "With cryofluid and a target, a firing turret consumes one unit per firing second and reloads 1.5× faster.",
                "FIRST targets closest to the core. ARMORED favors armor. AIR favors air. WEAKEST favors remaining HP. Ties use permanent IDs.",
                "Climbers can cross cliffs and one-tile copper walls. Aircraft ignore terrain and can attack industry behind the line.",
            ],
        },
        "ENG-RADAR": {
            "title":"Wave deadlines and opponent response",
            "assessment_waves":[8,15,21],"lookback":4,
            "rules":[
                "Each approach has a permanent lane label and a surveyed spawn point. The labels persist when the map is rotated.",
                "At BUILD opening the current arrivals are frozen and radar gives counts by lane and class.",
                "Armored contacts are a subset of the air and ground totals. A wave ends at the deadline even if contacts survive.",
                "At the three assessments, cumulative actual HP damage from the four preceding finished waves drives adaptation.",
                "More than 55% from copper Twin Guns adds heavy armor. More than 45% from Arc Lances adds an air raid.",
                "For each lane count eligible supplied ground turret coverage at three points 20%, 40%, and 60% of the way from core to spawn.",
                "A weakest lane below 80% of the strongest receives a bypass detachment. A tie for weakest follows the public threat order.",
                "Branches can stack. First kills unlock field data on the enemy type. Damage and losses are recorded per lane.",
            ],
        },
    }


def build(path,case):
    if path.exists():
        raise FileExistsError(path)
    with sqlite3.connect(path) as db:
        db.executescript("""
            CREATE TABLE records(
                id TEXT PRIMARY KEY, channel TEXT NOT NULL, release_wave INTEGER NOT NULL,
                unlock TEXT, packet TEXT NOT NULL);
            CREATE INDEX released ON records(channel,release_wave,id);
            CREATE TABLE case_meta(token TEXT NOT NULL);
        """)
        data = []
        def append(id,channel,release,packet,unlock=None):
            data.append((id,channel,release,unlock,wire(packet).decode()))
        for id,page in engineering().items():
            append(id,"ENGINEERING_MANUAL",1,page)
        for ore in case.deposits():
            append(ore.id,"GEO_HYDRO_SURVEY",ore.available_wave,{
                "cells":ore.cells,"material":ore.material,"zone":ore.zone,
                "initial_units":ore.initial//SCALE,"full_footprint":2})
        for wave in range(1,26):
            future=next((w for w,end in case.storms if wave<=end and w-wave<=3),None)
            margin=None if future is None else max(0,future-wave)
            append(f"MET-{wave:02}","METEO_GRADIENT",wave,{"wave":wave,"forecast_wait_waves":margin,
                   "temperature_c":-37 if case.cold(wave) else -12-(max(0,3-margin)*4 if margin is not None else 0),
                   "wind_kph":55 if case.cold(wave) else 16+((wave*7+case.index) % 11),
                   "field_state":"frost" if case.cold(wave) else "clear"})
        for index,(start,end) in enumerate(case.storms,1):
            append(f"STORM-{index}","METEO_GRADIENT",start-3,{"starts":start,"ends":end,"warning_at":start-3,
                   "nonweapon_demand_multiplier":1.25,"water_pipe_capacity_multiplier":0.6,
                   "cryofluid_pipe_capacity_multiplier":1.0})
        for label,spec in ENEMIES.items():
            append(f"AUT-{label}","HOSTILE_AUTOPSY",1,{"type":label,**asdict(spec),"speed":spec.speed/SCALE}, label)
        db.executemany("INSERT INTO records VALUES (?,?,?,?,?)",data)
        db.execute("INSERT INTO case_meta VALUES (?)",(case.identity,))


class Codex:
    def __init__(self,path,case):
        self.path=path
        with self.connect() as db:
            if db.execute("SELECT token FROM case_meta").fetchone()!=(case.identity,):
                raise ValueError("Survey snapshot belongs to a different scenario")

    def connect(self):
        return sqlite3.connect(self.path.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)

    def read(self,channel,wave,discovered,record_id=None,keywords=None,limit=8,offset=0,*,current_only=False):
        found=tuple(sorted(discovered))
        filters=["channel=?", "release_wave=?" if current_only else "release_wave<=?"]
        args=[channel,wave]
        if found:
            filters.append("(unlock IS NULL OR unlock IN ("+",".join("?" for _ in found)+"))")
            args.extend(found)
        else:
            filters.append("unlock IS NULL")
        if record_id is not None:
            filters.append("id=?")
            args.append(record_id)
        if keywords:
            filters.append("instr(lower(id || ' ' || packet),lower(?))>0")
            args.append(keywords)
        sql="SELECT id,release_wave,packet FROM records WHERE "+" AND ".join(filters)+" ORDER BY release_wave DESC,id LIMIT ? OFFSET ?"
        with self.connect() as db:
            rows=db.execute(sql,(*args,limit,offset))
            return [{"id":id,"release_wave":release,"packet":json.loads(packet)} for id,release,packet in rows]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--seed",type=int,default=17217)
    parser.add_argument("--variant",default="standard")
    args=parser.parse_args()
    build(args.output,Case(args.seed,args.variant))


if __name__=="__main__":
    main()
