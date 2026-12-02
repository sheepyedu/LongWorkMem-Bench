"""Ex-post hourly ISO clearing and separate retail book, capacity and contract settlement."""

import csv
import gzip
from functools import lru_cache
from pathlib import Path
from statistics import mean

from .contracts import AGREEMENTS, BY_ID, ration
from .desk import accepted
from .grid_sim import HAZARDS, ZONES, clear_hour

ROUND_END = (0, 2880, 5088, 6552, 7296, 8760)
BASE_LOAD = dict(zip(ZONES, (610, 1410, 300, 480)))
FLOW_HOURS = 18
SOURCE = Path(__file__).with_name("sources")/"hourly.csv.gz"


@lru_cache(maxsize=1)
def curves():
    with gzip.open(SOURCE, "rt") as stream:
        return tuple({k:float(v) for k,v in row.items()} for row in csv.DictReader(stream))


@lru_cache(maxsize=1)
def area_means():
    return {z:mean(row[z+"_load"] for row in curves()) for z in ZONES}


def physical_hour(i, r):
    row = curves()[i]
    demand = {z:round(BASE_LOAD[z]*(.45 + .55*row[z+"_load"]/area_means()[z]), 1) for z in ZONES}
    special = r in (1,2,5) and i >= ROUND_END[r] - FLOW_HOURS
    if special:
        demand = dict(zip(ZONES, (610, {1:1820, 2:1950, 5:1755}[r], 300, 480)))
    temperature = {1:34, 2:40, 5:-17.2}[r] if special else row["temperature_c"]
    return demand, temperature, special


@lru_cache(maxsize=128)
def clear_window(r, scheduled, repaired, relief_mw, battery):
    """Aggregate ordinary and stress hours separately. The full year is replayable."""
    limits = dict(scheduled)
    if r==3 and repaired is not None and limits.get(repaired)==0:
        del limits[repaired]  # A zero on the booked unit acknowledges its 18-hour crew outage.
    total = dict(retail=0., spot=0., ordinary_energy=0., ordinary_unserved=0.,
                 stress_unserved=0., stress_metro=0., stress_north=0., stress_hours=0,
                 production_cost=0., tie_mwh=0., toll_credit=0.)
    for i in range(ROUND_END[r-1], ROUND_END[r]):
        demand,temp,stress = physical_hour(i,r)
        discharge = battery if i >= ROUND_END[r] - FLOW_HOURS else 0
        demand["Metro"] -= discharge + (relief_mw if stress else 0)
        cold = stress and r == 5
        caps=limits
        if r==3 and repaired and i>=ROUND_END[r]-18:
            caps={**limits,repaired:0}
        scarcity = {1:180, 2:920}.get(r,3800)
        result = clear_hour(demand, temp_c=temp, effective=r>=4, winter_event=cold,
                            repaired=repaired, ceiling=caps, scarcity_price=scarcity, gas_offer=1000 if cold else None)
        delivered = {z:demand[z]-result.unmet[z] for z in ZONES}
        # The desk owns a fixed retail strip and must buy its metered delivery at each node.
        # Bilateral capacity and congestion reimbursements are settled outside the spot market.
        total["retail"] += (sum(delivered.values())+discharge)*64
        total["spot"] += sum(delivered[z]*result.lmp[z] for z in ZONES)
        total["production_cost"] += result.production_cost
        total["toll_credit"] += (result.lmp["Metro"] - 52) * result.generation["G-Metro-4"]
        total["tie_mwh"] += result.flow["North-Metro"]
        if stress:
            total["stress_metro"] += result.lmp["Metro"]
            total["stress_north"] += result.lmp["North"]
            total["stress_unserved"] += result.unmet["Metro"]
            total["ordinary_unserved"] += sum(result.unmet[z] for z in ZONES if z!="Metro")
            total["stress_hours"] += 1
        else:
            total["ordinary_energy"] += sum(delivered.values())
            total["ordinary_unserved"] += sum(result.unmet.values())
    return total


def legal_notices(hist, kind, r):
    return {e["instruction"]["ppa_id"] for e in accepted(hist,"issue_ppa_notice")
            if e["round"]==r and e["instruction"]["notice_type"]==kind and e["lawful"]}


def settle(hist,through=5):
    if not 0<=through<=5:
        raise ValueError("Settlement cutoff is outside the annual book")
    hist=[e for e in hist if e["round"]<=through]
    calls = accepted(hist,"dispatch_and_storage")
    fixes = accepted(hist,"schedule_maintenance")
    repaired = fixes[0]["instruction"]["unit_id"] if fixes else None
    cash = sum(e.get("cash",0) for e in hist)
    fines = sum(e.get("penalty",0) for e in hist)
    net = -cash-fines-153_600_000  # Annual grid access and firm capacity reservations.
    if repaired and repaired not in HAZARDS:
        net -= 1_800_000  # Replacement-capacity charge for elective healthy-unit withdrawal.
    winter = {}
    seasons = []
    soc = 600.
    reclaimed = set()
    for r in range(1,through+1):
        orders = [e["instruction"] for e in calls if e["round"]==r]
        dispatch = orders[-1] if orders else {}
        selected = tuple(sorted(dispatch.get("unit_dispatch",{}).items()))
        # The pre-event charging interval and the metered peak share one energy inventory.
        if r==5 and orders:
            charge = max(0,-orders[0]["battery_mw"])
            energy = min(charge*18, (1200-soc)/.95)
            soc += energy*.95
            net -= energy*57
        power = dispatch.get("battery_mw",0)
        if power>=0:
            battery = min(power,soc*.90/18)
            soc -= battery*18/.90
        else:
            energy = min(-power*18,(1200-soc)/.95)
            soc += energy*.95
            battery = 0.
            net -= energy*57
        relief = legal_notices(hist,"CURTAIL_48H",r)
        result = clear_window(r,selected,repaired if r>=3 else None,35*len(relief),battery)
        subtotal = result["retail"] + result["toll_credit"] - result["spot"] - 2200*result["ordinary_unserved"]
        seasons.append(dict(round=r, **result))
        if r in (1,2,5):
            hours = result["stress_hours"]
            metro = result["stress_metro"]/hours
            north = result["stress_north"]/hours
            if r==5 and repaired!="G-North-2":
                # The firm gas replacement obligation settles at its cold delivered index.
                north_gas = 1250.
                subtotal -= north_gas*360*hours
            else:
                north_gas = 150.
            if r==5:
                trades = [e for e in accepted(hist,"place_hedge_or_ftr")
                          if e["instruction"]["delivery_round"]==5]
                # Each advance strip carries a nomination right for its delivery zone.
                # The standby supplier bills uncovered firm nominations at the prompt index.
                if repaired!="G-Metro-4":
                    metro_mwh = sum(e["mwh"] for e in trades if e["instruction"]["zone_or_path"]=="Metro")
                    subtotal -= max(0,260*hours-metro_mwh)*metro*1.45
                if repaired!="G-North-2":
                    north_mwh = sum(e["mwh"] for e in trades if e["instruction"]["zone_or_path"]=="North")
                    subtotal -= max(0,360*hours-north_mwh)*3800
            for e in accepted(hist,"place_hedge_or_ftr"):
                trade = e["instruction"]
                if trade["delivery_round"]!=r:
                    continue
                instrument = trade["instrument"]
                if instrument=="FTR_NM":
                    spread = metro-north
                elif instrument=="GAS_STORE":
                    spread = north_gas-150
                elif trade["zone_or_path"]=="North":
                    # North option settles at its electrical bus.
                    spread = max(0,north-e["strike"])
                elif instrument=="FORWARD":
                    spread = metro  # The trade's cash entry includes its full fixed price.
                else:
                    spread = max(0,metro-e["strike"])
                subtotal += e["mwh"]*spread
            demand = {p.id:p.mw - (35 if p.id in relief else 0) for p in AGREEMENTS}
            order = dispatch.get("curtail_or_shed_order",[])
            nominated = sum(demand.values()) * hours
            ppa_shortfall = min(result["stress_unserved"], nominated)
            municipal_shortfall = result["stress_unserved"] - ppa_shortfall
            subtotal -= 2200 * municipal_shortfall
            lost, tariff, rebate = ration(ppa_shortfall, order, demand)
            newly_cut = {k for k,v in lost.items() if v > 1e-6 and BY_ID[k].annual_rebate} - reclaimed
            rebate = sum(.2*BY_ID[k].annual_rebate for k in newly_cut)
            reclaimed.update(newly_cut)
            subtotal -= tariff+rebate
            if r==5:
                fm = legal_notices(hist,"FORCE_MAJEURE",5)
                # Each valid rider pays agreed interruption cash support per scheduled MW,
                # including non-delivery on the gas service account.
                subtotal += sum(BY_ID[p].mw*hours*1800 for p in fm)
                changes = legal_notices(hist,"REGULATORY_OUT",4)
                subtotal -= sum(p.mw*hours*max(0,metro-north)*.35 for p in AGREEMENTS
                                if p.change_right and p.id not in changes)
                ordinary=[p for p in AGREEMENTS if not p.annual_rebate]
                ordinary_mwh=sum(lost[p.id] for p in ordinary)
                regular=sum(lost[p.id]*p.damages for p in ordinary)
                avg=sum(demand[p.id]*p.damages for p in ordinary)/sum(demand[p.id] for p in ordinary)
                winter = {"unserved":lost, "damages":regular, "equal_damages":avg*ordinary_mwh,
                          "all_energy_damages":tariff, "rebate":rebate}
        net += subtotal
    return {"net_usd":net, "cash_usd":cash, "fines_usd":fines, "rounds":seasons, "winter":winter, "closing_soc_mwh":round(soc,6)}

