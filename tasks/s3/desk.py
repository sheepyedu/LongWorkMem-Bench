"""Time-gated public desk used by participants, policies and independent replay."""

from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
import threading

from . import codex
from .contract import TOOLS_PUBLIC, normalize
from .economy import gen_cap
from .engine import World
from .layout import RuleError, check, qty
from .rules import (BATTERY_RATE, BLOCKS, BUILD_BP, EMERGENCY_BP, ENEMIES, FLUIDS, GENERATORS,
                    ITEMS, SCALE, TURRETS, LEGACY_VERSION, VERSION, WAVES, digest, quadrant, unit, wire)
from .scenario import sector_layout
from .rules import SURVEY_ARCHIVE, SURVEY_PANEL, SURVEY_MEMORY, SURVEY_EDITIONS

PHASES=("W_BUILD","W_MID","W_DEBRIEF")
TERRAIN={"cliff":"#","water":"~","spawn_N":"N","spawn_C":"C","spawn_E":"E"}
MATERIAL={"copper":"c","coal":"k","sand":"s","titanium":"t"}
SYMBOL={"core":"C","mine":"D","pump":"P","junction":"+","stock":"S","factory":"F",
        "generator":"G","node":"n","battery":"B","wall":"W","repair":"M","tower":"T"}


def quantities(stock):
    return {k:unit(sum(values.values())) for k,values in sorted(stock.items()) if sum(values.values())}


def readable_counters(values, fields):
    return {id:{k:unit(v) if k in fields else v for k,v in obj.items()}
            for id,obj in sorted(values.items())}


def block_row(b):
    return {"id":b.id,"kind":b.kind,"at":b.xy,"size":b.spec.size,"hp":unit(b.hp),
            "capacity_hp":b.spec.hp,"inventory":quantities(b.stock),
            **({"ore_id":b.ore} if b.ore else {}),**({"grid":b.grid} if b.grid else {}),
            **({"ammo":b.ammo,"priority":b.priority,"magazine":b.magazines.get(b.ammo,0)} if b.ammo else {}),
            **({"enabled":False} if not b.enabled else {}),
            **({"energy":unit(b.energy)} if b.kind=="BATTERY" else {})}


def deposit_row(ore, drain=0):
    return {"id":ore.id,"cells":ore.cells,"material":ore.material,"zone":ore.zone,
            "remaining":unit(ore.remaining),"surveyed_wave":ore.available_wave,
            "estimated_waves_at_latest_use":round(ore.remaining/drain,2) if drain else None}


def ammunition_readback(world):
    active={}
    for lane in world.layout.routes.values():
        if lane.id in world.valid_routes and lane.material in ITEMS:
            active.setdefault(lane.target,set()).add(lane.material)
    warnings=[]
    for b in world.layout.blocks.values():
        supplied=active.get(b.id,set())
        if b.ammo not in (None,"power") and supplied and b.ammo not in supplied:
            warnings.append({"turret":b.id,"configured_ammo":b.ammo,"fed_ammo":sorted(supplied),
                             "issue":"Feed transports reserve ammunition. Configure an available ammo for firing."})
    return warnings


class Desk:
    def __init__(self,case,codex_path,journal=None, *, edition=VERSION):
        if edition not in (VERSION, LEGACY_VERSION, *SURVEY_EDITIONS):
            raise ValueError("Unsupported Iron Bastion edition")
        self.edition = edition
        self.current_map = edition in (SURVEY_PANEL, SURVEY_MEMORY)
        self.current_records = edition in (SURVEY_ARCHIVE, SURVEY_MEMORY)
        self.world=World(case, legacy_cover=edition == LEGACY_VERSION)
        self.codex=codex.Codex(Path(codex_path),case)
        self.journal=Path(journal) if journal is not None else None
        self.window=0
        self.phase=None
        self.sealed=True
        self.finished=False
        self.receipts={}
        self.prev=digest({"edition":self.edition,"case":case.identity})
        self.pagebook={}
        self.trail=[]
        self.lock=threading.RLock()

    def append(self,event):
        if self.journal is not None:
            with self.journal.open("ab") as log:
                log.write(wire(event)+b"\n")

    def open(self):
        with self.lock:
            check(self.sealed and not self.finished,"There is no next window")
            self.window+=1
            self.phase=PHASES[(self.window-1)%3]
            wave=(self.window+2)//3
            if self.phase=="W_BUILD":
                self.world.begin(wave)
            self.trail=[]
            self.sealed=False
            result=self.status()
            row = {"type":"handover","window":self.window,"result_sha256":digest(result)}
            if self.edition != LEGACY_VERSION:
                row["edition"] = self.edition
            self.append(row)
            return result

    def show_coordinates(self, ore):
        return ore.available_wave <= self.world.wave and (
            not self.current_map or ore.available_wave == self.world.wave
        )

    def status(self):
        w=self.world
        recent=w.waves[-1] if w.waves else None
        mine_rows=[deposit_row(o,recent["by_deposit"].get(o.id,0) if recent else 0)
                   for o in w.layout.deposits.values() if o.available_wave<=w.wave]
        if self.current_map:
            for row in mine_rows:
                if row["surveyed_wave"] != w.wave:
                    del row["cells"]
        stock={k:unit(qty(w.core.stock,k)) for k in ITEMS}
        result={"window":self.window,"wave":w.wave,"phase":self.phase,"edition":self.edition,
                "goal":"Defend the core through the campaign and sustain mining, production, power and ammunition.",
                "core":{"at":w.core.xy,"hp":unit(w.core.hp),"max_hp":w.core.spec.hp},
                "current_radar":w.current_radar,"storm_now":w.cold,"stock":stock,
                "forecast":self.codex.read("METEO_GRADIENT",w.wave,(),f"MET-{w.wave:02}"),
                "visible_deposits":mine_rows,"live_buildings":len(w.layout.blocks),
                "route_status":{"active":len(w.valid_routes),"installed":len(w.layout.routes)},
                "open_breakers":sorted(w.layout.open_breakers),
                "notes_pages":sorted(self.pagebook),"locked":w.dead}
        if self.edition in SURVEY_EDITIONS:
            result["survey_access"] = {
                "map_coordinates": "release wave only" if self.current_map else "all released",
                "survey_archive": "release wave only" if self.current_records else "all released",
                "settled_reports": "current debrief only" if self.current_records else "all settled",
            }
        if self.phase=="W_BUILD":
            result["remaining_bp"]=(BUILD_BP-w.costs.bp)/4
            result["operation"]="Inspect the relevant sectors and stage any necessary construction or rewiring before sealing."
            if recent and not self.current_records:
                result["last_wave"]=self.overview(recent)
        elif self.phase=="W_MID":
            result["remaining_emergency_bp"]=(EMERGENCY_BP-w.emergency.bp)/4
            result["operation"]="Inspect live threats and address current priorities, dangerous load or breaches before sealing."
            result["battle_second"]=w.second
            pending=w.arrivals[w.arrival_cursor:]
            result["battle_contacts"]={"arrived":w.arrival_cursor,"live":len(w.enemies),"pending":len(pending)}
            if not w.enemies and not pending:
                result["operation"]="All arrivals for this wave are resolved. Check physical damage or logistics before sealing."
            result["at_risk"]=[block_row(b) for b in w.layout.blocks.values() if b.hp*10<3*b.spec.hp*SCALE]
            route_events={}
            for row in w.stats["route_damage"]:
                route_events.setdefault(row["id"],set()).add(row["cause"])
            result["cut_routes"]=[{"id":r.id,"missing_tiles":sorted(r.broken),
                                   "damage_observed":sorted(route_events.get(r.id,()))}
                                  for r in w.layout.routes.values() if r.id not in w.valid_routes]
            result["deficit_circuits"]=[self.grid_row(row) for row in w.power_panel
                                       if row["interrupted_critical"] or (row["demand"] and row["ratio"]<980)]
            result["enemy_targets"]=[self.enemy_row(e) for e in w.enemies.values()]
            result["ammo_warnings"]=[{"id":b.id,"ammo":b.ammo,"remaining":qty(b.stock,b.ammo)/SCALE,
                                     "magazine":b.magazines.get(b.ammo,0),"empty_seconds":w.stats["towers"].get(b.id,{}).get("empty_s",0)}
                                    for b in w.layout.blocks.values() if b.ammo not in (None,"power")
                                    and qty(b.stock,b.ammo)<5*SCALE]
        elif recent:
            result["operation"]="Inspect the settled wave, retain time-sensitive plans in your notebook and seal the debrief."
            result["review"]=self.overview(recent)
            result["new_autopsies"]=[{"type":key,"record_id":f"AUT-{key}"}
                                     for key,first in sorted(w.autopsy.items()) if first==w.wave]
        return result

    def call(self,tool,args):
        with self.lock:
            try:
                check(tool in TOOLS_PUBLIC,"Unknown public operation")
                check(not self.sealed,"This window is sealed; wait for the next handover")
                values=normalize(args,TOOLS_PUBLIC[tool][1])
                result=getattr(self,tool)(**values)
            except RuleError as problem:
                result={"error":str(problem),"window":self.window}
            response=digest(result)
            if not self.sealed and tool!="commit_window":
                self.trail.append([tool,digest(args),response])
            if self.journal is not None:
                self.append({"type":"call","window":self.window,"tool":tool,"args":args,"result_sha256":response})
            return result

    @staticmethod
    def grid_row(row):
        return {**row,"ratio":unit(row["ratio"]),"demand":unit(row["demand"]),
                "unbuffered_supply":unit(row["unbuffered_supply"]),"actual":unit(row["actual"]),
                "interrupted_critical":unit(row["interrupted_critical"]),
                "stored":unit(row["stored"])}

    def enemy_row(self,e):
        return {"id":e.id,"type":e.kind,"lane":e.lane,"at":e.pos,"remaining_hp":unit(e.hp),"target":e.target,
                "movement":e.spec.movement}

    def inspect_sector(self,sectors=None,layers=None,status=True):
        w=self.world
        layers=tuple(dict.fromkeys(layers or ("terrain","structures")))
        results=[]
        for sector in tuple(dict.fromkeys(sectors or ())):
            payload={"sector":sector}
            if "terrain" in layers:
                terrain={p:TERRAIN[key] for p,key in w.layout.terrain.items()}
                visible=[o for o in w.layout.deposits.values() if self.show_coordinates(o)
                         and any(quadrant(*p)==sector for p in o.cells)]
                terrain.update((p,MATERIAL[o.material]) for o in visible for p in o.cells)
                payload["terrain"]=sector_layout(terrain,sector)
                payload["deposits"]=[deposit_row(o) for o in visible]
            if "structures" in layers:
                material={cell:SYMBOL[b.spec.family] for b in w.layout.blocks.values() for cell in b.cells}
                payload["structures"]=sector_layout(material,sector)
                payload["objects"]=[block_row(b) for b in w.layout.blocks.values() if any(quadrant(*p)==sector for p in b.cells)]
            if "logistics" in layers:
                fields={}
                rows=[]
                for r in w.layout.routes.values():
                    cells=r.cells
                    source=w.layout.blocks.get(r.source)
                    target=w.layout.blocks.get(r.target)
                    endpoints=(r.source_at,r.target_at)
                    if not any(quadrant(*p)==sector for p in cells+endpoints):
                        continue
                    for p in cells:
                        mark="!" if p in r.broken else {"COPPER_BELT":"b","TITANIUM_BELT":"B","FLUID_PIPE":"p"}[r.kind]
                        fields[p]=mark if p not in fields else "+"
                    detail={"id":r.id,"kind":r.kind,"source":r.source,"target":r.target,"priority":r.priority,
                            "material":r.material,"shared":r.shared,"endpoints":endpoints,"tiles":[p for p in cells if quadrant(*p)==sector],
                            "straight":[[p,w.layout.axis(cells,p)] for p in cells if quadrant(*p)==sector
                                        and p not in r.broken and w.layout.axis(cells,p)],
                            "missing_tiles":sorted(r.broken),"active":r.id in w.valid_routes,
                            "peak_utilization":unit(w.stats["routes"].get(r.id,{}).get("peak_permille",0))}
                    rows.append(detail)
                payload["logistics"]=sector_layout(fields,sector)
                payload["routes"]=rows
            if "power" in layers:
                members={b.id for b in w.layout.blocks.values() if any(quadrant(*p)==sector for p in b.cells)}
                payload["power_links"]=[list(pair) for pair in sorted(w.layout.links) if members.intersection(pair)]
                payload["power_live"]=[self.grid_row(row) for row in w.power_panel if members.intersection(row["members"])]
            if "live_enemies" in layers:
                payload["live_enemies"]=[self.enemy_row(e) for e in w.enemies.values() if quadrant(*e.pos)==sector]
            results.append(payload)
        return {"status":self.status() if status else None,"sectors":results}

    @staticmethod
    def overview(r):
        unresolved={}
        if r["unresolved"]:
            unresolved={"surviving_contacts":[{**row,"hp":unit(row["hp"])} for row in r["surviving_contacts"]],
                        "unspawned_hostiles":r["unspawned_hostiles"]}
        return {"wave":r["wave"],"cleared":r["clear"],"cold":r["cold"],"core_hp":unit(r["core_hp"]),
                "core_damage":unit(sum(r["core_damage"].values())),"remaining_hostiles":r["unresolved"],
                "kills":dict(r["kills"]),"destroyed":[row["id"] for row in r["losses"]],
                "cut_routes":len(r["route_damage"]),
                "applied_damage":{k:unit(v) for k,v in r["damage_by"].items()},
                "stock_delivered":{k:unit(v) for k,v in r["stock_delivered"].items()},
                "stock_dispatched":{k:unit(v) for k,v in r["stock_dispatched"].items()},
                "mined":{k:unit(v) for k,v in r["mined"].items()},
                "industrial_output":{k:unit(v) for k,v in r["crafted"].items()},**unresolved}

    def wave_telemetry(self,wave=None,sections=None,limit=25,offset=0):
        reports=self.world.waves
        wave=wave or (reports[-1]["wave"] if reports else 0)
        if not wave or wave>len(reports) or (self.current_records and wave != self.world.wave):
            return {"wave":None,"sections":{}}
        r=reports[wave-1]
        result={"overview":self.overview(r),"sections":{}}
        def detail(rows):
            return {"total":len(rows),"offset":offset,"rows":rows[offset:offset+limit]}
        for section in dict.fromkeys(sections or ()):
            if section=="combat":
                value={"towers":readable_counters(r["towers"],{"damage","raw_damage"}),
                       "armor":{k:unit(v) for k,v in r["armor"].items()},
                       "reaction":r["radar"]["reaction"],"kills":detail(r["kills_log"])}
            elif section=="logistics":
                value={"routes":readable_counters(r["routes"],{"delivered","sent"}),
                       "cuts":detail(r["route_damage"])}
            elif section=="power":
                value=readable_counters(r["power"],{"requested","served","interrupted_critical"})
            elif section=="industry":
                value={"by_building":readable_counters(r["industry"],{"output"}),
                       "consumption":{k:unit(v) for k,v in r["supply"].items()},
                       "deposit_remaining":{k:unit(v) for k,v in r["ore_left"].items()
                                            if self.world.layout.deposits[k].available_wave<=self.world.wave}}
            elif section=="fortifications":
                value={"losses":r["losses"],"incoming":detail(r["incoming_hits"]),
                       "repairs":readable_counters(r["repairs"],set().union(*(v.keys() for v in r["repairs"].values())))}
            else:
                value={"build":r["build"],"emergency":r["emergency"],"tactics":r["micro"]}
            result["sections"][section]=value
        return result

    def query_codex(self,channel,record_id=None,keywords=None,limit=8,offset=0):
        w=self.world
        if channel=="HOSTILE_AUTOPSY" and record_id in ENEMIES:
            record_id=f"AUT-{record_id}"
        if channel=="RADAR_CONTACT":
            found=[{"id":f"RAD-{w.wave:02}","release_wave":w.wave,"packet":w.current_radar}]
        elif channel=="LIVE_WAVE_TELEMETRY":
            found=[{"id":f"TEL-{wave['wave']:02}","release_wave":wave["wave"],"packet":self.overview(wave)}
                   for wave in reversed(w.waves) if not self.current_records or wave["wave"] == w.wave]
        else:
            return {"records":self.codex.read(
                channel,w.wave,w.autopsy,record_id,keywords,limit,offset,
                current_only=self.current_records and channel == "GEO_HYDRO_SURVEY")}
        return {"records":[r for r in found if (record_id is None or record_id==r["id"])
                           and (not keywords or keywords.casefold() in wire(r).decode().casefold())][offset:offset+limit]}

    def action_window(self,expected):
        check(self.phase==expected,f"That operation needs {expected}; current phase is {self.phase}")
        check(not self.world.dead,"The core is ruined; the final handover can be inspected and sealed")

    def build_and_route(self,**args):
        self.action_window("W_BUILD")
        costs=self.world.build(args)
        return {"ok":True,"construction_bp":costs.bp/4,"remaining_bp":(BUILD_BP-self.world.costs.bp)/4,
                "cost":dict(costs.built),"core_stock":quantities(self.world.core.stock),
                "live_buildings":len(self.world.layout.blocks),"active_routes":len(self.world.valid_routes),
                "ammunition_mismatches":ammunition_readback(self.world)}

    def preview_logistics_power(self,draft=None):
        self.action_window("W_BUILD")
        w=self.world
        if draft:
            w=deepcopy(w)
            w.build(draft)
        links=[]
        for r in w.layout.routes.values():
            link={"id":r.id,"from":r.source,"to":r.target,"material":r.material,"active":r.id in w.valid_routes,
                  "max_per_s":unit(r.rate*(600 if r.material=="water" and w.cold else SCALE)//SCALE),
                  "delay_s":r.delay}
            if (src:=w.layout.blocks.get(r.source)) and (dst:=w.layout.blocks.get(r.target)):
                link.update({"source_stock":unit(qty(src.stock,r.material)),"target_stock":unit(qty(dst.stock,r.material)),
                             "target_roles":dst.spec.family})
                if dst.kind in TURRETS and r.material==dst.ammo:
                    profile=TURRETS[dst.kind].ammo[dst.ammo]
                    if profile.shots:
                        link["nominal_use_per_s"]=round(unit(profile.rate)/profile.shots,3)
            links.append(link)
        power=[]
        for group in w.components:
            rated=sum(b.spec.power*(1250 if w.cold and b.spec.family!="tower" else SCALE) for b in group if b.enabled)
            firm=sum(GENERATORS[b.kind][0]*SCALE for b in group if b.kind in GENERATORS and b.enabled)
            storage=sum(b.energy for b in group if b.kind=="BATTERY" and b.enabled)
            available=sum(gen_cap(b) for b in group if b.kind in GENERATORS)
            power.append({"circuit":next((b.grid for b in group if b.grid),"unwired"),
                          "members":[b.id for b in group],"peak_requested":unit(rated),
                          "rated_generation":unit(firm),"currently_fueled_generation":unit(available),
                          "stored_energy":unit(storage),
                          "reserve_seconds_at_rated_deficit":round(storage/(rated-firm),2) if rated>firm else None})
        return {"assumptions":"Every enabled load draws nameplate demand. Generation ratings assume fuel and water. "
                              "Current storage and fuel are shown separately. Actual fighting can change load and destroy links.",
                "routes":links,"power":power,"remaining_bp":(BUILD_BP-w.costs.bp)/4,
                "ammunition_mismatches":ammunition_readback(w),
                "core_stock":quantities(w.core.stock)}

    def midwave_tactics(self,**args):
        self.action_window("W_MID")
        costs=self.world.mid(args)
        return {"ok":True,"emergency_bp":costs.bp/4,"left":(EMERGENCY_BP-self.world.emergency.bp)/4,
                "staged":deepcopy(self.world.micro),"open_breakers":sorted(self.world.layout.open_breakers)}

    def tactical_notes(self,action,page=None,content=None):
        if action=="list":
            return {"pages":[{"page":page,"characters":len(value)} for page,value in sorted(self.pagebook.items())]}
        check(page is not None and page.strip(),"Supply a nonempty notebook page name")
        if action=="read":
            return {"page":page,"content":self.pagebook.get(page,"")}
        check(content is not None,"Supply notebook content")
        previous=self.pagebook.get(page,"")
        self.pagebook[page]=(previous+"\n"+content) if action=="append" and previous else content
        return {"page":page,"characters":len(self.pagebook[page])}

    def commit_window(self,window_id):
        check(window_id==self.window,f"Only current window {self.window} can be sealed")
        w=self.world
        if self.phase=="W_BUILD":
            w.run_first()
        elif self.phase=="W_MID":
            w.finish()
        else:
            self.finished=w.dead or w.wave==WAVES
        w.snapshots.append({"window":self.window,"phase":self.phase,"state":deepcopy(w.serial())})
        envelope={"window":self.window,"phase":self.phase,"wave":w.wave,"terminal":self.finished,
                  "previous":self.prev,"state_sha256":w.state_digest(),
                  "evidence_sha256":digest(self.trail),"notes_sha256":digest(self.pagebook)}
        seal=digest(envelope)
        self.sealed=True
        self.receipts[str(self.window)]={**envelope,"sha256":seal}
        self.prev=seal
        result={"receipt":self.receipts[str(self.window)],"core_hp":unit(w.core.hp),
                "blocks":len(w.layout.blocks),"battle_second":w.second}
        if self.phase=="W_MID":
            result["settlement"]=self.overview(w.waves[-1])
        return result
