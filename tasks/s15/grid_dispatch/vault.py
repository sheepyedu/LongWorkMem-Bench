"""Build the private, immutable archive and expose only publication-gated reads."""

from collections import Counter, defaultdict
from itertools import cycle
import json
import math
from pathlib import Path
import re
import sqlite3
import statistics
from urllib.parse import quote

import numpy as np

from .case import Case, basin_cap, claim_events, corridor_terms, dynamic_rating, renewable
from .domain import (
    BUILD, FIRST, LAST, BUS_NAMES, DYNAMIC_LINES, DR_CAP, LINE_DUE, OFO_CORRIDORS, OFO_EVENTS,
    REG_DAY, REG_END, service_duration,
)
from .domain import RENEWABLES, RIVALS, STORAGE, WIRES, ZONES, ZONENAMES, index, public_asset, wire
from .domain import WINDOWS
from .pressure import offer, scheduled_traction_mw
from .protocol import ContractError, TABLES

METEO, GRID, ASSET, RIVAL, FUEL, ISO = TABLES
DATABASE = BUILD / "grid_vault.sqlite"
SOURCES = {"wx": "Archived GFS via Open-Meteo; reference-time embargo modeled",
           "era": "ERA5 via Open-Meteo; analysis replayed as metered weather",
           "eia": "EIA-930 balancing areas; anonymized shape scaling",
           "iso": "ISO New England SMD zonal sample; analogue market",
           "gas": "EIA Henry Hub via FRED; two-calendar-day game publication delay",
           "water": "USGS daily discharge and temperature; age and gap flags retained",
           "rts": "RTS-GMLC engineering test system adapted to Meridian",
           "sim": "Meridian scenario record from deterministic operating rules"}
RECORD_PREFIX = dict(zip(TABLES, ("WX","GRID","ASSET","RIV","FUEL","ISO")))


def rounded(value, precision=2):
    if not np.isfinite(value):
        return None
    return round(float(value),precision)


def vector(values, precision=2):
    return [rounded(x, precision) for x in values]


def daykey(day):
    return f"H{abs(day):03}" if day<=0 else f"D{day:03}"


def record_id(channel, kind, day, entity):
    symbol = re.sub(r"[^A-Za-z0-9]+","-",entity).strip("-").upper()
    return f"{RECORD_PREFIX[channel]}-{kind.upper()}-{daykey(day)}-{symbol}"


def hot_bulletin(case, i):
    values = case.obs[i]
    return round(float(values[:,0].max()),1)


class Records:
    def __init__(self):
        self.channels = defaultdict(list)

    def add(self, table, kind, day, available, entity, zone, title, fields, text, provenance="sim"):
        record = dict(id=record_id(table,kind,day,entity), channel=table, kind=kind, day=day,
                      available_day=available, entity=entity, zone=zone or None, title=title,
                      provenance=SOURCES[provenance], fields=fields, text=text)
        self.channels[table].append(record)

    def freeze(self, path):
        if dict((k,len(v)) for k,v in self.channels.items()) != TABLES:
            raise ValueError(f"Archive size mismatch: { {k:len(v) for k,v in self.channels.items()} }")
        path.parent.mkdir(parents=True,exist_ok=True)
        temporary = path.with_suffix(".building")
        temporary.unlink(missing_ok=True)
        with sqlite3.connect(temporary) as db:
            db.executescript("""
                PRAGMA page_size=4096;
                PRAGMA journal_mode=DELETE;
                CREATE TABLE record (
                  id TEXT NOT NULL UNIQUE, channel TEXT NOT NULL, kind TEXT NOT NULL,
                  day INTEGER NOT NULL, available_day INTEGER NOT NULL,
                  entity TEXT NOT NULL COLLATE NOCASE, zone TEXT,
                  title TEXT NOT NULL, provenance TEXT NOT NULL, document TEXT NOT NULL
                );
                CREATE INDEX publication ON record(channel,available_day,day,id);
                CREATE INDEX entity_publication ON record(entity,available_day,day);
                CREATE VIRTUAL TABLE search USING fts5(title, keywords, document, tokenize='unicode61');
            """)
            for table in TABLES:
                for obj in sorted(self.channels[table],key=lambda obj: (obj["available_day"],obj["id"])):
                    path_value = wire(obj).decode()
                    row = db.execute(
                        """INSERT INTO record(id,channel,kind,day,available_day,entity,zone,title,provenance,document)
                           VALUES(?,?,?,?,?,?,?,?,?,?)""",
                        tuple(obj[key] for key in ("id","channel","kind","day","available_day","entity","zone","title",
                                                 "provenance"))+(path_value,))
                    # Index labels and searchable text. Numeric arrays are accessed by
                    # entity/target filters, avoiding irrelevant numeric term matches.
                    db.execute("INSERT INTO search(rowid,title,keywords,document) VALUES(?,?,?,?)",
                               (row.lastrowid,obj["title"],
                                " ".join((obj["id"],obj["entity"],obj["kind"],obj["zone"] or "")),obj["text"]))
            db.execute("INSERT INTO search(search) VALUES('optimize')")
        temporary.replace(path)
        path.chmod(0o444)


def weather_rows(archive,case):
    solar_names = ("temperature_c","wind10_mps","bearing_deg","shortwave_wm2")
    days = list(range(FIRST,LAST+1))
    for d in days:
        idx = index(d)
        for zi,z in enumerate(ZONES):
            for label, avail, data, typ in (
                ("analysis",d+2,case.obs[idx:idx+24,zi],"era"),
                ("t24",d, np.array([case.archived_weather(idx+h,1)[zi] for h in range(24)]),"wx"),
            ):
                byfield = {name: vector(data[:,col],1) for col,name in enumerate(solar_names)}
                text = ("Hourly series in local standard time, beginning at 00. "
                        "Wind direction is the bearing the wind comes from. "
                        "Pair by target day and hour with metering to examine error.")
                if label=="t24":
                    text += " This historical bulletin becomes fully available when its final forecast interval clears the six-hour issue embargo."
                    # Last forecast hour can have its model issuance within the
                    # target day after the 6h embargo.
                    avail = d+1
                archive.add(METEO,label,d,avail,z,z,f"{ZONENAMES[z]} weather {label} local hourly series",byfield,text,typ)
    for d in range(FIRST+3,LAST+1):
        for zi,z in enumerate(ZONES):
            if len(archive.channels[METEO])>=TABLES[METEO]:
                return
            # Disperse the 48-hour packet through all four seasons.
            if ((d-FIRST)*163+zi*281)%1808 >= 776:
                continue
            idx = index(d)
            sample = np.array([case.archived_weather(idx+h,2)[zi] for h in range(24)])
            byfield = {name:vector(sample[:,col],1) for col,name in enumerate(solar_names)}
            archive.add(METEO,"t48",d,d-1,z,z,f"{ZONENAMES[z]} archived two-day forecast",byfield,
                        "The target hour is indexed by local standard time. Earlier issuance has a separate series from the final forecast.","wx")


def electricity_rows(archive,case):
    for d in range(FIRST,LAST+1):
        idx = index(d)
        byhour = slice(idx,idx+24)
        prior = np.array([case.archived_weather(idx+h,1) for h in range(24)])
        expected = np.array([renewable(geometry,d,biased=True) for geometry in prior])
        for zi,z in enumerate(ZONES):
            sites = [k for k,r in enumerate(RENEWABLES) if r[3]==z]
            fields = dict(zone_demand_mw=vector(case.demand[byhour,zi],1),
                          ramp_limited_raw_mw={str(h):rounded(case.source["demand_raw"][idx+h,zi],1) for h in range(24)
                            if case.source["demand_raw"][idx+h,zi]-case.demand[idx+h,zi]>1e-5},
                          reported_day_ahead_mw=vector(case.source["demand_eia"][byhour,zi],1),
                          source_imputed_hours=np.flatnonzero(case.source["demand_imputed"][byhour,zi]).tolist(),
                          behind_meter={"gas_nuclear_hydro_solar_wind_mw":[vector(q,1) for q in case.source["fuel_mix"][byhour,zi]]},
                          local_forecast_mw=vector(expected[:,sites].sum(axis=1),1),
                          local_renewable_meter_mw=vector(case.true_renew[byhour,sites].sum(axis=1),1))
            archive.add(GRID,"meter",d,d+2,z,z,f"{ZONENAMES[z]} demand and renewable reconciliation",fields,
                        "Hourly load is rescaled from the balancing area with the published traction load schedule. A causal ramp envelope clips abrupt positive spikes. Raw clipped hours are retained. The metered renewable and local forecast "
                        "columns are replay transformations for Meridian stations. A weather ledger remains separate.","eia")
            archive.add(GRID,"analogue_lmp",d,d+2,z,z,f"{ZONENAMES[z]} analogue clearing report",
                        {"day_ahead_usd_mwh":vector(case.market[byhour,zi,0]),
                         "real_time_usd_mwh":vector(case.market[byhour,zi,1])},
                        "External wholesale market analogue used for market context and storage timing studies. "
                        "These are zonal reference observations, not Meridian nodal settlements. "
                        "A missing daylight-transition hour is null. Repeated clock hours are averaged.","iso")
    for d in range(FIRST,LAST+1):
        if (d-FIRST)*181%455 >= 360:
            continue
        idx = index(d)
        forecast = case.source["demand_eia"][idx:idx+24]
        actual = case.demand[idx:idx+24]
        archive.add(GRID,"imbalance",d,d+3,"system",None,"Regional balancing-office hourly load error",
                    {"load_error_by_hour_mw":[vector(x,1) for x in actual-forecast],
                     "daily_peak_mw":round(float(actual.sum(axis=1).max()))},
                    "These metered load differences belong to the source-balancing-area forecast horizon. "
                    "The dispatch desk uses a separate rolling forecast for the current commitment.","eia")


def assets_rows(archive,case):
    for d in range(FIRST,LAST+1):
        idx = index(d)
        for name in DYNAMIC_LINES:
            col = WIRES.index(name)
            sample = case.obs[idx:idx+24]
            cross = [dynamic_rating(r,name)[1] for r in sample]
            zone = "C" if name in ("L03","L07") else "W"
            thermal = case.true_ratings[idx:idx+24,col]
            contact = [round((1-r/case.ratings[col])*19.3,3) for r in thermal]
            archive.add(ASSET,"span",d,d+2,name,zone,f"{name} infrared and sag logger",
                        {"ampacity_equivalent_mw":vector(thermal,2), "sag_excess_m":contact,
                         "crosswind_mps":vector(cross,2),
                         "local_temperature_c":vector(sample[:,ZONES.index(zone),0],1)},
                        "Hourly dynamic allowance is inferred from clearance telemetry. "
                        "Cooling uses the wind component across the span. Read the topology register for nominal ratings and span bearing.")
        for j in range(2):
            flow,temp = case.source["water_observed"][d-FIRST,j]
            basin = f"Basin West-{j+1}"
            archive.add(ASSET,"hydro",d,d+2,basin,"W",f"{basin} discharge and water temperature",
                        {"discharge_cfs":rounded(flow), "water_temp_c":rounded(temp),
                         "gap_filled_for_replay":not np.isfinite(flow) or not np.isfinite(temp),
                         "replay_inflow_mwh_per_hour":rounded(case.inflow(d)[j],3)},
                        "The daily water observation is a prior completed measurement. The desk replay converts flow "
                        "to an energy-equivalent inflow. Verify the plant or reservoir mapping separately.","water")
    aspects = cycle((*STORAGE[2:],*case.units))
    for d in range(FIRST,LAST+1):
        if (d-FIRST)*177%455 >= 262:
            continue
        asset = next(aspects)
        zone = ZONES[asset.bus//4]
        weather = case.obs[index(d):index(d)+24,asset.bus//4]
        _,high = float(weather[:,0].min()),float(weather[:,0].max())
        if asset.name.startswith("BESS"):
            available = [round(max(.62,1-.055*max(0,t-38))*asset.power,1) for t in weather[:,0]]
            fields = {"ambient_peak_c":rounded(high,1),"bench_available_charge_mw":available,
                      "inspection_lot":f"BAT-{d+90:03}"}
            explanation = ("Bench qualification from local ambient conditions. Actual desk SoH also depends on "
                           "cycle history and requested/realized power. Consult asset IDs when comparing inspections.")
        else:
            fields = {"ambient_peak_c":rounded(high,1),"qualified_ramp_mw_h":round(asset.ramp,2),
                      "cycle_test_hours":6+(d+90)%7,"inspection_lot":f"GT-{d+90:03}"}
            explanation = ("Vendor envelope verification; dispatch fatigue and accepted service orders "
                           "are recorded in the live fleet panel.")
        archive.add(ASSET,"qualification",d,d+3,asset.name,zone,f"{asset.name} instrument qualification",fields,explanation)


def rival_rows(archive,case):
    events = claim_events()
    for day,identifier,fictional in events:
        archive.add(RIVAL,"outage",day,day,identifier,"C","Bus 12 merchant outage notice",
                    {"claim_id":identifier,"genco_id":"GenCo-5","unit_id":"Turbine-R5",
                     "claimed_offline_mw":325,"start_day":day,"end_day":day+11,"review_deadline_day":day+11},
                    "Operator bulletin claims a forced boiler trip at Turbine-R5. "
                    "The capacity restriction remains active for the stated period pending review. "
                    "Independent gate and field-test evidence is admissible only once released.")
        archive.add(ASSET,"gate",day,day+1,identifier,"C","Turbine-R5 gate and turbine condition telemetry",
                    {"claim_id":identifier,"unit_serial":"R5-B-073","breaker_qualified":fictional,
                     "pressure_test_bar":13.9 if fictional else 0., "boiler_shell_c":113.2 if fictional else 45.0,
                     "meter_auth":"MDC-R5","time_local":"05:40"},
                    "Signed gate recorder tests the claimed turbine. Pressure under service and a qualified breaker "
                    "must be interpreted jointly with the independently signed work or continuity roster.")
        archive.add(RIVAL,"roster",day,day+1,identifier,"C","Independent work-control or continuity roster",
                    {"claim_id":identifier,"unit_serial":"R5-B-073","open_corrective_ticket":None if fictional else f"WO-R5-{day:03}",
                     "operating_continuity":fictional,"signer":"CTRL-DESK","time_local":"06:10"},
                    "The roster applies to the same turbine serial and date as the gate record. "
                    "Administrative report IDs alone do not establish an outage.")
    extras = {type_: TABLES[type_]-len(archive.channels[type_]) for type_ in (ASSET,RIVAL)}
    if extras[ASSET] != 0:
        raise ValueError(f"Unexpected asset count {extras[ASSET]}")
    candidates = [(d,idx) for d in range(FIRST,LAST+1) for idx in range(6)]
    count = extras[RIVAL]
    for d,idx in candidates:
        if ((d-FIRST)*6+idx)*1279%len(candidates) >= count:
            continue
        name,bus,capacity,base = RIVALS[idx]
        values = case.water[d-FIRST]
        gas = case.gas[d-FIRST]
        temp = case.obs[index(d):index(d)+24,bus//4,0]
        published = ((np.maximum(temp-31,0)*1.2)+base+.8*gas)
        archive.add(RIVAL,"offer",d,d+3,name,ZONES[bus//4],f"{name} hourly anonymized market offer tape",
                    {"node":BUS_NAMES[bus],"energy_tranche_mw":[round(capacity*.70,1),round(capacity*.30,1)],
                     "first_tranche_usd_mwh":vector(published,2),"second_tranche_usd_mwh":vector(published+16,2),
                     "fuel_quote_reference":"FUEL cash market"},
                    "Meridian independent-player replay: indicative offer curve, including a local ambient premium. "
                    "Price impact can reflect thermal constraints, available reserves and accepted mitigation decisions.")


def fuel_rows(archive,case):
    for (issued, _), (delivery, stop) in zip(WINDOWS, WINDOWS[1:]):
        for zone in ZONES:
            archive.add(FUEL, "import_cap", delivery, issued, zone, zone,
                        f"{ZONENAMES[zone]} import cap auction for D{delivery:03}",
                        {"issue_day":issued,"delivery_days":[delivery,stop-1],
                         "terms_by_phase":offer(case,issued,zone),
                         "scheduled_additional_load_mw_16_20":{str(day):float(scheduled_traction_mw(day,16)[ZONES.index(zone)])
                                                              for day in range(delivery,stop)}},
                        "Premium applies to each covered hour on the full nominated MW. "
                        "Credit is restricted to metered external purchases at the realized blended settlement above the strike.")
    for d in range(FIRST,LAST+1):
        pub = case.gas[d-FIRST]
        observed = case.spot[d-FIRST]
        archive.add(FUEL,"cash",d,d+2,"Henry Hub",None,"Henry Hub posted spot and desk reference",
                    {"reference_usd_mmbtu":rounded(pub),"settled_observation_usd_mmbtu":rounded(observed)},
                    "Game publication is embargoed two calendar days after the source observation. "
                    "The desk snapshot provides the latest already issued reference used in forward offers.","gas")
        for corridor in OFO_CORRIDORS:
            factor,uplift,_ = corridor_terms(corridor,d)
            archive.add(FUEL,"meter",d,d+2,corridor,None,f"Fuel transport operations log {corridor}",
                        {"nominated_flow_fraction":factor,"cash_basis_usd_mmbtu":uplift,
                         "allowed_delivery_pct":round(100*factor,1)},
                        "Operating-day reconciliation of corridor nominations. Lower physical delivery is separate "
                        "from the fuel hedge, which settles only the cash leg.")
    for corridor,release,start,end,factor,uplift in OFO_EVENTS:
        archive.add(FUEL,"ofo",start,release,corridor,None,f"{corridor} operational flow order",
                    {"corridor":corridor,"effective_start_day":start,"effective_end_day":end,
                     "max_delivery_pct":int(factor*100),"cash_basis_usd_mmbtu":uplift},
                    "Published operating order only applies to customers registered against this corridor. "
                    "A financial forward reduces cash exposure at delivery and has no effect on the physical cap.")
    for d in range(FIRST,LAST+1):
        if (d-FIRST)*187%455 >= 130:
            continue
        cash = case.gas[d-FIRST]
        published = [case.gas[k-FIRST] for k in range(max(FIRST,d-14),d+1)]
        archive.add(FUEL,"curve",d,d,"regional",None,"Clearing broker forward curve and nominations calendar",
                    {"front_seven_day_usd_mmbtu":round(float(cash)+.13,2),
                     "fourteen_day_trailing_range":vector([min(published),max(published)]),
                     "nomination_close":"submit dispatch at local midnight"},
                    "Indicative gas reference based on already published observations. Execute an actual forward "
                    "using the active desk quote for its next delivery window.","gas")


def iso_rows(archive,case):
    archive.add(ISO,"market_policy",0,0,"protocol",None,"ISO operating handbook for Meridian",
                {"market":"hourly two-settlement day ahead and real time",
                 "security":"all energized circuit outages evaluated in the DC model",
                 "consumer_dr":"metered and curtailable with operator enrollment",
                 "new_orders":"effective on publication unless the notice specifies a later start"},
                "Submitted voltage-independent limits describe an operating margin. Physical ratings and protection "
                "still apply. Mitigation needs both independent signatories for the same claim and serial.")
    archive.add(ISO,"water_rules",0,0,"reservoirs","W","Reservoir operating handbook and intake energization",
                {"reservoirs":[public_asset(item) for item in STORAGE[:2]],
                 "protected_summer_floor_pct":[51,47],"planning_review_day":183,
                 "seasonal_reserve_advisory":"A high lake in July preserves a low-fuel option for multi-day peak operation."},
                "Operators retain discretion to vary target water floors. Pumping consumes energy. "
                "The published plant register defines which cooling assets share the West-2 basin.")
    archive.add(ISO,"battery_rules",0,0,"storage",None,"Storage dispatch and thermal acceptance guide",
                {"units":[public_asset(x) for x in STORAGE[2:]],"thermal_review_c":38,"round_trip_efficiency":.86,
                 "limits_are_power_then_energy":True},
                "Heat limits active power, cumulative equivalent cycles reduce usable energy. "
                "Use qualification logs to size hot-window setpoints. The panel reports fresh SoH and SoC.")
    archive.add(ISO,"offer_rules",0,0,"GenCo-2","C","Reserve qualification and bidding oversight note",
                {"reporting_earmark_pct":8,"external_offer_rule":"economic withholding watched near reserve alert"},
                "A declared reserve preference differs from deliverable headroom. "
                "Operating blocs with thin cover have shown higher merchant offer tranches.")
    archive.add(ISO,"directive",REG_DAY,REG_DAY,"Basin West-2","W","Basin West-2 river thermal discharge order",
                {"effective_start_day":REG_DAY,"effective_end_day":REG_END,"upper_cooling_release_fraction":.74,
                 "maximum_affected_reservoir_discharge_mw":150,"basin_code":"Basin West-2",
                 "measurement":"Use latest published basin thermometry, plan for further automatic protective derate."},
                "Apply the order to equipment registered at this intake. The independent register supplies the asset names. "
                "Recommit alternative supply and respect notified planned dispatch targets throughout the order.")
    archive.add(ISO,"calibration",251,251,"meter firmware","N","Wind forecast adapter service and sign convention bulletin",
                {"affected_feed":"North farm wind adapter","effective_day":251,"prior_configuration_archived":True,
                 "sign_convention":"forecast / metered production at matched time"},
                "The field team changed the directional correction. Future notices should not be used to characterize "
                "the new residual. Compare fresh forecast and metering with matching hours.")
    for name in WIRES:
        line = case.lines[WIRES.index(name)]
        public = {"line_id":name,"endpoints":[BUS_NAMES[line["a"]],BUS_NAMES[line["b"]]],
                  "x_pu":line["x"],"continuous_mw":round(line["rating"],2),
                  "instrumented_span":name in DYNAMIC_LINES}
        if name in DYNAMIC_LINES:
            public["bearing_deg"] = dict(zip(DYNAMIC_LINES,(45,110,0,55)))[name]
        archive.add(ISO,"line_register",0,0,name,None,f"{name} transmission register",public,
                    "Nominal thermal ratings are fixed. Verify weather-sensitive exposure with the field logger.", "rts")
    for unit in case.units:
        public = public_asset(unit)
        public["cooling_intake"] = "Basin West-2" if unit.name=="Nuc-2" else "Basin West-1" if unit.name=="Nuc-1" else None
        archive.add(ISO,"asset_register",-35,-35,unit.name,ZONES[unit.bus//4],f"Fleet and cooling-connection register {unit.name}",
                    public,"Asset name, technical minimum, startup parameters, and corridor or intake registration.", "rts")
    archive.add(ISO,"asset_register",-35,-35,"Hydro-W2","W","West intake and downstream release register Hydro-W2",
                {"asset":"Hydro-W2","concession":"Basin West-2","intake_code":"W2-IN",
                 "connection_bus":"B11","operator":"Reservoir Desk"},
                "The concession shares its cooling intake with one fleet generator. "
                "All release directions are signed in energy-equivalent MW at the bus.")
    for bus,cap in zip(BUS_NAMES,DR_CAP):
        zi=BUS_NAMES.index(bus)//4
        archive.add(ISO,"demand_contract",0,0,bus,ZONES[zi],f"Interruptible service enrollment {bus}",
                    {"mw":cap,"activation_usd_mwh":300},
                    "Enroll up to this maximum. Real-time market calls only the amount needed at the contracted cost.")
    for unit in case.units:
        release=max(0,unit.maintenance-54)
        duration=service_duration(unit.name)
        archive.add(ISO,"service",unit.maintenance,release,unit.name,ZONES[unit.bus//4],
                    f"Planned outage approval {unit.name}",
                    {"first_start_day":max(1,unit.maintenance-50),"service_due_day":unit.maintenance,
                     "duration_hours":duration,"crew_category":"generation"},
                    "Submit a local start time in an available commitment window. The asset is unavailable during service.")
    for name,due in LINE_DUE.items():
        archive.add(ISO,"service",due,due-52,name,None,f"Planned wire patrol and hardware work {name}",
                    {"first_start_day":due-48,"service_due_day":due,"duration_hours":service_duration(name),"crew_category":"line"},
                    "No covered line remains in service during this booked eight-hour intervention.")
    candidates = [(d,z) for d in range(FIRST,LAST+1) for z in ZONES]
    need = TABLES[ISO]-len(archive.channels[ISO])
    for d,z in candidates:
        zi = ZONES.index(z)
        n = (d-FIRST)*4+zi
        if n*563%len(candidates)>=need:
            continue
        published = max(FIRST,d-3)
        idx = index(published)
        schedule = [round(float(np.mean(case.demand[idx+h:idx+h+6,zi])),1) for h in (0,6,12,18)]
        archive.add(ISO,"desk_sheet",d,d,z,z,f"{ZONENAMES[z]} daily operations circulation",
                    {"previous_meter_day":published,"prior_mean_mw_for_six_hour_blocks":schedule,
                     "registered_bus_group":list(BUS_NAMES[zi*4:zi*4+4]),"operations_desk":ZONENAMES[z]},
                    "The operating slip contains the latest reconciled prior load shape held by this desk for planning. "
                    "Inspect the current forecast tool for prospective figures and the dedicated bulletin channels for constraints.",
                    "eia")


def compile_archive(case, path=DATABASE):
    archive = Records()
    weather_rows(archive,case)
    electricity_rows(archive,case)
    assets_rows(archive,case)
    rival_rows(archive,case)
    fuel_rows(archive,case)
    iso_rows(archive,case)
    archive.freeze(path)
    compact = [len(wire(x)) for rows in archive.channels.values() for x in rows]
    return {"count":len(compact),"bytes":path.stat().st_size,"record_median_bytes":statistics.median(compact),
            "tables":{k:len(v) for k,v in archive.channels.items()}}


class Vault:
    def __init__(self,path=DATABASE):
        uri = "file:" + quote(str(Path(path).resolve())) + "?mode=ro&immutable=1"
        self.db = sqlite3.connect(uri, uri=True, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA query_only=ON")

    def search(self, asof, *, table=None, filters=None, query=None, day_from=None, day_to=None,
               sort_by="newest", page=1):
        filters = filters or {}
        predicates,values = ["r.available_day<=?"],[asof]
        for field,value in (("channel",table),("kind",filters.get("kind")),("entity",filters.get("entity")),
                            ("zone",filters.get("zone"))):
            if value is not None:
                predicates.append(f"r.{field}=? COLLATE NOCASE")
                values.append(value)
        for op,day in ((">=",day_from),("<=",day_to)):
            if day is not None:
                predicates.append(f"r.day{op}?")
                values.append(day)
        table_sql = "record AS r"
        terms = re.findall(r"[^\W_]+",query or "",re.UNICODE)
        if query and not terms:
            raise ContractError("Provide at least one search word")
        if terms:
            if len(terms)>16:
                raise ContractError("Use at most 16 search words")
            table_sql += " JOIN search ON search.rowid=r.rowid"
            predicates.append("search MATCH ?")
            values.append(" AND ".join(f'"{word}"' for word in terms))
        where = " AND ".join(predicates)
        first = "r.day ASC" if sort_by=="oldest" else "r.available_day DESC,r.day DESC"
        if sort_by=="relevance" and terms:
            # Fixed title priority rather than FTS BM25, whose corpus-wide term
            # statistics would include embargoed documents.
            first = "(instr(lower(r.title),?)>0) DESC,"+first
            values.append(terms[0].casefold())
        result = self.db.execute(
            f"""SELECT r.id,r.channel,r.kind,r.day,r.available_day,r.entity,r.zone,r.title,r.provenance
                FROM {table_sql} WHERE {where} ORDER BY {first},r.id ASC LIMIT 16 OFFSET ?""",
            (*values,(page-1)*15)).fetchall()
        return {"page":page,"more":len(result)>15,"records":[dict(row) for row in result[:15]]}

    def read(self, identifier, asof, *, offset=0,limit=7000):
        result = self.db.execute("SELECT document FROM record WHERE id=? COLLATE NOCASE AND available_day<=?",
                                 (identifier,asof)).fetchone()
        if result is None:
            raise ContractError("No released record with that ID")
        document = result[0]
        if offset==0 and len(document)<=limit:
            return {"record":json.loads(document)}
        if offset>=len(document):
            raise ContractError("Offset is outside the released record")
        stop=min(offset+limit,len(document))
        return {"record_id":identifier,"offset":offset,"text":document[offset:stop],
                "next_offset":stop if stop<len(document) else None}

    def published_counts(self, previously, asof):
        return {row[0]:row[1] for row in self.db.execute(
            "SELECT channel,count(*) FROM record WHERE available_day>? AND available_day<=? GROUP BY channel",
            (previously,asof))}

    def event_docs(self, entity, asof):
        return [json.loads(row[0]) for row in self.db.execute(
            "SELECT document FROM record WHERE entity=? AND available_day<=? ORDER BY id",
            (entity,asof))]


if __name__ == "__main__":
    print(json.dumps(compile_archive(Case()),sort_keys=True))
