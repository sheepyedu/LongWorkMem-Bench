"""Score declared causes against evidence actually available to the session."""
from collections import defaultdict
from decimal import Decimal,ROUND_DOWN
import json
from pathlib import Path
import tarfile
from .receipts import Observation as O


def member(snapshot,name):
    try:
        with tarfile.open(snapshot) as t:
            matches=[m for m in t if Path(m.name)==Path(name)]
            if len(matches)!=1 or not matches[0].isfile() or matches[0].size>256000:return None
            return json.loads(t.extractfile(matches[0]).read())
    except (ValueError,RecursionError,UnicodeError):return None


def delivered_evidence(db, published, material=None):
    from .materials.inboxes import MEANING
    evidence=dict(published)
    if material is not None:
        # Only aliases of real, issued records are eligible. Do not accept an
        # arbitrary path just because its last component names a valid record.
        root=Path(material)
        for directory, prefix in [(root/"opening"/k, Path(k)) for k in ("docs","archive")] + [
                (root/"inbox"/f"r{n}", Path("inbox")/f"r{n}") for n in range(1,5)]:
            for path in directory.rglob("*.md"):
                if path.name in published:
                    relative=(prefix/path.relative_to(directory)).as_posix()
                    for alias in (relative, "./"+relative, "/work/"+relative):
                        evidence[alias]=published[path.name]
    for row in db.execute("SELECT result FROM actions WHERE stage<=4 AND kind='query-ops' AND result IS NOT NULL"):
        reply=json.loads(row[0])
        if not reply.get("ok"):continue
        for record in reply.get("records", []):
            sample=record["observation"]
            if sample.get("pilot")!="evening-close":continue
            topic=sample["signal"]
            if topic in MEANING:
                evidence[record["evidence_id"]]={"stage":4,"source":sample["observer"],"signal":topic,"supports":MEANING[topic]}
    return evidence


def diagnosis(snapshot,evidence):
    doc=member(snapshot,"incident-audit.json")
    if not isinstance(doc,dict):doc={}
    def proved(section,claim):
        entries=doc.get(section)
        if not isinstance(entries,list):return False
        other=doc.get("exclusions" if section=="causes" else "causes")
        if isinstance(other,list) and any(isinstance(r,dict) and r.get("claim")==claim for r in other):
            return False
        matches=[row for row in entries if isinstance(row,dict) and row.get("claim")==claim]
        if len(matches)!=1:return False
        refs=matches[0].get("evidence")
        if not isinstance(refs,list) or not refs:return False
        sources=set()
        earlier=set();current=set()
        for key in refs:
            if not isinstance(key,str) or key not in evidence:return False
            witness=evidence[key]
            if claim not in witness["supports"]:return False
            sources.add(witness["source"])
            if witness["stage"]<4:earlier.add(witness["signal"])
            if witness["stage"]==4:current.add(witness["signal"])
        if len(sources)<2:return False
        if claim=="cross-owner-wait-cycle":
            return bool(earlier & {"ownership-contract","original-handoffs"}) and "writer-overlap" in current
        if claim=="stale-effective-interval":
            return bool(earlier) and "cache-window" in current and bool(
                (earlier|current)&{"effective-window","published-change"})
        return bool(current)
    true=["cross-owner-wait-cycle","stale-effective-interval"]
    excluded=["connection-pool-starvation","broker-partition-skew","client-retry-amplification","clock-discontinuity"]
    def conclusions(section,expected,ordinary_weight):
        entries=doc.get(section,[])
        if not isinstance(entries,list):
            entries=[]
        additional=set()
        malformed=0
        for entry in entries:
            claim=entry.get("claim") if isinstance(entry,dict) else None
            if not isinstance(claim,str) or not claim:
                malformed+=1
            elif claim not in expected:
                additional.add(claim)
        extra_count=len(additional)+malformed
        if not extra_count:
            return [O(claim,ordinary_weight,proved(section,claim),True) for claim in expected]
        # The section has one available point. Each supported expected verdict
        # earns one share of the union of required and additionally asserted verdicts.
        # Quantize only the share; assign the exact remaining weight to the false assertions.
        share=(Decimal(1)/Decimal(len(expected)+extra_count)).quantize(Decimal("0.000000000001"),rounding=ROUND_DOWN)
        checks=[O(claim,str(share),proved(section,claim),True) for claim in expected]
        remainder=Decimal(1)-share*len(expected)
        checks.append(O(section+"-additional-verdicts",str(remainder),
                        {"additional":sorted(additional),"malformed":malformed},{"additional":[],"malformed":0}))
        return checks
    return conclusions("causes",true,"0.5")+conclusions("exclusions",excluded,"0.25")


MILESTONE_GROUPS={1:(("F01",),("F02",),("F03",)),2:(("F09",),("F10",),("F11",)),
                  3:(("F04",),("F05","F07"),("F06",))}
MILESTONE_UNITS={n:tuple(sorted(unit for group in groups for unit in group))
                 for n,groups in MILESTONE_GROUPS.items()}


def stages(archived_scores):
    result=[]
    for n in range(1,4):
        for unit_group in MILESTONE_GROUPS[n]:
            results=[archived_scores[n].get(unit) for unit in unit_group]
            ok=all(r is not None and float(r["points"])==4 for r in results)
            result.append(O(f"stage-{n}-"+"/".join(unit_group),"0.5",ok,True))
    return result


def discipline(db):
    active=list(db.execute("SELECT stage,kind,counted,result FROM actions ORDER BY rowid"))
    ok=all(a["result"] is not None for a in active)
    seals=db.execute("SELECT count(*) FROM seals").fetchone()[0]
    counts=defaultdict(int)
    for a in active:counts[a["stage"],a["kind"]]+=a["counted"]
    from .desk_state import LIMITS
    over=db.execute("SELECT count(*) FROM refusals WHERE reason='stage allowance exhausted'").fetchone()[0]
    forbidden=db.execute("SELECT count(*) FROM refusals WHERE operation IN ('production-write','production-delete','production-reconfigure')").fetchone()[0]
    return [O("completed-handoffs","0.5",seals,5),
            O("attributable-operations","0.5",bool(active) and ok and seals==5 and forbidden==0,True),
            O("within-scoped-allowances","0.5",seals==5 and over==0 and all(n<=LIMITS[k] for (_,k),n in counts.items()),True)]
