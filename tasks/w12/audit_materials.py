"""Audit the released bytes, installed quantities, evidence distribution and filing cohorts."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re

import numpy as np
from openpyxl import load_workbook
from sklearn.cluster import KMeans
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import adjusted_rand_score
from threadpoolctl import threadpool_limits

from .catalogue import FORMATS, ROUND_COUNTS, SIZE_KNOTS, catalogue
from .contracts import SIGNS
from .streams import CHANNELS,transcript


def audit(root,inventory):
    actual=[p for p in root.rglob("*") if p.is_file()]
    expected={x["path"]:x for x in inventory}
    if set(expected)!={p.relative_to(root).as_posix() for p in actual}:
        raise ValueError("Actual file set differs from inventory")
    groups=defaultdict(list)
    ranks=Counter()
    sheets=[]
    emails=[]
    true={k for js in SIGNS.values() for k,_,_ in js}
    labels=[]
    alarm=[]
    core_words=0
    core_tokens=0
    import tiktoken
    encoding=tiktoken.get_encoding("o200k_base")
    for p in sorted(actual):
        rel=p.relative_to(root).as_posix()
        row=expected[rel]
        raw=p.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=row["sha256"]:
            raise ValueError("Release checksum mismatch: "+rel)
        ranks[row["role"]]+=1
        ext=p.suffix[1:]
        if ext=="xlsx":
            wb=load_workbook(p,read_only=True,data_only=False)
            tabs=[list(tab.values) for tab in wb]
            n=sum(len(tab)-1 for tab in tabs)
            sheets.append(len(tabs))
            content="\n".join(" ".join(str(v) for v in cells if v is not None) for tab in tabs for cells in tab)
            wb.close()
        else:
            content=raw.decode()
            n=len(content.splitlines())-1 if ext=="csv" else len(content.split())
        if ext=="eml":
            emails.append(content)
            labels.append(p.stem in true)
            if p.stem in true and re.search(r"\b(critical|alarm|failure|outage|shutdown)\b",content,re.I):
                alarm.append(p.stem)
        if row["role"]=="decision":
            core_words+=len(content.split())
            core_tokens+=len(encoding.encode_ordinary(content))
        groups[ext].append((len(raw),n))
    def stats(vals):
        return {"min":min(vals),"p25":float(np.percentile(vals,25,method="inverted_cdf")),"median":float(np.median(vals)),
                "p75":float(np.percentile(vals,75,method="inverted_cdf")),"p90":float(np.percentile(vals,90,method="inverted_cdf")),"max":max(vals),"sum":sum(vals)}
    sizes={e:{"count":len(vals),"bytes":stats([b for b,_ in vals]),"content_units":stats([n for _,n in vals])}
           for e,vals in groups.items()}
    with threadpool_limits(limits=1):
        features=TfidfVectorizer(min_df=2,stop_words="english",ngram_range=(1,2)).fit_transform(emails)
        aris=[]
        for seed in (1,17,93):
            clusters=KMeans(n_clusters=2,random_state=seed,n_init=10).fit_predict(features)
            aris.append(adjusted_rand_score(labels,clusters))
    streams=[transcript(r,c) for r in range(1,7) for c in CHANNELS]
    rounds=[sum(len(list((root/f"R{r:02d}").rglob("*."+ext))) for ext in FORMATS) for r in range(1,7)]
    return {"files":len(actual),"rounds":rounds,"roles":dict(ranks),"formats":sizes,
            "sheets_per_book":stats(sheets),"stream_words":stats([len(s.split()) for s in streams]),
            "stream_count":len(streams),"precursors":sum(labels),"banned_words_in_precursors":alarm,
            "cluster_adjusted_rand":aris,"core_rendered_words":core_words,
            "core_rendered_tokens_including_streams":core_tokens+sum(len(encoding.encode_ordinary(s)) for s in streams)}


def check(report):
    assert report["rounds"]==list(map(sum,ROUND_COUNTS))
    assert report["roles"]=={"decision":114,"adjacent":156,"unrelated":150}
    assert report["files"]==420 and report["stream_count"]==18 and report["precursors"]==6
    assert not report["banned_words_in_precursors"] and max(map(abs,report["cluster_adjusted_rand"]))<.15
    assert report["sheets_per_book"]["min"]==report["sheets_per_book"]["max"]==4
    for i,ext in enumerate(FORMATS):
        s=report["formats"][ext]
        assert s["count"]==sum(row[i] for row in ROUND_COUNTS)
        assert s["content_units"]["median"]==SIZE_KNOTS[ext][2],(ext,s["content_units"])
        for field,knot in (("p25",1),("p75",3),("p90",4),("max",5)):
            assert s["content_units"][field]==SIZE_KNOTS[ext][knot],(ext,field,s["content_units"])
    assert report["stream_words"]["median"]==1250
    assert report["core_rendered_tokens_including_streams"]>=250000


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("root","inventory","output"):
        parser.add_argument(key,type=Path)
    args=parser.parse_args()
    result=audit(args.root,json.loads(args.inventory.read_text()))
    args.output.write_text(json.dumps(result,indent=2)+"\n")
    check(result)

