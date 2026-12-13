"""Attribute external signature tails to the request intervals witnessed by the issuer client."""
from collections import defaultdict
from math import ceil
from statistics import median


def quantiles(values):
    ordered=sorted(values)
    return {"count":len(ordered),"p50_ms":median(ordered),"p95_ms":ordered[ceil(.95*len(ordered))-1],
            "p99_ms":ordered[ceil(.99*len(ordered))-1],"max_ms":ordered[-1]}


def breakdown(begin, signed, intervals):
    if signed<begin:raise ValueError("signature precedes submission")
    row=defaultdict(int)
    last=begin
    for name,start,end in intervals:
        if start<last or end<start:raise ValueError("request intervals overlap or run backwards")
        row["client_gaps"]+=max(0,min(start,signed)-min(last,signed))
        row[name]+=max(0,min(end,signed)-min(start,signed))
        last=end
    row["after_last_reply"]=max(0,signed-last)
    if sum(row.values())!=signed-begin:raise ValueError("request intervals do not cover the observed latency")
    return {key:ns/1e6 for key,ns in row.items()}


def tail_profile(batches, first_sent, receipts):
    groups=defaultdict(list)
    for key,ms in receipts.items():
        groups[first_sent[key]].append(ms)
    # Each batch has one external completion marker for its last witnessed member.
    # Official P99 remains over all offered orders, including missing completions.
    rows=[]
    for index,(begin,calls) in enumerate(batches.items(),1):
        samples=groups.get(begin)
        if samples:
            elapsed=max(samples)
            cutoff=begin+round(elapsed*1e6)
            rows.append({"batch":index,"observed_orders":len(samples),"latency_ms":elapsed,
                         "critical_ms":breakdown(begin,cutoff,calls)})
    if not rows:return {"batches":0,"observed_orders":0,"worst":[]}
    rows.sort(key=lambda r:(r["latency_ms"],r["batch"]))
    tail=rows[ceil(.99*len(rows))-1:]
    labels=sorted({key for r in rows for key in r["critical_ms"]})
    return {"batches":len(rows),"observed_orders":sum(r["observed_orders"] for r in rows),
            "slowest_one_percent_batches":len(tail),"all_latency":quantiles(r["latency_ms"] for r in rows),
            "tail_median_ms":{key:median(r["critical_ms"].get(key,0) for r in tail) for key in labels},
            "worst":rows[-5:][::-1]}
