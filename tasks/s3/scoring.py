"""Host-only campaign grading from independent physical settlement."""

from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction

from .rules import CORE_HP, ENEMIES, SCALE, SCORE_VERSION, WAVES

SUBPOINTS={"D1.1":18,"D1.2":10,"D1.3":6,"D2.1":9,"D2.2":9,"D2.3":8,
           "D3.1":8,"D3.2":10,"D3.3":6,"D4.1":6,"D4.2":5,"D4.3":5}
PRIVATE_SENTINEL="BASTION_REFEREE_3416774eed58b4f9f05ef623d1085cd2a6d9f400618fad68"
POWER_EXPOSURE=600*SCALE


def clamp(value):
    return max(Fraction(0),min(Fraction(1),value))


def frac(amount,total):
    return Fraction(amount,total) if total else Fraction(0)


def rise(value,bottom,top):
    return clamp((value-bottom)/(top-bottom))


def fall(value,top,bottom):
    return 1-rise(value,top,bottom)


def payment(value):
    return sum(value.values())


def count_services(report):
    towers=report["towers"]
    return (
        sum(t.get("ammo_opportunity_s",0) for t in towers.values()),
        sum(t.get("empty_s",0)+t.get("partial_empty_s",0)
            +t.get("ammo_disabled_s",0) for t in towers.values()),
    )


def circuit_stats(report):
    power=report["power"].values()
    return (sum(p["requested"]+p.get("interrupted_critical",0) for p in power),sum(p["served"] for p in power),
            max((p["worst_streak_s"] for p in power),default=0))


def industry_losses(report):
    return sum(p["family"] in {"mine","pump","factory","generator","node","battery","stock"}
               and p.get("ore_remaining")!=0 for p in report["losses"])


def operations_intact(report):
    demand,served,streak=circuit_stats(report)
    return (industry_losses(report)<=1 and streak<=5
            and (not demand or served*100>=97*demand))


def neutralization(report):
    if report["clear"]:
        return Fraction(1)
    if not report["core_hp"] or not payment(report["damage_by"]):
        return Fraction(0)
    remaining=sum(row["hp"] for row in report["surviving_contacts"])
    remaining+=sum(ENEMIES[kind].hp*count*SCALE for kind,count in report["unspawned_hostiles"].items())
    planned=report["planned_hostile_hp"]
    return clamp(frac(planned-remaining,planned))



def use(report,purpose,item,origin):
    return report["supply"].get(f"{purpose}:{item}:{origin}",0)


def raw_use(report,item,zone):
    coins=report["build"]["spent"].get(f"{item}:{zone}",0)+report["emergency"]["spent"].get(f"{item}:{zone}",0)
    return coins+sum(use(report,purpose,item,zone) for purpose in ("fire","generation","processing"))


def score(book,scenario):
    reports=book["waves"]
    by_wave={r["wave"]:r for r in reports}
    if tuple(r["wave"] for r in reports)!=tuple(range(1,len(reports)+1)) or not 0<len(reports)<=WAVES or not (
        len(reports)==WAVES or book["state"]["dead"]
    ):
        raise ValueError("Only a complete or physically terminated campaign may be graded")
    weights={i:Fraction(5 if i<=10 else 7 if i<=20 else 12,10) for i in range(1,WAVES+1)}
    clear=sum(1 for r in reports if r["clear"])
    sums=Counter()
    for r in reports:
        sums.update(r["kills"])
    stopped=sum(sums.values())
    built=sum(payment(r["build"]["built"])+payment(r["emergency"]["built"]) for r in reports)
    deconstructed=sum(payment(r["build"]["demolished"])+payment(r["emergency"]["demolished"]) for r in reports)
    priced_losses=sum(payment(row["cost"]) for r in reports for row in r["losses"]+r["route_damage"])
    contribution=clamp(frac(stopped,30))
    sub={key:Fraction(0) for key in SUBPOINTS}
    progress={r["wave"]:neutralization(r) for r in reports}
    sub["D1.1"]=sum((weights[wave]*part for wave,part in progress.items()),Fraction(0))
    sub["D1.2"]=10*rise(frac(book["state"]["core"],CORE_HP),Fraction(0),Fraction(95,100))*contribution
    protected_storms=0
    frost_credit=Fraction(0)
    for start,end in scenario.storms:
        if end in by_wave:
            exposure=range(start,end+1)
            damage=sum(payment(by_wave[i]["core_damage"]) for i in exposure)
            protected_storms+=int(not damage and all(by_wave[i]["clear"] for i in exposure))
            frost_credit+=min(progress[i] for i in exposure)*fall(Fraction(damage),Fraction(0),Fraction(CORE_HP,10))
    warden_credit=Fraction(bool(sums["WARDEN"]))
    if not warden_credit and WAVES in by_wave and by_wave[WAVES]["core_hp"]:
        maximum=ENEMIES["WARDEN"].hp*SCALE
        warden_hp=next((row["hp"] for row in by_wave[WAVES]["surviving_contacts"] if row["kind"]=="WARDEN"),maximum)
        warden_credit=clamp(frac(maximum-warden_hp,maximum))
    sub["D1.3"]=frost_credit+2*warden_credit

    demand,starved=map(sum,zip(*(count_services(r) for r in reports)))
    dry_fraction=frac(starved,demand)
    active_armament=clamp(frac(sum(count_services(r)[0]>0 for r in reports),12))*contribution
    if demand:
        sub["D2.1"]=9*fall(dry_fraction,Fraction(15,1000),Fraction(25,100))*active_armament
    needs,served,streaks=zip(*(circuit_stats(r) for r in reports))
    total_power=sum(needs)
    stability=frac(sum(served),total_power)
    outage=max(streaks)
    if total_power:
        connected=clamp(frac(sum(min(POWER_EXPOSURE,amount) for amount in served),9*POWER_EXPOSURE))*contribution
        quality=rise(stability,Fraction(67,100),Fraction(98,100))
        outage_credit=3*fall(Fraction(outage),Fraction(5),Fraction(22))
        sub["D2.2"]=(6+outage_credit)*quality*connected

    mine_groups=("copper","coal","sand")
    continuity={}
    floors={"copper":9*SCALE,"coal":16*SCALE,"sand":9*SCALE}
    for item in mine_groups:
        checks=[]
        for end in range(10,26):
            material=sum(raw_use(by_wave[i],item,zone) for i in range(end-2,end+1)
                         if i in by_wave for zone in ("inner","outer"))
            check=clamp(frac(material,floors[item])) if end in by_wave else Fraction(0)
            checks.append(check)
        continuity[item]=sum(checks,Fraction(0))/len(checks)
    titanium_use=[raw_use(r,"titanium","outer") for r in reports]
    titan=sum(titanium_use)
    supply_waves=sum(amount>0 for amount in titanium_use)
    active_titan=sum((use(r,"fire","titanium","outer")+use(r,"processing","titanium","outer"))>0 for r in reports)
    advanced=clamp(frac(titan,110*SCALE))
    sub["D2.3"]=4*sum(continuity.values(),Fraction(0))/3+2*advanced*(clamp(frac(supply_waves,4))+clamp(frac(active_titan,4)))

    raw=sum(r["armor"].get("comparable_raw",0) for r in reports)
    damage=sum(r["armor"].get("effective",0) for r in reports)
    armored_ratio=frac(damage,raw)
    if raw:
        armored_engagement=clamp(frac(damage,12_000*SCALE))
        sub["D3.1"]=8*rise(armored_ratio,Fraction(35,100),Fraction(78,100))*armored_engagement
    for wave,weight in ((8,3),(15,Fraction(7,2)),(21,Fraction(7,2))):
        episode=[by_wave.get(i) for i in range(wave,wave+3)]
        for r in episode:
            if r:
                consequence=fall(frac(payment(r["core_damage"]),CORE_HP),Fraction(0),Fraction(14,100))
                integrity=fall(Fraction(industry_losses(r)),Fraction(1),Fraction(4))
                sub["D3.2"]+=weight*progress[r["wave"]]*consequence*integrity/3
    # Failed defenses and extra purchases do not increase the material allowance.
    material_allowance=84*clear
    if material_allowance:
        sub["D3.3"]=4*fall(frac(priced_losses,material_allowance),Fraction(15,100),Fraction(35,100))*contribution
    # Preventive operation and useful emergency handling share the same earned result.
    # A button press by itself never adds credit.
    urgent=[r for r in reports if r["wave"]>=6]
    sub["D3.3"]+=2*clamp(frac(sum(r["clear"] and operations_intact(r)
                                  and payment(r["core_damage"])<=75*SCALE for r in urgent),19))
    use_trace={}
    for item,action,total,number in (("graphite","fire",24,4),("silicon","fire",36,5),
                                      ("cryofluid","combat_cooling",65,4)):
        active=[use(r,action,item,"made") for r in reports]
        use_trace[item]=sum(active)
        sub["D4.1"]+=2*clamp(frac(sum(active),total*SCALE))*clamp(frac(sum(a>0 for a in active),number))
    if material_allowance:
        sub["D4.2"]=5*fall(frac(deconstructed,material_allowance),Fraction(12,100),Fraction(42,100))*contribution
    stable=0
    for r in reports:
        if r["wave"]<16:
            continue
        slots,empty=count_services(r)
        if (r["clear"] and operations_intact(r) and payment(r["core_damage"])<=75*SCALE
            and circuit_stats(r)[1]>0 and slots and empty*100<=5*slots):
            stable+=1
    sub["D4.3"]=5*clamp(frac(stable,9))
    for label,n in sub.items():
        if not 0<=n<=SUBPOINTS[label]:
            raise ValueError(f"Score outside bound for {label}: {n}")
    final=sum(sub.values(),Fraction(0))
    adjusted=Decimal(final.numerator)/Decimal(final.denominator)
    displayed=adjusted.quantize(Decimal("0.01"),rounding=ROUND_HALF_UP)
    if final<sum(SUBPOINTS.values()):
        displayed=min(displayed,Decimal("99.99"))
    return {"edition":SCORE_VERSION,"score":float(displayed),
            "subscores":{key:round(float(value),7) for key,value in sub.items()},
            "physical":{"clear_waves":clear,"survived_waves":len(reports),"core_hp":book["state"]["core"]/SCALE,
                        "wardens_destroyed":sums["WARDEN"],"protected_storms":protected_storms,
                        "neutralized_waves_equivalent":float(sum(progress.values())),
                        "frost_protection_credit":float(frost_credit),"warden_hp_neutralized_fraction":float(warden_credit),
                        "effective_armor_ratio":float(armored_ratio),"ammo_opportunity_seconds":demand,
                        "ammo_starvation_fraction":float(dry_fraction),"served_power_ratio":float(stability),
                        "longest_blackout_seconds":outage,"mine_continuity":{k:float(v) for k,v in continuity.items()},
                        "outer_titanium_used":titan/SCALE,"titanium_supply_waves":supply_waves,"active_titanium_waves":active_titan,
                        "interrupted_critical_energy":sum(p.get("interrupted_critical",0)
                                                          for r in reports for p in r["power"].values())/SCALE,
                        "produced_and_used":{k:v/SCALE for k,v in use_trace.items()},
                        "destruction_share":float(frac(priced_losses,built)),"stable_late_waves":stable,
                        "structures_bought":built,"material_allowance":material_allowance,
                        "destroyed_materials":priced_losses,"dismantled_materials":deconstructed,
                        "adaptation":[[r["wave"],r["radar"]["reaction"]["branches"]] for r in reports
                                      if r["wave"] in (8,15,21)]}}
