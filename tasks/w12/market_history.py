"""Independent historical GridSpan clearing prices; no outside market prices enter the solver."""

import argparse
import csv
import gzip
import io
import json
from functools import lru_cache
from pathlib import Path

import numpy as np
from .grid_sim import ZONES, clear_hour
from .settlement import area_means, curves

CACHE=Path(__file__).with_name("sources")/"gridspan_history.csv.gz"


def calculate():
    prices=[]
    mix=curves()
    temps=np.array([r["temperature_c"] for r in mix])
    lo,hi=np.percentile(temps,[.75,98])
    for i,row in enumerate(mix):
        t=temps[i]
        hot=t>=hi
        ice=t<=lo
        demand={z:round(base*(.4+.6*row[z+"_load"]/area_means()[z]),2)
                for z,base in zip(ZONES,(610,1410,300,480))}
        # Historical stress days carry an independently nominated weather-sensitive city block.
        if hot or ice:
            demand["Metro"]+=350 if hot else 450
        gas=round(31+max(0,10-t)*.65+max(0,t-18)*1.2+5*row["North_gas"]/area_means()["North"],2)
        result=clear_hour(demand,temp_c=t,effective=True,scarcity_price=920 if hot else 3800,
                          gas_offer=gas, fuel_index=round(.66+.26*row["Metro_load"]/area_means()["Metro"]+max(0,7-t)*.012,4))
        prices.append([round(result.lmp[z],2) for z in ZONES])
    return prices


@lru_cache(maxsize=1)
def historical():
    with gzip.open(CACHE,"rt") as handle:
        return list(csv.DictReader(handle))


def check_local(pjm,grid):
    # Only boolean checks leave this internal comparison. The two calendars are independent.
    with pjm.open() as f:
        real=[float(list(r.values())[1]) for r in csv.DictReader(f) if r["Date"].startswith("2017-")]
    actual=np.array(real)
    synthetic=np.array(grid)[:,1]
    if actual.shape!=(8760,) or synthetic.shape!=(8760,):
        raise ValueError("Two complete hourly years are required")
    result={}
    for series,key in ((actual,"reference"),(synthetic,"gridspan")):
        q50,q95,q99=np.percentile(series,[50,95,99])
        result[key]={"positive_median":bool(q50>0),"right_tail":bool(q99>q50),
                     "peak_exceeds_double_median":bool(max(series)>2*q50),
                     "nonconstant_daily_blocks":bool(np.count_nonzero(np.ptp(series.reshape(365,24),axis=1))>=300)}
    result["same_wholesale_median_order"]=bool(.1<np.median(synthetic)/np.median(actual)<10)
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("local_pjm_csv",type=Path)
    parser.add_argument("report",type=Path)
    args=parser.parse_args()
    rows=calculate()
    report=check_local(args.local_pjm_csv,rows)
    out=io.StringIO()
    w=csv.writer(out,lineterminator="\n")
    w.writerow(ZONES)
    w.writerows(rows)
    CACHE.write_bytes(gzip.compress(out.getvalue().encode(),mtime=0))
    args.report.write_text(json.dumps(report,indent=2)+"\n")

