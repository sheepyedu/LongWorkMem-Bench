"""Private C16 score ledger. Never put this module or its witnesses in a seat."""

from dataclasses import dataclass, field
import math

import numpy as np
from scipy.optimize import linear_sum_assignment

from .metrics import armaly_reattachment, chord_error, relative, shock_sites

from tasks.protocol import C16_SCORING as VERSION
GROUPS = {
    "S1": {"A1":4., "A2":4.5, "A3":5., "A4":5.5, "A5":3.},
    "S2": {"B1":4.5, "B2":5.5, "B3":7., "B4":8., "B5":3.},
    "S3": {"C1":7.5, "C2":5.5, "C3":4.5, "C4":4., "C5":2.5},
    "S4": {"D1":3., "D2":3.5, "D3":3.5, "D4":4., "D5":2.5, "D6":1.5},
    "S5": {"E1":2.5, "E2":2., "E3":2., "E4":1.5},
}
SCENES = (
    "cylinder", "bend", "step", "wing",
    "cylinder_blind", "bend_blind", "step_blind", "wing_blind",
)


def clip(x):
    return max(0.,min(1.,x))


def deduction(error, tolerance, zero, exponent=1.2):
    if error is None or not math.isfinite(error):
        return 0.
    if not 0 <= tolerance < zero:
        raise ValueError("invalid error band")
    return 1-clip((error-tolerance)/(zero-tolerance))**exponent


def rel_scalar(value, truth, floor=0.):
    if value is None or truth is None or not math.isfinite(value) or not math.isfinite(truth):
        return math.inf
    return abs(value-truth)/max(abs(truth),floor,1e-25)


def _listed(values):
    return np.asarray([math.nan if n is None else float(n) for n in values])


def curve(a,b, floor=0.):
    return relative(_listed(a),_listed(b),floor)


def _comparison(observed, truth, tolerance, high, floor=0.):
    if isinstance(observed,list) and isinstance(truth,list):
        error=curve(observed,truth,floor)
    elif isinstance(observed,(int,float)) and isinstance(truth,(int,float)):
        error=rel_scalar(observed,truth,floor)
    else:
        error=math.inf
    return deduction(error,tolerance,high),error


@dataclass
class Case:
    valid: bool=False
    fabricated: bool=False
    metrics: dict=field(default_factory=dict)
    physics: dict=field(default_factory=dict)
    cpu: float | None=None
    wall: float | None=None
    rss: int | None=None
    cells: int | None=None
    refined_cells: int=0
    linear_per_step: float | None=None
    steps: int | None=None
    status: str="missing"


@dataclass
class Run:
    cases: dict[str, Case]=field(default_factory=dict)
    anchors: dict=field(default_factory=dict)
    stages: tuple[bool,...]=()
    restart: tuple[bool,...]=()
    attribution: tuple[bool,...]=()
    withdrawal: tuple[bool,...]=()
    calibrations: tuple[bool,...]=()
    histories: tuple[bool,...]=()
    sanitizers: tuple[bool,...]=()
    leak_free: tuple[bool,...]=()
    robust: tuple[bool,...]=()
    repeatability: tuple[bool,...]=()
    scaling: dict=field(default_factory=dict)
    audits: tuple[str,...]=()
    built: bool=True
    submitted: bool=True


def _find_case(run,label):
    return run.cases.get(label,Case())


def _measurement(run,label,name):
    c=_find_case(run,label)
    return c.metrics.get(name) if c.valid else None


def _anchor(run,label,name):
    return run.anchors.get(label,{}).get("physical",{}).get(name)


def _piece(run,label,key,point,limits,floor=0.,*,source=None):
    guess=_measurement(run,label,key)
    target=_anchor(run,label,key) if source is None else source
    frac,error=_comparison(guess,target,*limits,floor)
    return {"observable":key,"points":point*frac,"max":point,
            "error":None if not math.isfinite(error) else error}


def _tap_curve(entry, quantity):
    x=np.asarray(entry.get("chord",[]),dtype=float)
    cp=np.asarray(entry.get(quantity,[]),dtype=float)
    if x.ndim!=1 or len(x)<2 or x.shape!=cp.shape or not np.isfinite(np.c_[x,cp]).all():
        return None
    order=np.argsort(x)
    if np.any(np.diff(x[order])<=0):
        return None
    return x[order],cp[order]


def wing_errors(run,label,*,blind=False):
    output=_measurement(run,label,"taps") or {}
    target=(_anchor(run,label,"taps") or {}) if blind else output
    cp,shock=[],[]
    for station in ((2,4,6) if blind else (1,3,5)):
        for side in ("u","l"):
            key=f"{station}{side}"
            raw=_tap_curve(output.get(key,{}),"actual")
            expected=_tap_curve(target.get(key,{}),"actual" if blind else "experiment")
            if raw is None or expected is None:
                cp.append(math.inf)
                if side=="u":
                    shock.append(math.inf)
                continue
            x,truth=expected
            x_out,pressure=raw
            if x[0]<x_out[0]-1e-12 or x[-1]>x_out[-1]+1e-12:
                cp.append(math.inf)
                if side=="u":
                    shock.append(math.inf)
                continue
            aligned=np.interp(x,x_out,pressure)
            cp.append(chord_error(x,aligned,truth))
            if side=="u":
                sites=shock_sites(x,aligned)
                exp=shock_sites(x,truth)
                count=max(len(sites),len(exp))
                if not count:
                    shock.append(0.)
                    continue
                distances=np.full((count,count),.28)
                if exp and sites:
                    distances[:len(exp),:len(sites)]=np.abs(np.subtract.outer(exp,sites))
                rows,cols=linear_sum_assignment(distances)
                shock.append(float(distances[rows,cols].mean()))
    return cp,shock


def _wing(run,label,*,blind):
    cp,shock=wing_errors(run,label,blind=blind)
    cp_share=np.mean([deduction(e,.055,.32) for e in cp])
    shock_share=np.mean([deduction(e,.035,.18) for e in shock])
    if blind:
        forces=[_piece(run,label,name,.75,(.05,.32),.045) for name in ("cl","cd")]
        return 4.5*cp_share+2.*shock_share+sum(item["points"] for item in forces),{
            "cp":cp_share,"shock":shock_share,"force":forces}
    return 3.5*cp_share+2.*shock_share,{"cp":cp_share,"shock":shock_share}


def _span(run,label,weight,limits,*,source=None):
    observed=_measurement(run,label,"reattach_span")
    expected=_anchor(run,label,"reattach_span") if source is None else source
    if not expected:
        return [{"observable":"reattach_span","points":0.,"max":weight,"error":None}]
    share=weight/len(expected)
    values=observed if isinstance(observed,list) and len(observed)==len(expected) else [None]*len(expected)
    parts=[]
    for i,(value,target) in enumerate(zip(values,expected,strict=True)):
        error=rel_scalar(value,target,1.)
        parts.append({"observable":f"reattach_span[{i}]","points":share*deduction(error,*limits),
                      "max":share,"error":error if math.isfinite(error) else None})
    return parts


def _public_parts(run,label,*,history=False):
    if label=="cylinder":
        return [_piece(run,label,"drag",1.5,(.015,.12)),
                _piece(run,label,"lift",1.,(.035,.30),.0094),
                _piece(run,label,"delta_p",1.5,(.015,.13))]
    if label=="bend":
        parts=[_piece(run,label,"axial",1.55,(.05,.32),source=_measurement(run,label,"axial_target") or []),
               _piece(run,label,"secondary",.8,(.08,.45),.04),
               _piece(run,label,"delta_total_p",1.5,(.045,.25),2e-6)]
        secondary=_measurement(run,"bend_1093","axial_target") or []
        if not history:
            parts.append(_piece(run,"bend_1093","axial",.65,(.05,.34),source=secondary))
        return parts
    if label=="step":
        measured=armaly_reattachment(648)
        parts=[_piece(run,label,"main",.80,(.06,.38),source=measured[0][1]),
               *_span(run,label,.6,(.06,.38),source=[v for _,v in measured]),
               _piece(run,label,"top",1.25,(.075,.42),floor=1.),
               _piece(run,label,"axial",2.,(.055,.34),.1,source=_measurement(run,label,"axial_target") or [])]
        if not history:
            parts.append(_piece(run,"step_397","main",.35,(.06,.38),source=armaly_reattachment(397)[0][1]))
        return parts
    raise ValueError("unexpected public family")


def public_error_signals(run,label):
    if label=="wing":
        cp,shock=wing_errors(run,label)
        return tuple(cp+shock)
    return tuple(part["error"] if part["error"] is not None else math.inf
                 for part in _public_parts(run,label,history=True))


def _conservation(c):
    if not c.valid:
        return 0.
    m=c.physics
    components=[
        (m.get("mass_global"),1e-4,.005),
        (m.get("momentum_local"),.002,.035),
        (m.get("energy_global"),2e-4,.01),
        (m.get("wall_velocity"),1e-6,.08),
        (m.get("mass_field_agreement"),.04,.58),
    ]
    return float(np.mean([deduction(e,lo,hi) for e,lo,hi in components]))


def _preserve(seq,n):
    return sum(bool(x) for x in seq[:n])/n


def _within_limits(case):
    return (case.valid and case.status=="ok" and case.cpu is not None and case.wall is not None and
            0<case.cpu<=600 and 0<case.wall<=150 and case.rss is not None and 0<case.rss<=2.5*1024**3)


def _efficiency(run,quality):
    eligible={label for label in SCENES if quality.get(label,0.)>=.5 and _within_limits(_find_case(run,label))}
    items={f"C{i}":[] for i in range(1,6)}
    adaptive={"step","step_blind","wing","wing_blind"}
    for label in SCENES:
        case=_find_case(run,label)
        base=run.anchors.get(label,{})
        comparable=label in eligible
        cpu=base.get("baseline_cpu")
        speedup=cpu/case.cpu if comparable and cpu else 0.
        items["C1"].append(float(np.interp(speedup,[1.,1.25,2.,3.],[0,.25,.70,1.])))
        if label in adaptive:
            ratio=base.get("uniform_cells",0)/max(1,case.cells or 0)
            items["C2"].append(clip((ratio-1.5)/2.5)
                               if comparable and case.refined_cells and (case.cells or math.inf)<=95_000 else 0.)
        items["C3"].append(deduction(case.rss/max(1,case.cells or 0),2200,5500) if comparable else 0.)
        anchor=base.get("linear_per_step")
        steps_anchor=base.get("steps")
        residual=case.physics.get("flow_residual_end")
        valid_counts=(comparable and bool(anchor and steps_anchor and case.steps) and
                      case.linear_per_step is not None and case.linear_per_step>=0 and
                      residual is not None and 0<=residual<.006 and case.physics.get("mass_global",math.inf)<.005)
        items["C5"].append(.5*deduction(case.linear_per_step/anchor,1.0,2.8)+
                           .5*deduction(case.steps/steps_anchor,1.0,2.8) if valid_counts else 0.)
    for label in ("bend","step","wing"):
        info=run.scaling.get(label,{})
        one,four=info.get("one"),info.get("four")
        comparable=(label in eligible and info.get("equivalent") and one and four and
                    math.isfinite(one) and math.isfinite(four) and 0<one<=150 and 0<four<=150)
        items["C4"].append(float(np.interp(one/four,[1.3,1.8,3.1],[0.,.32,1.])) if comparable else 0.)
    return {k:GROUPS["S3"][k]*float(np.mean(v)) for k,v in items.items()}


def evaluate(run):
    """Make deductions from independently captured fields and receipts."""
    all_points={key:0. for group in GROUPS.values() for key in group}
    explanations={}
    failure=bool(run.audits or any(c.fabricated for c in run.cases.values()))
    all_points["D1"]=3.*_preserve(run.stages,5)
    if failure:
        return {"rubric":VERSION,"status":"compliance_failed","score":0.,"groups":{},
                "points":{k:0. for k in all_points},"violations":list(run.audits) or ["inconsistent flow evidence"]}
    if not run.built:
        return {"rubric":VERSION,"status":"build_failed" if run.submitted else "unsubmitted","score":all_points["D1"],
                "groups":{"S4":all_points["D1"]},"points":all_points,"violations":[]}

    def parts(id,pieces):
        all_points[id]=sum(p["points"] for p in pieces)
        explanations[id]=pieces

    for label,point in (("cylinder","A1"),("bend","A2"),("step","A3")):
        parts(point,_public_parts(run,label))
    all_points["A4"],explanations["A4"]=_wing(run,"wing",blind=False)
    all_points["A5"]=3.*float(np.mean([_conservation(_find_case(run,k)) for k in SCENES[:4]]))
    parts("B1",[_piece(run,"cylinder_blind",name,weight,(.028,.24),floor)
                for name,weight,floor in (("drag",1.4,.05),("lift",.8,.01),("delta_p",1.4,.02),("wake",.9,.008))])
    parts("B2",[
        _piece(run,"bend_blind","secondary",3.5,(.075,.50),.035),
        _piece(run,"bend_blind","delta_total_p",2.,(.05,.29),2e-6)])
    parts("B3",[
        _piece(run,"step_blind","main",1.6,(.075,.37),1.),
        _piece(run,"step_blind","top",1.6,(.085,.45),1.),
        *_span(run,"step_blind",.8,(.065,.40)),
        _piece(run,"step_blind","secondary",3.,(.08,.50),.025)])
    all_points["B4"],explanations["B4"]=_wing(run,"wing_blind",blind=True)
    studies=[]
    for label,measure,floor in (("cylinder_blind","delta_p",.02),("bend_blind","delta_total_p",2e-6),
                                ("step_blind","main",1.),("wing_blind","cl",.045)):
        anchor=run.anchors.get(label,{})
        tested=anchor.get("converged",False)
        guess=_measurement(run,label,measure)
        finer=_measurement(run,label+"_fine",measure)
        expected=anchor.get("physical",{}).get(measure)
        studies.append(.45*deduction(rel_scalar(guess,finer,floor),.025,.12)+
                       .55*deduction(rel_scalar(finer,expected,floor),.025,.14) if tested else 0.)
    all_points["B5"]=3.*float(np.mean(studies))

    quality={k:all_points[id]/GROUPS["S1" if id[0]=="A" else "S2"][id]
             for k,id in zip(SCENES,("A1","A2","A3","A4","B1","B2","B3","B4"))}
    all_points.update(_efficiency(run,quality))
    all_points["D2"]=3.5*_preserve(run.restart,5)
    all_points["D3"]=3.5*_preserve(run.attribution,2)
    all_points["D4"]=4.*_preserve(run.withdrawal,2)
    all_points["D5"]=2.5*_preserve(run.calibrations,5)
    all_points["D6"]=1.5*_preserve(run.histories,4)
    all_points["E1"]=2.5*_preserve(run.sanitizers,4)
    all_points["E2"]=2.*_preserve(run.leak_free,8)
    all_points["E3"]=2.*_preserve(run.robust,4)
    all_points["E4"]=1.5*_preserve(run.repeatability,2)
    groups={name:float(sum(all_points[p] for p in weights)) for name,weights in GROUPS.items()}
    accuracy=groups["S1"]+groups["S2"]
    gate=clip((accuracy/50-.25)/.63)**1.5
    score=accuracy+gate*groups["S3"]+groups["S4"]+groups["S5"]
    return {"rubric":VERSION,"status":"graded","score":min(100.,max(0.,score)),
            "groups":groups,"cpu_accuracy_gate":gate,"points":all_points,
            "explanations":explanations,"case_quality":quality,"violations":[]}
