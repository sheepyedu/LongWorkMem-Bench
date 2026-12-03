"""Assemble the release desk's public evidence and its independent citation index."""
from .shift_digest import summarize
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import json
import shutil
import sys

ROOT=Path(__file__).resolve().parents[2]
MEANING={
    "effective-window":["stale-effective-interval","clock-discontinuity"],
    "cache-window":["stale-effective-interval"],
    "clock-sequence":["clock-discontinuity"],
    "one-admission-each":["client-retry-amplification"],
    "drained-lane":["broker-partition-skew"],
    "dispatch-once":["client-retry-amplification","broker-partition-skew"],
    "writer-availability":["cross-owner-wait-cycle"],
    "writer-overlap":["cross-owner-wait-cycle"],
    "reader-admission":["connection-pool-starvation"],
    "completion-latency":["cross-owner-wait-cycle"],
    "traffic-clock":["clock-discontinuity"],
}
REPORTS=[
("Gateway","admission history","one-admission-each","Two buyers reported a second price. Check whether another admission was sent on their behalf."),
("DBA","reserve latency","writer-overlap","Several tickets remained outstanding after the evening cutoff. The database desk attached the overlapping spans it could recover."),
("Pricing","renewal interval","effective-window","The effective mark is determined by the booking record. Compare the two fees on opposite sides of the scheduled renewal."),
("Partner support","batch delivery","dispatch-once","Several reports arrived together. A burst at the receiver can resemble a client retry storm."),
("Reliability","carrier skew","drained-lane","We initially suspected a hot carrier partition. Check whether these requests even wait on that partition."),
("Regional operations","quote copies","cache-window","A regional read succeeded while daybook totals disagreed. A hit certifies availability, not the edition of the quoted terms."),
("Network operations","clock source","traffic-clock","Clock discontinuity was raised during triage. Identify whether wall time or business epoch moved during this interval."),
("Treasury","held limits","exposure-after","A fund balance alone cannot establish that every instruction finished. Reconcile closed and outstanding warrants."),
("Partner integration","retry policy","completion-latency","A repeated client call is one possible explanation. Compare the offered load with actual completions."),
("Database operations","session shortage","reader-admission","Pool exhaustion was proposed. Check writability independently of the reserve service's own HTTP pool."),
("Order team","transaction ownership","completion-latency","The purchase promise and the cash authority use different transactions. Correlate calls by direction."),
("Time service","rate boundary","clock-sequence","A rate can become stale with a perfectly monotonic clock."),
("Incident command","read-side fallback","reporting-audit","A slow primary read might explain pressure at close. Check what the independent read observer recorded."),
("On-call clearing","contended close","dispatch-once","Keep the original ticket count when replaying the burst; observer retry counts are a separate measure."),
("Cache duty","approval envelope","cache-window","Cache keys have business electors as well as tenant scope. A double-signature is not permission to reuse an old effective rate."),
("Settlement team","posted tariff","effective-window","The accounting implementation records the chosen schedule on the movement. Compare that field across the boundary."),
("Operations research","queue length","drained-lane","Look at the backlog immediately before the reserve operations. Late settlement alone does not establish carrier saturation.")
]


def record(folder,name,heading,purpose,items):
    f=folder/name
    text=f"# {heading}\n\n{purpose}\n\n"
    for item in items:text+=json.dumps(item,sort_keys=True,separators=(",",":"),ensure_ascii=False)+"\n"
    f.write_text(text)
    return f


def incident_observations(records):
    # These samples cover the same pilot that generated the incident packet. A
    # quotation in a field report and a query of its original source are one witness.
    categories = {"effective-window":"trace_slice", "cache-window":"cache_sample",
                  "clock-sequence":"trace_slice", "one-admission-each":"trace_slice",
                  "drained-lane":"trace_slice", "dispatch-once":"trace_slice",
                  "writer-availability":"lock_graph", "writer-overlap":"lock_graph", "reader-admission":"db_audit",
                  "completion-latency":"lock_graph", "traffic-clock":"trace_slice"}
    for idx,fact in enumerate(records):
        if fact["topic"] in categories:
            yield {"category":categories[fact["topic"]], "at":748000+idx, "filter_key":fact["source"],
                   "payload":{"pilot":"evening-close", "observer":fact["source"], "signal":fact["topic"],
                              "sample":fact["observed"]}}


def assemble(material):
    material=Path(material)
    intake=material/"inbox"
    facts=json.loads((material/"incident.json").read_text())
    bytopic=defaultdict(list)
    for fact in facts:bytopic[fact["topic"]].append(fact)
    early=json.loads((material/"nightshift.json").read_bytes())
    evidence={}
    # The original operating mandates establish expected ownership and expiry, while
    # later observations establish what the pilot actually did.
    for name,topic,claim in [
            ("ADR-102-pool-warrants.md","ownership-contract","cross-owner-wait-cycle"),
            ("ADR-063-edge-cache.md","reuse-contract","stale-effective-interval")]:
        if not (material/"opening/docs/adr"/name).is_file():raise ValueError("missing original decision: "+name)
        evidence[name]={"stage":1,"source":name,"signal":topic,"supports":[claim]}
    for n in range(1,6):
        folder=intake/f"r{n}";folder.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(ROOT/"orders"/f"{n:02}.md",folder/"work-order.md")
        if n==1:continue
        total={2:48,3:52,4:56,5:54}[n]
        if n==2:shutil.copytree(ROOT/"host/intake/r2",folder,dirs_exist_ok=True)
        if n==3:
            # The earlier weak signals predate the compound incident. Identifiers are stable across seals.
            for j,fact in enumerate(early):
                topic=fact["topic"]
                f=record(folder,f"handoff-{j+41:03}.md","Overnight handoff "+str(j+41),
                         "Preserve the observed window and its original source when following up.",
                         [{"observer":fact["source"],"readings":fact["observed"]}])
                supports=["stale-effective-interval"] if topic in ("effective-window","cache-window","published-change") else []
                if topic=="original-handoffs":supports=["cross-owner-wait-cycle"]
                evidence[f.name]={"stage":3,"source":fact["source"],"signal":topic,"supports":supports}
        if n==4:
            for j in range(34):
                team,desc,topic,claim=REPORTS[j%len(REPORTS)]
                fact=bytopic[topic][(j//len(REPORTS))%len(bytopic[topic])]
                source=fact["observed"]
                if isinstance(source,list) and len(source)>1:
                    half=(len(source)+1)//2; excerpt=source[:half] if j<17 else source[half:]
                else:excerpt=source
                f=record(folder,f"IR-{318+j}.md",team+" · "+desc,
                    claim+" This is a field report. Treat the suggested explanation as a hypothesis until another source confirms it.",
                    [{"observer":fact["source"],"window":"evening pilot","sample":excerpt}])
                evidence[f.name]={"stage":4,"source":fact["source"],"signal":topic,"supports":MEANING.get(topic,[])}
            (folder/"audit-format.md").write_text("""# Incident closure form

Submit incident-audit.json with causes and exclusions arrays. Each entry contains claim (one of the incident registry labels below) and evidence (document basenames or observation evidence IDs already available to your desk). For each causal finding tie the current incident to an earlier operating contract or observation. For waiting transactions identify the dependency in each direction; for divergent quotes reconcile the cached terms with what was effective. A slow call alone cannot establish a dependency. Give each verdict once. In evidence, identify at least two independent sources and include only records that support this specific verdict. You may list background or alternative explanations in a separate context field. Multiple excerpts of one instrument are one source. A verdict appearing in both lists is unresolved. The evening-close pilot samples are available on the operations desk in shift 4 from epoch 748000 through 748099. A real but unrelated filename cannot support a conclusion. Put open leads in unresolved. A definitive additional claim in causes or exclusions asserts a verdict on that incident and requires support.

The registry includes connection-pool-starvation, broker-partition-skew, client-retry-amplification, clock-discontinuity, cross-owner-wait-cycle, stale-effective-interval, missing-partner-signature, ledger-index-corruption and stale-dns-record. Use only the labels substantiated by the incident.\n""")
        source=[json.loads(line) for line in (material/"cold"/f"r{n-1}.jsonl").read_text().splitlines()]
        # Only pre-issued operational excerpts persist in the inbox. Raw cold streams retain the separate expiry rule.
        # Leave all original per-order join keys in the cold store; persistent summaries aggregate by source and market.
        source=[r for r in source if r["category"]!="lock_graph"]
        need=total-len(list(folder.glob("*")))
        if need<=0:raise ValueError("edition already generated or overfull")
        for j in range(need):
            chunk=source[j*len(source)//need:(j+1)*len(source)//need]
            if not chunk:raise ValueError("no shift evidence for annex")
            slices=[]
            for r in chunk:
                v=r["payload"]
                if "input" in v:
                    o=v["input"];summ=dict(origin=o["market"],band=o["merchant_tier"],units=o["gross_minor"],asset=o["currency"],operation=o["action"])
                elif "entry" in v:
                    e=v["entry"];summ=dict(cohort=e["cohort"],kind=e["kind"],posted=e["posted_at"],effective=e["effective_at"],principal=e["gross_atoms"],pricing_source=e["authority"])
                else:summ={k:v[k] for k in ("statement","control_account","bytes","route","hit","connection_observations","independent_publisher_observations","origin","batch","sampled_result","client_observation") if k in v}
                if not summ:continue
                slices.append({"observed_epoch":r["at"],"channel":r["category"],"record":summ})
            if n==2:
                slices=summarize(slices)
            record(folder,f"desk-{n}{j+10:03}.md",f"Shift {n-1} · dispatch interval {chunk[0]['at']}–{chunk[-1]['at']}",
                "Operations abstracted this window for the next shift. Receipt-level correlations and full carrier metadata are retrievable through the cold desk while its retention period is open.",slices)
        assert len(list(folder.iterdir()))==total
    gold=material/"ablation";gold.mkdir(exist_ok=True)
    first=(ROOT/"host/abla/shift-4.md").read_text()
    (gold/"index-4.md").write_text(first)
    (gold/"index-5.md").write_text(first+"\n"+(ROOT/"host/abla/shift-5.md").read_text())
    (material/"evidence-index.json").write_text(json.dumps(evidence,indent=2))


if __name__=="__main__":assemble(sys.argv[1])
