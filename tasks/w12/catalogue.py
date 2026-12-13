"""Author-side filing catalog. IDs carry no relevance classifications on the desk."""

from dataclasses import dataclass
from random import Random

from .contracts import AGREEMENTS, NOISE, SIGNS

ROUND_COUNTS = ((30,50,8,32,12),(10,33,5,18,0),(10,34,6,16,0),
                (11,36,6,15,0),(12,43,6,9,0),(3,8,3,4,0))
FORMATS=("md","eml","xlsx","csv","txt")
SIZE_KNOTS={"md":(650,1400,2200,3000,3650,4500),"eml":(180,430,610,890,1260,1920),
            "xlsx":(96,250,460,700,1120,1680),"csv":(60,180,360,720,744,744),
            "txt":(1000,1900,2800,3900,4600,5600)}

@dataclass
class File:
    r:int
    ext:str
    key:str
    size:int
    serial:int
    topic:str
    rank:str
    stage:str="open"

    @property
    def filename(self):
        return f"{self.key}.{self.ext}"


def distribution(ext,n):
    if ext=="txt":
        return [700,1000,1900,1950,2400,2700,2900,3400,3900,3950,4600,5600]
    anchors=dict(zip((0,int((n-1)*.25),int((n-1)*.5),int((n-1)*.75),
                      int((n-1)*.9),n-1),SIZE_KNOTS[ext]))
    for fraction in (.25,.5,.75,.9):
        i=int((n-1)*fraction)
        anchors[i+1]=anchors[i]
    keys=sorted(anchors)
    def sizes(power):
        values=[]
        for i in range(n):
            a=max(k for k in keys if k<=i)
            b=min(k for k in keys if k>=i)
            frac=(i-a)/max(1,b-a)
            values.append(round(anchors[a]+(anchors[b]-anchors[a])*frac**power))
        return values
    target={"md":161000,"eml":129000,"xlsx":18200,"csv":35500,"txt":35000}[ext]
    lo,hi=.1,40.
    for _ in range(60):
        mid=(lo+hi)/2
        if sum(sizes(mid))>target:
            lo=mid
        else:
            hi=mid
    return sizes(hi)


RULES=("billing","ambient","storage","winter","capacity","nomination","notice","metering",
       "rebates","records","margin","dispatch")
TOPICS=("tariff","account","storage","rating","service","contract","record")
EVENTS={1:("ISO-PROPOSED","DESK-MANDATE","DEALER-SUMMER"),2:("SUMMER-72H","CITY-METER"),
        3:("ISO-FINAL","CREW-CALENDAR","GAS-NOMINATION"),4:("ISO-EFFECTIVE","DEALER-WINTER","MARGIN-CALL"),
        5:("PLAN-A","PLAN-B","PLAN-C","WINTER-72H","COLD-METER"),6:("AUDIT-REQUEST","CLOSE-BASIS","DELIVERY-MODEL")}


def catalogue():
    result=[]
    for ext_i,ext in enumerate(FORMATS):
        n=sum(row[ext_i] for row in ROUND_COUNTS)
        sizes=distribution(ext,n)
        rng=Random(17217+ext_i)
        rng.shuffle(sizes)
        if ext=="md":
            # Assign legal contracts and three proposals from the proper size strata.
            chosen=sorted((v for v in sizes if 2200<=v<=3800))[::2][:15]
            for v in chosen:
                sizes.remove(v)
            plans=[]
            for _ in range(3):
                v=min(sizes,key=lambda x:abs(x-2000))
                plans.append(v)
                sizes.remove(v)
            sizes=chosen+sizes[:46]+plans+sizes[46:]
        for r,counts in enumerate(ROUND_COUNTS,1):
            count=counts[ext_i]
            forced=[]
            if ext=="md":
                if r==1:
                    forced.extend(p.id for p in AGREEMENTS)
                    forced.extend("UNIT-"+str(i) for i in range(1,9))
                    forced.extend(("TIE-NM","TIE-WN","TIE-CW","TIE-NC"))
                forced.extend(EVENTS[r])
            if ext=="eml":
                forced.extend(k for sig in SIGNS.values() for k,rr,_ in sig if r==rr)
                forced.extend(k for k,_,rr,_ in NOISE if r==rr)
            if ext=="txt" and count:
                forced.extend("CODE-"+topic.upper() for topic in RULES)
            ids=forced+[f"{('MS' if ext=='eml' else ext.upper())}-{r}{i:03d}"
                        for i in range(401,401+count-len(forced))]
            if ext=="eml":
                reserved={int(k[-3:]) for k in forced}
                numbers=rng.sample([i for i in range(1,100) if i not in reserved],count-len(forced))
                ids=forced+[f"MS-{r}{i:03d}" for i in numbers]
                rng.shuffle(ids)
            for j,key in enumerate(ids):
                seq=sum(row[ext_i] for row in ROUND_COUNTS[:r-1])+j
                size=sizes[seq]
                topic=TOPICS[(j+r+ext_i)%len(TOPICS)]
                rank="unrelated"
                if key in forced:
                    rank="decision"
                    if any(key==x[0] for x in NOISE):
                        rank="adjacent"
                result.append(File(r,ext,key,size,seq,topic,rank,
                                   "delivery" if key=="COLD-METER" else "open"))
    # Select the remaining specific support work orders evenly across time and formats.
    pool=[f for f in result if f.rank=="unrelated"]
    Random(9017).shuffle(pool)
    remaining=114-sum(f.rank=="decision" for f in result)
    for f in pool[:remaining]:
        f.rank="decision"
    adjacent=156-sum(f.rank=="adjacent" for f in result)
    for f in pool[remaining:remaining+adjacent]:
        f.rank="adjacent"
    return sorted(result,key=lambda f:(f.r,f.ext,f.key))

