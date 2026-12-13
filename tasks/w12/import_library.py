"""Freeze relevant public-domain federal rule/contract paragraphs for case enclosures."""

import argparse
import gzip
import hashlib
from html import unescape
import json
from pathlib import Path
import re
from xml.etree import ElementTree as ET

REGISTER = {"ratings": ("2022-01-13","2021-27735"),"aggregation":("2020-10-21","2020-20973")}
CFR = {"clauses":(48,2,52),"cfr18p35":(18,1,35),"cfr18p37":(18,1,37),
       "cfr18p125":(18,1,125),"cfr18p141":(18,1,141),"cfr18p101":(18,1,101),
       "cfr49p192":(49,3,192)}
TOPICS = {"clauses":"contract","ratings":"rating","aggregation":"storage","cfr49p192":"service",
          "cfr18p101":"account","cfr18p35":"tariff","cfr18p37":"tariff",
          "cfr18p125":"record","cfr18p141":"record"}


def freeze(directory, output):
    paragraphs=[]
    sources={}
    def add(key,ref,body):
        body=" ".join(body.split())
        if 18<=len(body.split())<=1200 and body[-1] in ".;)":
            paragraphs.append([TOPICS[key],ref,body])
    for key in (*REGISTER,*CFR):
        p=directory/("w12-raw-"+key)
        b=p.read_bytes()
        if key in REGISTER:
            day,doc=REGISTER[key]
            url=f"https://www.govinfo.gov/content/pkg/FR-{day}/html/{doc}.htm"
            body=unescape(re.sub("<[^>]+>", "", b.decode().replace("\x00","")))
            body=re.sub(r"\[\[Page [^]]+\]\]", "",body)
            for num,para in re.findall(r"(?ms)^    (\d+)\. (.+?)(?=^    |\Z)",body):
                para=re.split(r"\n---",para)[0]
                add(key,f"{doc} para {num}",para)
        else:
            title,vol,part=CFR[key]
            url=f"https://www.govinfo.gov/content/pkg/CFR-2024-title{title}-vol{vol}/xml/CFR-2024-title{title}-vol{vol}-part{part}.xml"
            root=ET.fromstring(b)
            for section in root.findall(".//SECTION"):
                name=section.findtext("SUBJECT","")
                if key=="clauses" and not re.search(r"Inspection|Delivery|Payment|Cost|Changes|Warranty|Price|Records|Audit|Invoices|Disputes|Ordering|Quantity|Schedule|Services",name,re.I):
                    continue
                if key=="cfr49p192" and not re.search(r"record|qualification|inspection|maintenance|materials|documentation|report",name,re.I):
                    continue
                ref=f"{title} CFR {section.findtext('SECTNO')} {name}"
                for para in section.iter("P"):
                    add(key,ref,"".join(para.itertext()))
            if key=="cfr18p101":
                for para in root.iter("P"):
                    add(key,"18 CFR 101 utility accounts","".join(para.itertext()))
        sources[key]={"url":url,"sha256":hashlib.sha256(b).hexdigest()}
    output.mkdir(exist_ok=True,parents=True)
    data=json.dumps(paragraphs,ensure_ascii=False).encode()
    (output/"library.json.gz").write_bytes(gzip.compress(data,mtime=0))
    (output/"library_sources.json").write_text(json.dumps(sources,indent=2)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory",type=Path)
    p.add_argument("output",type=Path)
    freeze(**vars(p.parse_args()))

