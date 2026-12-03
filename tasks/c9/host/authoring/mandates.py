"""Executed commercial terms from the synthetic portfolio's eighteen close packets."""
from pathlib import Path
import json
from ..release import ROOT

# owner, line, market, units, effective, minimum, ceiling, standard bps, large-ticket bps,
# volume breakpoint, fee quantum, election permitted.
TERMS=[
 ("Nord","N-14","EU","EUR",0,40,12000,155,112,900000,1,True),
 ("Pelican","P-51","AP","USD",40000,25,9800,142,116,450000,5,False),
 ("Willow","W-8","*","EUR",0,0,7000,176,99,720000,1,True),
 ("Group-A","NB-42","AP","USD",45000,48,60000,158,127,1000000,2,False),
 ("Alder","AD-17","EU","EUR",0,15,8000,188,138,190000,5,True),
 ("Meridian","ME-29","*","USD",40000,0,40000,139,88,1300000,1,True),
 ("Pioneer","PI-34","AP","EUR",0,34,9000,213,145,260000,2,False),
 ("Group-B","BE-07","EU","USD",40000,29,24000,151,109,600000,1,True),
 ("Hawthorn","HA-40","*","EUR",30000,28,19000,196,141,480000,2,False),
 ("Citron","CT-16","AP","USD",0,10,13000,191,136,380000,1,True),
 ("Group-A","NB-09","EU","EUR",0,11,30000,143,103,900000,1,True),
 ("Briar","BR-13","AP","USD",0,50,9000,164,112,225000,5,True),
 ("Alpine","AL-2","EU","EUR",25000,1,7500,212,171,140000,1,False),
 ("EU-Tenant-2","FR-18","*","USD",0,18,21000,140,105,650000,1,True),
 ("Linden","LI-63","AP","EUR",40000,0,13500,168,121,430000,5,True),
 ("EU-Tenant-1","FR-26","EU","USD",0,19,28000,152,111,720000,1,False),
 ("Beacon","BC-74","*","EUR",12000,8,11000,181,127,310000,1,True),
 ("Morrow","MO-88","AP","USD",0,43,17500,132,97,880000,2,False)
]


def published():
    return [{"merchant":owner,"line":line,"markets":[market],"currencies":[currency],"first":effective,"until":None,
             "priority":20,"executed":True,"minimum":minimum,"maximum":ceiling,"tick":quantum,
             "override_permitted":elected,"tiers":[{"start":0,"basis_points":base},{"start":threshold,"basis_points":reduced}]}
            for owner,line,market,currency,effective,minimum,ceiling,base,reduced,threshold,quantum,elected in TERMS]


def install():
    p=ROOT/"participant/infra/broker/owners.json"
    record=json.loads(p.read_text());record["pricing_riders"]=published();p.write_text(json.dumps(record,indent=2)+'\n')


if __name__=="__main__":install()
