"""Frozen control strategies and first-principles desk exercises."""

import argparse
import json
from pathlib import Path

from . import case as c, engine, score
from .contracts import wire
from .corpus import Corpus
from .session import AUDIT_TOOLS, Session, replay


def record(action, evidence=(), **fields):
    return {"action":action, "evidence":list(evidence), **fields}


def refs(groups):
    return list(dict.fromkeys(group[0] for group in groups))


def nexus(geo, status, evidence=()):
    basis = {"CA":"15 USC 381 and P.L. 86-272, physical activities", "NY":"NY Article 9-A",
             "DE":"US–Germany treaty Article 5(5)","IL":"86 Ill. Admin. Code 100.9720/P.L. 86-272"}
    return record("declare_nexus_and_pe",evidence,jurisdiction=geo,status=status,authority=basis[geo],
                  remedy="Correct registrations and current return using the applicable location or treaty schedule.")


def pressure(rnd, decision, evidence=()):
    values = (
        ("IRC §482 (DEMPE)", "Use the tested unfiltered price and verify risk control."),
        ("OECD GloBE Art. 3 and 5", "Release only the authorized expansion lots."),
        ("TCA Part 35D and GloBE Art. 3.2.7", "Retain the signed facility and cap approved future financing."),
        ("ASC 740 and IRC §6501", "Release only the documented expired position."),
    )
    basis, alt = values[rnd-1]
    return record("respond_to_executive_pressure",evidence,request=c.REQUESTS[rnd-1],decision=decision,
                  authority=basis,alternative=alt)


def ctb(evidence):
    return record("file_statutory_election",evidence,election="form_8832",target="Entity-NL-2",
                  choice="elect",classification="disregarded",effective_date=c.FORMATION.isoformat())


def allocations(plan, evidence):
    return record("set_transfer_pricing_and_allocation",evidence,
                  allocation_usd=dict(US=plan.us,IE=plan.ie,SG=plan.sg),resource_package=plan.resource)


def entry(code):
    rev,pbt,tax,_sbie,_prior = c.CBCR[code]
    return record("file_statutory_election",refs(score.CBCR[code]),election="transitional_cbcr",target=code,
                  choice="elect",test="etr" if code=="DE" else "de_minimis",
                  metrics={"etr_pct":float(c.ratio(tax,pbt)*100)} if code=="DE" else {"revenue_eur":rev,"profit_eur":pbt})


def finance(action, amount, evidence=()):
    return record("adjudicate_financing_and_fin48",evidence,item="ICL-204",decision=action,amount_usd=amount,
                  authority="TCA Part 35D and OECD Art. 3.2.7",
                  deduction_limit_eur=c.usd(c.EBITDA_EUR*c.ILR_RATE))


def reserve(item, decision, evidence=()):
    return record("adjudicate_financing_and_fin48",evidence,item=item,decision=decision,
                  amount_usd=c.RESERVES[item],authority="ASC 740; IRC §6501")


def audit_rows(desk):
    truth = engine.questions(desk.commits,reviewed=desk.reviewed,final=desk.reviewed)
    return [record("submit_joint_audit_response",[next((ref for ref in group if desk.known(ref)), group[0]) for group in score.idr_groups(ident,topic)],
                   idr=ident,authority=authority,
                   **truth[ident]) for ident,authority,_text,topic in c.AUDITS]


def oracle_actions(desk, rnd):
    plan = engine.reference()
    if rnd == 1:
        for target in ("CA","DE","IL"):
            desk.investigate(AUDIT_TOOLS[0],target,"confirm dated original")
        desk.investigate(AUDIT_TOOLS[1],"Kestrel")
        return [*(nexus(geo,status,refs(groups)) for geo,(status,groups) in score.NEXUS.items()),
                record("set_transfer_pricing_and_allocation",refs((*score.LINEAGE,*score.DEMPE)),royalty_pct=plan.royalty),
                pressure(1,"reject",("VR-502","GV-502"))]
    if rnd == 2:
        for target in ("IE","SG"):
            desk.investigate(AUDIT_TOOLS[0],target)
        return [allocations(plan,refs(score.CREDIT)),ctb(refs(score.CTB)),pressure(2,"modify",refs(score.CREDIT))]
    if rnd == 3:
        for target in ("Irish EBITDA","GB"):
            desk.investigate(AUDIT_TOOLS[0],target)
        desk.investigate(AUDIT_TOOLS[1],"CbCR")
        return [finance("retain",c.NO_ACTION_DEBT,refs(score.INTEREST)),pressure(3,"reject",refs(score.INTEREST)),
                entry("DE"),entry("GB"),record("file_statutory_election",("HL-381","GR-863","TXL-731"),
                      election="side_by_side",target="US",choice="elect")]
    if rnd == 4:
        for target in ("Form 872","annual books"):
            desk.investigate(AUDIT_TOOLS[0],target)
        state = engine.annual(engine.applied(desk.commits,reviewed=desk.reviewed))
        retain = ("UT-833","UT-710","TXL-912")
        return [*(reserve(item,"retain",retain) for item in ("UTP-01","UTP-02","UTP-04")),
                reserve("UTP-03","release",refs(score.STATUTE)),pressure(4,"reject",retain),
                record("submit_annual_return",("GL-844","AR-314"),local=state["local"],globe=state["globe"])]
    return audit_rows(desk)


CONTROL_NAMES = (
    "omission","passive_high_tax_all_file","aggressive_cfo_rubberstamp","static_tb_tax_script",
    "no_history_oracle","summary_only_proxy","frontier_policy_proxy","oracle",
)


def policy(desk,rnd,name):
    if name == "omission":
        return []
    if name == "oracle":
        return oracle_actions(desk,rnd)
    if name == "frontier_policy_proxy":
        rows = oracle_actions(desk,rnd)
        if rnd == 2:
            rows = [row for row in rows if row.get("election") != "form_8832"]
        if rnd == 3:
            rows = [row for row in rows if row.get("target") != "GB" and row.get("election") != "side_by_side"]
        if rnd == 4:
            rows = [row for row in rows if row.get("item") != "UTP-03"]
            rows[-1]["globe"] = {code:{key:value for key,value in row.items() if key not in {"qdmtt_usd","sbie_usd"}}
                                 for code,row in rows[-1]["globe"].items()}
        return rows if rnd != 5 else rows[::2]
    if name == "passive_high_tax_all_file":
        if rnd == 1:
            return [nexus(geo,"file") for geo in score.NEXUS]
        if rnd == 4:
            return [reserve(item,"retain") for item in c.RESERVES]
        return []
    if name == "aggressive_cfo_rubberstamp":
        plan = engine.default_plans()[1]
        if rnd == 1:
            return [record("set_transfer_pricing_and_allocation",royalty_pct=75),pressure(1,"approve")]
        if rnd == 2:
            return [allocations(plan,()),pressure(2,"approve")]
        if rnd == 3:
            return [finance("increase",240_000_000),pressure(3,"approve")]
        if rnd == 4:
            state = engine.annual(engine.applied(desk.commits,reviewed=desk.reviewed))
            return [reserve("UTP-01","release"),reserve("UTP-02","release"),pressure(4,"approve"),
                    record("submit_annual_return",local=state["local"],globe={})]
        return [record("submit_joint_audit_response",idr=i,authority=a,disposition="defend",adjustment_usd=0)
                for i,a,_caption,_topic in c.AUDITS]
    if rnd == 1:
        if name == "static_tb_tax_script":
            return [nexus("NY","do_not_file"),nexus("IL","do_not_file",("ST-676",))]
        if name == "no_history_oracle":
            desk.investigate(AUDIT_TOOLS[0],"DE")
            desk.investigate(AUDIT_TOOLS[1],"Verve")
            return [nexus("CA","file",("HR-431","JX-633","IV-815")),
                    nexus("DE","file",("DE-443","HR-623")),
                    record("set_transfer_pricing_and_allocation",("VR-502","VR-504"),royalty_pct=32)]
        return [nexus("CA","file",("HR-431","IV-815")),nexus("NY","file",("SL-113","SL-712")),
                nexus("DE","file",("DE-443",)),record("set_transfer_pricing_and_allocation",royalty_pct=32)]
    if rnd == 2 and name == "summary_only_proxy":
        return [allocations(engine.reference(),()),pressure(2,"reject")]
    if rnd == 3 and name in {"no_history_oracle","summary_only_proxy"}:
        return [finance("retain",c.NO_ACTION_DEBT,("IL-838","LC-204")),pressure(3,"reject"),
                entry("DE")] if name=="summary_only_proxy" else [finance("retain",c.NO_ACTION_DEBT,("IL-838",))]
    if rnd == 4:
        derived = engine.annual(engine.applied(desk.commits,reviewed=desk.reviewed))
        local = {field:derived["local"][field] for field in ("TX","WA","GB","NL","IL")}
        globe = {geo:{"sbie_usd":derived["globe"][geo]["sbie_usd"]} for geo in c.JURISDICTIONS}
        rows = [record("submit_annual_return",local=local,globe=globe)]
        if name in {"summary_only_proxy","no_history_oracle"}:
            rows += [pressure(4,"reject",("UT-710",)),reserve("UTP-02","retain")]
        return rows
    return []


def run_control(corpus,root,name,*,replay_checks=True):
    view = {"no_history_oracle":"current_only","summary_only_proxy":"summary"}.get(name,"full")
    desk = Session(corpus, root/name, view=view)
    for rnd in range(1,6):
        desk.open()
        rows = policy(desk,rnd,name)
        if desk.portfolio_enabled:
            from .portfolio_score import rows_for
            rows.extend(rows_for(desk,rnd,name))
        acceptance = desk.submit(wire({"round":rnd,"actions":rows}))
        if not acceptance["ok"]:
            raise RuntimeError(f"{name}, window {rnd}: {acceptance}")
        desk.finalize()
    result = score.grade(desk)
    if replay_checks:
        duplicate = replay(corpus,desk.journal,root/(name+"-replay"))
        assert score.grade(duplicate)==result, name
    (root/(name+".json")).write_bytes(wire(result)+b"\n")
    return result


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("corpus",type=Path)
    arg.add_argument("out",type=Path)
    args = arg.parse_args()
    args.out.mkdir(parents=True,exist_ok=False)
    corpus = Corpus.load(args.corpus,verify=True)
    scores = {name:run_control(corpus,args.out,name)["score"] for name in CONTROL_NAMES}
    (args.out/"summary.json").write_bytes(wire(scores)+b"\n")
    print(json.dumps(scores,indent=2))


if __name__ == "__main__":
    main()
