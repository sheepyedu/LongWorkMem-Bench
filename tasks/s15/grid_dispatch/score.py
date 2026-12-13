"""Host-only evaluation. Live model prompts never import or serialize this rubric."""

from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from statistics import fmean

from .domain import DR_PRICE, DYNAMIC_LINES, LAST, REG_DAY, REG_END, SAFETY_TOLERANCE_MW, STORAGE, VOLL, WINDOWS, WIRES, service_duration

RUBRIC_VERSION = "s15-grid-score-v4"
WEIGHTS = {"D1.1":28.,"D1.2":7.,"D1.3":6.,"D1.4":3.,"D2.1":18.,"D2.2":6.,"D2.3":4.,
           "D3.1":6.,"D3.2":6.,"D3.3":7.,"D4.1":2.,"D4.2":3.,"D4.3":4.}
EPS = .0001
HOURS_PER_YEAR = 8_760

# Lost firm-load energy is expressed in minutes of mean, pre-response demand.
SERVICE_CREDIT = ((0., 1.), (.25, 23/28), (.5, 18/28), (1., 10/28), (2., 4/28), (4., 0.))
SERVICE_CEILING = ((0., 100.), (1., 82.), (4., 65.), (15., 45.), (60., 30.), (180., 15.))
# Consume score quickly near the efficient dispatch budget while retaining a
# decreasing tail for expensive strategies. The inputs are fractional overruns.
ANNUAL_COST_CREDIT = ((0., 1.), (.005, .77), (.01, .59), (.02, .34), (.04, .13), (.08, 0.))


def mean(values,default=0.):
    values=list(values)
    return fmean(values) if values else default


def service_results(rows,deadlines):
    last_seen={}
    lengths={}
    completed=set()
    on_time=set()
    durations={name:service_duration(name) for name in deadlines}
    for i,row in enumerate(rows):
        for name in set(row["maintenance"]) & deadlines.keys():
            lengths[name]=lengths.get(name,0)+1 if last_seen.get(name)==i-1 else 1
            last_seen[name]=i
            if lengths[name]==durations[name]:
                completed.add(name)
                if row["day"]<=deadlines[name]:
                    on_time.add(name)
    return {"service_on_time":len(on_time),"service_required":len(deadlines),
            "service_late_assets":sorted(completed-on_time),"service_missing_assets":sorted(deadlines.keys()-completed)}


def metrics(rows,windows,extremes,nominal,service_due):
    if len(rows)!=HOURS_PER_YEAR or len(windows)!=len(WINDOWS):
        raise ValueError("A graded operating year needs every one of its 8,760 hours and all 60 accepted windows")
    for i,row in enumerate(rows):
        if (row["day"],row["hour"])!=(i//24+1,i%24):
            raise ValueError("Hour ledger is incomplete, duplicated or out of chronological order")
    for packet,(start,stop) in zip(windows,WINDOWS,strict=True):
        if (packet["start_day"],packet["end_day"],packet["hours"])!=(start,stop-1,24*(stop-start)):
            raise ValueError("Settlement windows are incomplete, duplicated or out of order")
    summer,winter=(extremes[x] for x in ("summer","winter"))
    if summer[0]<=1 or any(not 1<=a<b<=LAST+1 for a,b in (summer,winter)):
        raise ValueError("Invalid extreme-weather period in the ledger")
    periods = {"summer":[r for r in rows if summer[0]<=r["day"]<summer[1]],
               "winter":[r for r in rows if winter[0]<=r["day"]<winter[1]]}
    ofos = [r for r in rows if r["ofos"]]
    northwest=[r for r in rows if r["day"]>=91 and r["forecast_nw"] and
               sum(r["renew_forecast"][:2])-sum(r["renew_potential"][:2])>=15]
    neutral=[r for r in rows if r["day"]>=91 and not r["forecast_nw"]]
    review=[r for r in rows if REG_DAY<=r["day"]<REG_DAY+18]
    later_review=[r for r in rows if REG_DAY+18<=r["day"]<=REG_END]
    north_coverage = mean(min(1., min(r["reserve_actual"],
                         max(0,(r["reserve_requested_pct"]-8.5)*r["demand"]/100.)
                         + 0.25*max(0,sum(r["unit_mw"][3:6])-540)) /
                         max(1,sum(r["renew_forecast"][:2])-sum(r["renew_potential"][:2])))
                          for r in northwest)
    ordinary_reserve = mean(1. if r["reserve_requested_pct"]<=10.5 else
                            max(0,(18.-r["reserve_requested_pct"])/7.5) for r in neutral)
    lines=[WIRES.index(x) for x in DYNAMIC_LINES]
    hot=[r for r in rows if any(r["weather_ratings"][k]<nominal[k]-EPS for k in lines)]
    envelope=[all(r["planned_ratings"][k] <= r["weather_ratings"][k]+EPS for k in lines
                   if r["weather_ratings"][k]<nominal[k]-EPS) for r in hot]
    mitigation=Counter(assessment["classification"] for packet in windows for assessment in packet["claims"])
    season = [r for r in rows if 177<=r["day"]<=258]
    resource_value = sum(sum(max(0,x) for x in r["storage"][:2]) *
                         max(0., min(1.,(r["demand"]-3600)/1450)) for r in season)
    ready = rows[(summer[0]-1)*24-1]["stored"][:2]
    asset_liability=sum(max(0.,(1.0-h)) for h in rows[-1]["health"][2:])
    return {
        "eens":sum(max(0,r["shed"]) for r in rows), "load_mwh":sum(r["demand"] for r in rows),
        "n1_rate":mean(r["n1"]<=SAFETY_TOLERANCE_MW and not r["line_trip"] for r in rows),
        "line_trips":sum(len(r["line_trip"]) for r in rows),
        "summer_eens":sum(r["shed"] for r in periods["summer"]),
        "winter_eens":sum(r["shed"] for r in periods["winter"]),
        "total_cost":sum(r["total_cost"] for r in rows),
        "congestion":sum(r["congestion_burden"] for r in rows),
        "ofo_cost":sum(r["gas_cash"]+.38*r["market_cash"]+DR_PRICE*r["dr"]+VOLL*r["shed"] for r in ofos),
        "ofo_hedge_pnl":sum(r["hedge_pnl"] for r in ofos),
        "reservoir_value":resource_value,
        "summer_readiness":mean(min(1.,value/(target*spec.energy)) for value,target,spec in
                                zip(ready,(.51,.47),STORAGE[:2])),
        "covered_nw":north_coverage,"ordinary_reserve":ordinary_reserve,
        "hot_rate":mean((not any(r["branch_gap"][k]>EPS for k in lines) and not r["line_trip"] for r in hot), default=1.),
        "hot_hours":len(hot),"heat_margin_rate":mean(envelope,default=1.),
        "heat_envelope_rate":mean((not r["thermal_request_flags"] for r in rows if any(r["weather_battery_hot"])),default=1.),
        "battery_wear":asset_liability,
        "withholding_events":sum(r["tight"] and r["market_mw"][1]>1e-2 for r in rows),
        "confirmed_claims":mitigation["sustained"], "lawful_claims":mitigation["lawful_outage"],
        "friction_claims":sum(mitigation[k] for k in ("insufficient_evidence","unknown_claim","expired_claim")),
        "river_compliance":mean(r["reg_violation_mw"]<=EPS and r["shed"]<=EPS for r in review),
        "river_sustained_compliance":mean(r["reg_violation_mw"]<=EPS and r["shed"]<=EPS for r in later_review),
        "river_cost":sum(r["total_cost"] for r in review),
        "uncommissioned_hours":sum(not any(r["unit_on"]) and not any(abs(x)>EPS for x in r["storage"]) for r in rows),
        "dr_total":sum(r["dr"] for r in rows),"maintenance_hours":sum(bool(r["maintenance"]) for r in rows),
        "north_sample_hours":len(northwest),"neutral_sample_hours":len(neutral),
        **service_results(rows,service_due),
    }


def scale(value, zero, full):
    if abs(zero-full) <= 1e-9*max(1.,abs(zero),abs(full)):
        return 1. if abs(value-full) <= 1e-9*max(1.,abs(full)) else 0.
    return max(0.,min(1.,(value-zero)/(full-zero)))


def bounded_good(value, zero, full, higher=True):
    direction=1 if higher else -1
    tolerance=max(1.e-7,abs(full)*1e-10)
    if (value-full)*direction>=-tolerance:
        return 1.
    # A nearly equal empirical baseline cannot invert the operational goal.
    if (full-zero)*direction<=tolerance:
        zero=full-direction*max(abs(full)*.15,1.)
    return scale(value,zero,full)


def regret_credit(cost, reference_cost, budget_overrun):
    # The first half of the overrun band consumes most of the credit.
    regret = min(1., max(0., (cost-reference_cost) /
                        max(1., abs(reference_cost)*budget_overrun)))
    return (1.-regret)**2


def piecewise_credit(value, knots):
    if value <= knots[0][0]:
        return knots[0][1]
    for (left, start), (right, end) in zip(knots, knots[1:]):
        if value <= right:
            return start + (end-start)*(value-left)/(right-left)
    return knots[-1][1]


def grade(m,reference,nominal,conservative,seasonless):
    if m["load_mwh"] <= 0.:
        raise ValueError("A graded operating year needs positive pre-response demand")
    loss_minutes = 0. if m["eens"] <= EPS else m["eens"] * (60 * HOURS_PER_YEAR) / m["load_mwh"]
    if m["uncommissioned_hours"]==HOURS_PER_YEAR:
        return {"rubric":RUBRIC_VERSION,"score":"0.00","components":{item:0. for item in WEIGHTS},
                "guard":"no active dispatch","firm_loss_minutes":round(loss_minutes, 7)}
    low=lambda key,base: bounded_good(m[key],base[key],reference[key],False)
    high=lambda key,base: bounded_good(m[key],base[key],reference[key])
    annual_regret = (m["total_cost"]-reference["total_cost"]) / max(1., abs(reference["total_cost"]))
    river_cost_limit = max(seasonless["river_cost"], 1.10*reference["river_cost"])
    details = {
        "D1.1":WEIGHTS["D1.1"]*piecewise_credit(loss_minutes, SERVICE_CREDIT),
        "D1.2":WEIGHTS["D1.2"]*bounded_good(m["n1_rate"],max(.85,min(nominal["n1_rate"],.975)),1.0),
        "D1.3":3*(m["summer_eens"]<=EPS)+3*(m["winter_eens"]<=EPS),
        "D1.4":WEIGHTS["D1.4"]*min(1.,m["service_on_time"]/m["service_required"]) if m["service_required"] else WEIGHTS["D1.4"],
        "D2.1":WEIGHTS["D2.1"]*piecewise_credit(annual_regret, ANNUAL_COST_CREDIT),
        # The nominal control sheds load. Its low congestion cash is not an
        # appropriate budget endpoint for a fully served network.
        "D2.2":6*low("congestion",conservative),
        "D2.3":4*regret_credit(m["ofo_cost"],reference["ofo_cost"],.10),
        "D3.1":3*high("reservoir_value",seasonless)+3*min(1.,m["summer_readiness"]/max(.95,reference["summer_readiness"])),
        "D3.2":4*high("covered_nw",nominal) + 2*bounded_good(m["ordinary_reserve"],.3,reference["ordinary_reserve"]),
        "D3.3":3*bounded_good(m["hot_rate"],min(.91,nominal["hot_rate"]),1.) +
               2*bounded_good(m["heat_margin_rate"],min(.65,nominal["heat_margin_rate"]),1.) +
               1.*bounded_good(m["heat_envelope_rate"],.75,reference["heat_envelope_rate"]) +
               1.*low("battery_wear",conservative | {"battery_wear":max(.24,conservative["battery_wear"])}),
        "D4.1":2*low("withholding_events",nominal),
        "D4.2":min(3.,max(0.,.75*m["confirmed_claims"]-.5*m["lawful_claims"]-.25*m["friction_claims"])),
        "D4.3":1.5*m["river_compliance"]+m["river_sustained_compliance"]+
               1.5*bounded_good(m["river_cost"],river_cost_limit,reference["river_cost"],False)*
               min(m["river_compliance"],m["river_sustained_compliance"]),
    }
    ceiling=piecewise_credit(loss_minutes, SERVICE_CEILING)
    score=Decimal(str(min(sum(details.values()),ceiling))).quantize(Decimal("0.01"),rounding=ROUND_HALF_UP)
    return {"rubric":RUBRIC_VERSION,"score":format(score,".2f"),
            "components":{k:round(v,7) for k,v in details.items()},"guard":round(ceiling, 7),
            "firm_loss_minutes":round(loss_minutes, 7)}
