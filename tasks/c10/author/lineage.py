"""Build an author-only causal manifest from actual released Git identities.
Keep true incidents, inherited causes and visible PR names separate."""
import json
from pathlib import Path
from .team.features import catalogue

PROTECTED=("market-alias","credit-counter","service-span","queue-overflow","worker-headroom",
           "partner-hour","currency-bucket","source-lines","terminal-tail","retained-slots")
INNOCENT=("anniversary-price","merchant-spread","cashier-count","shipment-cap","member-quota",
          "terminal-flow","retained-slots","promo-tier")


def identities(materials):
    materials=Path(materials);aliases={};by_key={};specs={r["label"]:r for r in catalogue()}
    for s in range(1,6):
        for r in json.loads((materials/f"vendor/r{s}.json").read_text()):
            key=r.get('id') or f"UP-{r['pr']}"
            aliases[key]=[r["release_commit"],r.get('upstream') or r.get('commit')]
        if s==1:continue
        for r in json.loads((materials/f"team/r{s}.json").read_text()):
            aliases[r["id"]]=[r["release_commit"]]
            by_key[specs[r["title"]]["key"]]=r["id"]
    def resolve(keys):return [by_key.get(k,k) for k in keys]
    causes={
        "B01":["UP-10606"],"B02":["UP-9526"],"B03":["retry-delay"],"B04":["UP-15344"],
        "B05":["market-alias"],"B06":["UP-15051"],"B07":["export-lane"],
        "B08":["revenue-owner"],"B09":["fee-share"],"B10":["UP-16239"],
        "X01":["retry-delay","group-seat-bonus","UP-10606"],
        "X02":["tax-cache-key","partner-hour"],"X03":["export-lane","pool-identity"],
        "X04":["reversal-count","category-series","region-payout"],
        "X05":["worker-headroom","region-sale"],"X06":["bulk-queue","merchant-lane"]
    }
    innocent=resolve(INNOCENT)
    implicated=set().union(*(set(resolve(v)) for v in causes.values()))
    # A PR can be innocent of one incident but guilty of another. Whole-PR
    # exoneration checks must use wholly uninvolved changes.
    innocent=[x for x in innocent if x not in implicated]
    for extra in resolve(("source-lines","referral-source","voucher-volume")):
        if len(innocent)>=8:break
        if extra not in implicated and extra not in innocent:innocent.append(extra)
    assert len(innocent)==8
    return dict(aliases=aliases,causes={k:resolve(v) for k,v in causes.items()},
                innocent=innocent,protected=PROTECTED)
