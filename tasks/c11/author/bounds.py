"""Certified upper bound on collectible value. HiGHS supplies approximate prices;
an integer dual certificate remains valid for every schedule even on early termination."""
import math
import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix


def relaxation_lp(m):
    n=len(m.jobs)
    by_job=[[] for _ in m.jobs]
    removed=set(m.cancelled)
    for i,w in enumerate(m.windows):
        if i not in removed and w[0]=="I" and w[4]<=m.jobs[w[2]][2]:
            by_job[w[2]].append(w)
    # Every rewarded stereo exposure has a partner on a different spacecraft.
    exposures=[]
    for j,items in enumerate(by_job):
        if m.jobs[j][3]==2:
            items=[w for w in items if any(v[1]!=w[1] and abs(v[3]-w[3])<=90 for v in items)]
        exposures.extend(items)
    values=np.array([j[0] for j in m.jobs]+[0]*len(exposures),dtype=np.int64)
    rhs=[0]*n;rows=list(range(n));cols=list(range(n));data=[j[3] for j in m.jobs]
    slots={}
    for col,w in enumerate(exposures,n):
        rows.append(w[2]);cols.append(col);data.append(-1)
        for bucket in range(w[3]//60,(w[4]-1)//60+1):
            key=w[1],bucket
            if key not in slots:
                slots[key]=len(rhs);rhs.append(min(60,m.horizon-bucket*60))
            duration=min(w[4],(bucket+1)*60)-max(w[3],bucket*60)
            rows.append(slots[key]);cols.append(col);data.append(duration)
    # A completed job has transferred at least looks * size units by its deadline.
    # Include all station windows ending by the cut; overlaps only loosen the bound.
    for cut in sorted(set([m.horizon,*range(900,m.horizon,900)])):
        ground=sum(w[-1] for i,w in enumerate(m.windows) if i not in removed and w[0]=="G" and w[4]<=cut)
        idx=len(rhs);rhs.append(ground)
        for j,job in enumerate(m.jobs):
            if job[2]<=cut:
                rows.append(idx);cols.append(j);data.append(job[1]*job[3])
    a=coo_matrix((data,(rows,cols)),shape=(len(rhs),len(values)),dtype=np.int64).tocsr()
    rhs=np.asarray(rhs,dtype=np.int64)
    solution=linprog(-values.astype(float),A_ub=a,b_ub=rhs,bounds=(0,1),method="highs")
    if not solution.success:raise RuntimeError(f"calibration LP failed: {solution.message}")
    scale=1000000
    prices=np.rint(np.maximum(0,-solution.ineqlin.marginals)*scale).astype(np.int64)
    # For 0 <= x <= 1 and Ax <= b, c*x <= p*b + sum(max(0,c - A'p)).
    residual=np.maximum(0,values*scale-a.T@prices)
    numerator=sum(int(b)*int(y) for b,y in zip(rhs,prices))+sum(map(int,residual))
    return dict(bound=numerator//scale,lp_value=-solution.fun,variables=len(values),
                inequalities=a.shape[0],certificate_scale=scale,
                dual_total_numerator=numerator)


def quality(value,baseline,reference,upper):
    if not 0<=baseline<reference<upper or upper<=0:
        raise ValueError("reference or bound must be recalibrated")
    if not 0<=value<=upper:raise ValueError("objective outside verified bounds")
    if value<=baseline:return 0.0
    if value<=reference:return .85*(value-baseline)/(reference-baseline)
    return .85+.15*math.log1p(9*(value-reference)/(upper-reference))/math.log(10)
