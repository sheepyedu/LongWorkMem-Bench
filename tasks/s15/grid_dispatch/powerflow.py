"""Linear dispatch with locational marginal prices and full circuit screening."""

from dataclasses import dataclass
from functools import lru_cache
import warnings

import numpy as np
from scipy.linalg import inv
from scipy.optimize import OptimizeWarning, linprog

from .domain import COST_RESERVE, DR_PRICE, RENEWABLES, RIVALS, VOLL

EPS = 1e-7
GEN = slice(0,12)
RIVAL = slice(12,24)
RENEW = slice(24,29)
DR = slice(29,45)
SHED = slice(45,61)
RESERVE = slice(61,67)
RESERVE_SHORT = 67
SIZE = 68
EMERGENCY_FACTOR = 1.13


@dataclass
class Solution:
    unit: np.ndarray
    rival: np.ndarray
    renewable: np.ndarray
    dr: np.ndarray
    shed: np.ndarray
    reserve: np.ndarray
    reserve_short: float
    flow: np.ndarray
    lmp: np.ndarray
    injection: np.ndarray
    emergency: bool = False


class Network:
    def __init__(self, case):
        self.case = case
        self.incidence = np.zeros((24,16))
        for i,row in enumerate(case.lines):
            self.incidence[i,row["a"]] = 1
            self.incidence[i,row["b"]] = -1
        self.b = np.array([1/x["x"] for x in case.lines])
        buses = ([u.bus for u in case.units for _ in range(2)] +
                 [x[1] for x in RIVALS for _ in range(2)] + [x[1] for x in RENEWABLES] +
                 list(range(16))*2)
        self.node_x = np.zeros((16,SIZE))
        self.node_x[buses, range(SHED.stop)] = 1
        self.reserve_constraints = np.zeros((7,SIZE))
        for i in range(6):
            self.reserve_constraints[i,2*i:2*i+2] = 1
            self.reserve_constraints[i,RESERVE.start+i] = 1
        self.reserve_constraints[6,RESERVE.start:RESERVE_SHORT+1] = -1

    @lru_cache(maxsize=192)
    def matrices(self, opened):
        closed = [i for i in range(24) if i not in opened]
        neighbours = [set() for _ in range(16)]
        for closed_idx in closed:
            a,b = np.flatnonzero(self.incidence[closed_idx])
            neighbours[a].add(b)
            neighbours[b].add(a)
        seen = set()
        islands = []
        for i in range(16):
            if i in seen:
                continue
            connected = {i}
            work = [i]
            while work:
                node = work.pop()
                for new in neighbours[node]-connected:
                    connected.add(new)
                    work.append(new)
            islands.append(tuple(sorted(connected)))
            seen.update(connected)
        amid = self.incidence[closed]
        weighted = self.b[closed,None]*amid
        laplacian = amid.T@weighted
        ptdf = np.zeros((24,16))
        island_matrix = np.zeros((len(islands),16))
        for island_idx,island in enumerate(islands):
            idx = list(island[1:])
            island_matrix[island_idx,list(island)] = 1
            if idx:
                ptdf[np.ix_(closed,idx)] = weighted[:,idx] @ inv(laplacian[np.ix_(idx,idx)])
        h = ptdf @ self.incidence.T
        coefficients = []
        monitor = []
        missing = []
        for outage in closed:
            denom = 1.-h[outage,outage]
            if abs(denom)<EPS:
                # Opening a bridge trips its transfer. Island adequacy
                # requires the pre-contingency bridge transfer to be zero.
                missing.append(outage)
                continue
            lodf = h[:,outage]/denom
            lines = [i for i in closed if i!=outage]
            coefficients.extend(ptdf[lines] + lodf[lines,None]*ptdf[outage])
            monitor.extend(lines)
        if missing:
            coefficients.extend(ptdf[missing])
            monitor.extend(missing)
        n1 = np.array(coefficients).reshape(-1,16)
        return (ptdf,island_matrix,n1,np.asarray(monitor,dtype=int),len(missing))

    def conditions(self, opened, injection, ratings):
        ptdf,islands,n1,monitor,bridges = self.matrices(tuple(opened))
        flow = ptdf@injection
        contingency = n1@injection
        limits = EMERGENCY_FACTOR * ratings[monitor]
        if bridges:
            limits[-bridges:] = 0.
        worst = max(0.,float(np.max(np.abs(contingency)-limits,initial=0.)))
        over = float(np.max(np.abs(flow)-ratings,initial=0.))
        return worst,over

    def solve(self, *, load, storage, solar_wind, units, rivals, dr, limit, reserve,
              preventive, opened=(), preventive_limit=None):
        opened = tuple(sorted(set(opened)))
        ptdf,islands,n1,monitor,bridges = self.matrices(opened)
        net_load = load-storage
        block = []
        price = np.empty(SIZE)
        bounds = []
        for i,(lower,upper,target,value,eligible) in enumerate(units):
            target = min(upper,max(lower,target))
            # First clear the nominated tranche. Incremental balancing is sold
            # at its own marginal offer. True cash is booked outside this LP.
            bounds += [(lower,target),(0.,upper-target)]
            price[2*i:2*i+2] = [value,value+7.]
            block.append(upper)
        for i,(limit_mw,first,second) in enumerate(rivals):
            bounds.extend(((0.,limit_mw*.70),(0.,limit_mw*.30)))
            price[RIVAL.start+2*i:RIVAL.start+2*i+2] = [first,second]
        bounds.extend((0.,max(0.,x)) for x in solar_wind)
        price[RENEW] = -.01
        bounds.extend((0.,min(x,demand)) for x,demand in zip(dr,load))
        price[DR] = DR_PRICE
        bounds.extend((0.,demand) for demand in load)
        price[SHED] = VOLL
        bounds.extend((0.,max(0.,x[4])) for x in units)
        price[RESERVE] = COST_RESERVE
        bounds.append((0.,reserve))
        price[RESERVE_SHORT] = 240.
        prices = np.concatenate((np.array(block),[-reserve]))
        both = np.concatenate((ptdf,-ptdf),axis=0)
        base_ub = np.vstack((both@self.node_x,self.reserve_constraints))
        base_rhs = np.concatenate((np.tile(limit,2)+both@net_load,prices))
        eq = islands@self.node_x
        eq_rhs = islands@net_load
        n1_limit = EMERGENCY_FACTOR * (limit if preventive_limit is None else preventive_limit)[monitor]
        if bridges:
            n1_limit[-bridges:] = 0.
        added = []
        solution = None
        if preventive:
            # Screen all single-line outages. Add the violated constraints
            # until the dispatch is secure or the preventive problem is infeasible.
            for _ in range(7):
                extra = np.array([n1[idx]*sign for idx,sign in added]).reshape(-1,16)
                ub = np.vstack((base_ub,extra@self.node_x))
                rhs = np.concatenate((base_rhs,
                                      np.array([n1_limit[idx] for idx,_ in added])+extra@net_load))
                prefer = self._lp(price,bounds,ub,rhs,eq,eq_rhs)
                if not prefer.success:
                    break
                injection = self.node_x@prefer.x-net_load
                flow_after = n1@injection
                violations = np.abs(flow_after)-n1_limit
                if np.max(violations,initial=0.)<1e-5:
                    solution = prefer
                    multipliers = np.vstack((both,extra))
                    break
                largest = np.argsort(-violations,kind="stable")
                existing = set(added)
                for idx in largest[:32]:
                    item = (int(idx),1. if flow_after[idx]>0 else -1.)
                    if violations[idx]>1e-5 and item not in existing:
                        added.append(item)
        if solution is None:
            solution = self._lp(price,bounds,base_ub,base_rhs,eq,eq_rhs)
            multipliers = both
            added = []
        emergency = not solution.success
        if emergency:
            # Minimum-generation and scheduled charge can clash with a split
            # island. Curtail prior nominations and attempt a secure redispatch
            # before admitting a costly infeasible limit in the telemetry.
            recovery = list(bounds)
            recovery[GEN] = [(0.,hi) for _,hi in bounds[GEN]]
            without_storage = load.copy()
            eq_rhs = islands@without_storage
            rhs = np.concatenate((np.tile(limit,2)+both@without_storage,prices))
            solution = self._lp(price,recovery,base_ub,rhs,eq,eq_rhs)
            net_load = without_storage
            if not solution.success:
                relaxed = np.concatenate((np.full(48,100_000.),prices))
                solution = self._lp(price,recovery,base_ub,relaxed,eq,eq_rhs)
        if not solution.success:
            raise ArithmeticError("DC dispatch could not balance even with emergency curtailment")
        x = solution.x
        injection = self.node_x@x-net_load
        marginals = solution.ineqlin.marginals
        physical_duals = np.concatenate((marginals[:48],marginals[55:]))
        lmp = solution.eqlin.marginals@islands + physical_duals@multipliers
        return Solution(x[GEN].reshape(6,2).sum(axis=1),x[RIVAL].reshape(6,2).sum(axis=1),
                        x[RENEW],x[DR],x[SHED],x[RESERVE],x[RESERVE_SHORT],
                        ptdf@injection,lmp,injection,emergency)

    @staticmethod
    def _lp(price,bounds,a,b,aeq,beq):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore",OptimizeWarning)
            return linprog(price,A_ub=a,b_ub=b,A_eq=aeq,b_eq=beq,bounds=bounds,
                           method="highs-ds",options={"threads":1})
