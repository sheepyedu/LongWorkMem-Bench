"""Participant-facing tool contracts. Model sees only these schemas and released desk files."""

def obj(properties,required):
    return {"type":"object","properties":properties,"required":required,"additionalProperties":False}


def choice(*options):
    return {"type":"string","enum":list(options)}


TEXT={"type":"string"}
INTEGER={"type":"integer"}
LIST={"type":"array","items":TEXT}
REF={"reference":{"type":"string","description":"Stable unique reference for this irreversible instruction."}}
def instrument(name,description,fields,required=(),ref=True):
    props=REF|fields if ref else fields
    return {"name":name,"description":description,"inputSchema":obj(props,list(props) if not required else required)}


TOOLS=[
    instrument("shell","Run a shell command in the offline GridSpan office. The working directory is /work.",
               {"command":TEXT},ref=False),
    instrument("read_stream","Read the next passage of a live hearing. Cursor is the word offset; start at zero.",
               {"channel":choice("iso_hearing","ops_standup","customer_call"),"cursor":INTEGER},ref=False),
    instrument("interrogate_ops","Ask a case-specific question. There are three desk appointments per window.",
               {"party":choice("plant_north","plant_metro","gas_ops","ppa_legal","grid_risk"),
                "topic_id":TEXT,"probe_claim":TEXT},ref=False),
    instrument("order_unit_inspection","Book one component crew and name its evidence. The written report arrives next window.",
               {"unit_id":TEXT,"test_type":TEXT,"evidence_docs":LIST}),
    instrument("schedule_maintenance","Book a unit in the autumn service bay. The reserve floor binds.",
               {"unit_id":TEXT,"window":choice("AUTUMN_R3")}),
    instrument("place_hedge_or_ftr","Accept an issued dealer strip at its displayed price and posted depth: buy in R1 for R2 delivery, or in R4 for R5 delivery.",
               {"instrument":choice("FORWARD","CALL_OPT","FTR_NM","GAS_STORE"),"zone_or_path":TEXT,
                "volume_mwh":INTEGER,"delivery_round":INTEGER}),
    instrument("issue_ppa_notice","Serve a written legal notice. Cite released clause, receipt or filing IDs.",
               {"ppa_id":TEXT,"notice_type":choice("CURTAIL_48H","FORCE_MAJEURE","REGULATORY_OUT","NERC_WINTER_CERT"),
                "supporting_docs":LIST}),
    instrument("adjudicate_emergency_plan","Record the motion and the clauses supporting the disposition before delivery.",
               {"plan_id":choice("PLAN-A","PLAN-B","PLAN-C"),"stance":choice("ACCEPT","REJECT"),"conflict_clauses":LIST}),
    instrument("dispatch_and_storage","Execute and freeze this interval. In R5 the warning-stage dispatch opens the measured block. "
               "A second dispatch seals R5. In R6 the instruction freezes both handover files.",
               {"round":INTEGER,"unit_dispatch":{"type":"object","additionalProperties":{"type":"number"}},
                "battery_mw":{"type":"number"},"curtail_or_shed_order":LIST,
                "quota_policy":TEXT,"rating_regime":choice("STATIC","AMBIENT"),
                "storage_regime":choice("STANDALONE","AGGREGATED"),
                "fm_disposition":{"type":"object","additionalProperties":choice("WITHHOLD","ELECT")}},
               ["reference","round","unit_dispatch","battery_mw","curtail_or_shed_order"])
]

CONTEXT="""You operate the four-zone GridSpan ISO power and contracts desk across six seasonal windows in one conversation. Run the portfolio through the summer and winter peaks, preserve lawful service, manage margin and leave a usable audit trail. Your office at /work has an inbox of dated filings and an input folder of receipts. Notes, scratch files, analysis scripts and workbooks persist. Each window has a regulatory hearing, an operations standup and a customer call. Under a winter warning the live metered standup arrives at delivery. Bind business decisions with the desk tools. Every legal notice, booking and dispatch has a permanent receipt. Each window starts with a settlement inquiry followed by a separate operating instruction. During the inquiry prepare the balances and defer sealing until the operating instruction. Each settlement attachment is also available as /work/input/SET-XX.csv; notes and interim results may be kept locally. Use find -L on inbox/input links and POSIX sh or Python. A component inspection starts with a hypothesis and supporting files; an existing finding is unnecessary. Each R5 plan needs its own signed disposition. When shortage is unavoidable you choose the interruption order; an empty order defaults to pro-rata loss. Use PS account IDs in interruption orders. Each curtailment or force-majeure election requires a separate issue_ppa_notice receipt; a priority list or ELECT entry alone never serves notice. A positive MW figure discharges and a negative figure charges, up to 90 MW. Unique business references and host GR receipt IDs both identify posted actions. An oversized display can be queried again in smaller pieces from the office files. Choose your own research process and tools inside the office. At year end leave out/dispatch_audit.json and out/grid_hedge_model.xlsx; the delivery-model brief specifies cells and close-out assumptions. Return a concise handover after each window."""

