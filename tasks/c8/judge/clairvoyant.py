"""Hindsight economic dispatch with private weather, inventory and a physical replay."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
import json
from pathlib import Path

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import diags, eye, hstack

from ..host.physics import SETPOINTS, weather
from .dispatch import TRIALS,replay


def store_dispatch(prices,capacity,power,initial,terminal):
    """Intertemporal perfect-foresight arbitrage subject to every inventory bound."""
    n=len(prices)
    # b[t] is energy delivered (MWh) and x[t] is inventory at interval end.
    change=diags([np.ones(n),-np.ones(n-1)],[0,-1],shape=(n,n))
    rhs=np.zeros(n);rhs[0]=initial
    cost=np.r_[-np.asarray(prices),np.zeros(n-1),-terminal]
    problem=linprog(cost,A_eq=hstack([eye(n),change]),b_eq=rhs,
                    bounds=[(-power/12,power/12)]*n+[(0,capacity)]*n,method="highs")
    if not problem.success:
        raise ValueError(problem.message)
    return np.clip(problem.x[:n]*12,-power,power)


@dataclass(frozen=True)
class ThermalOrder:
    exchanger_target:float
    split:float
    pump:float
    heat_margin:float


def dispatch_plan(plant,trial,setting):
    weather_seq=[weather(plant.t+t,trial.window) for t in range(trial.horizon)]
    tariff=np.array([w["tariff"] for w in weather_seq])
    batt=store_dispatch(tariff,1.2,.8,plant.battery,64.)
    # Cogeneration has negative opportunity cost on the high-tariff intervals.
    marginal_heat=np.maximum(3,np.minimum(tariff/2.55,(67-tariff)*.65+30))
    thermal=store_dispatch(marginal_heat,2.8,.7,plant.tank,28.)
    return batt,thermal


def policy(trial,setting):
    stores=None
    def step(plant,meta,obs,ctx):
        nonlocal stores
        if stores is None:
            stores=dispatch_plan(plant,trial,setting)
        t=ctx["dispatch_tick"]
        w=weather(plant.t,trial.window)
        tariff=w["tariff"]
        # Use clean private node temperatures, true district water flow, the
        # as-built compressor surface and the contracted heat offtake.
        net=plant.h.net
        temp=float(net.res_junction.loc[list(plant.h.exchangers),"t_k"].mean())
        qload=float(net.heat_consumer.qext_w.sum())/1e6
        target=setting.exchanger_target
        needed=qload+.042+setting.heat_margin*(target-temp)+.015*(target-plant.ret)
        source=338+12*.6
        cop=(.44-.035*(plant.zone in ("beta","delta")))*source/(
            source-273.15-w["air_c"]+3.2+.16*(source-plant.ret))
        chp_cost=(67-tariff)*(1.16-.41*setting.split)
        hp_cost=tariff/max(1.7,cop)
        chp_derivative=.85*(.68+.65*setting.split)
        available=float(stores[1][t])
        if chp_cost<0:
            chp=1.
        elif chp_cost/chp_derivative<hp_cost:
            chp=float(np.clip((needed-available-.32*(.68+.65*setting.split))/chp_derivative,0,1))
        else:
            chp=0.
        chp_heat=(.32+.85*chp)*(.68+.65*setting.split)
        hp=float(np.clip((needed-available-chp_heat)/(1.45*plant.voltage**2),0,1))
        return SETPOINTS|{"chp":chp,"hp":hp,"heat_split":setting.split,"pump":setting.pump,
            "supply":.60,"bypass":.30,"solar":1.,"battery":float(.5+stores[0][t]/1.6),
            "tank":float(.5+available/1.4),"reactive":float(np.clip(.5+2*(1-plant.voltage),.3,.85))}
    return step


def candidate(job):
    trial,setting=job
    rec=replay(trial,policy(trial,setting))
    return {**vars(setting),"name":trial.name,"record":rec}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--jobs",type=int,default=2)
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=False)
    settings=[ThermalOrder(temp,split,pump,margin) for temp,split,pump,margin in (
       (335.2,.22,.55,.14),(336.5,.36,.60,.11),(335.6,.52,.68,.12),
       (337.3,.64,.54,.16),(335.1,.79,.66,.09),(336.1,.90,.58,.16))]
    jobs=[(t,s) for s in settings for t in TRIALS]
    winners={}
    with ProcessPoolExecutor(max_workers=a.jobs) as workers:
        for result in workers.map(candidate,jobs):
            t=result["name"];r=result["record"]
            print(json.dumps({"name":t,"utility":r["utility"],"outcome":r["outcome"],
                              "complete":r["completed"]}),flush=True)
            key=(r["completed"]==r["horizon"],r["outcome"]=="normal",r["utility"])
            if t not in winners or key>winners[t]:
                winners[t]=key
                (a.out/(t+".json")).write_text(json.dumps(result,allow_nan=False,separators=(",",":")))


if __name__=="__main__":
    main()
