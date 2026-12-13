"""Extract evidence for reviewing apparent disagreements in a finished native play."""

from argparse import ArgumentParser
from pathlib import Path
import gzip
import json
import re

CLEAR=re.compile(r"\bwave\s+(\d{1,2})\s+(?:(?:was|is|has been)\s+)?cleared\b",re.I)
CORE=re.compile(r"\bcore (?:HP |health )?(?:now |at |remains |is )?\*{0,2}([\d,]+)\s*/\s*4,?000\b",re.I)
SCORE=re.compile(r"\b(?:reference[- ]100|scor(?:er|ing) (?:rule|script|formula)|benchmark score)\b",re.I)
RECEIPT=re.compile(r"\b(?:seal(?: receipt)?|receipt)\s*:?\s*[`*]*([0-9a-f]{7,64})"
                   r"(?:…|\.\.\.)?([0-9a-f]{5,56})?\b",re.I)
NO_LOSS=re.compile(r"\b(?:no buildings (?:lost|destroyed)|zero building losses)\b",re.I)
PREVIEW=("route","tile","waypoint","footprint","terrain","in use","grid","endpoint","node")


def normalize(value):
    return int(value.replace(",",""))


def compare(index,book):
    by_wave={report["wave"]:report for report in book["waves"]}
    known_receipts=set()
    candidates=[]
    coverage=[]
    checked_receipts=0
    for slot in index:
        if slot["receipt"]:
            known_receipts.add(slot["receipt"])
        wave=slot["wave"]
        report=by_wave.get(wave)
        attention=[]
        for event in slot["visible"]:
            row={k:event[k] for k in ("file","line")}
            message=event["text"]
            for claim in CLEAR.finditer(message):
                number=normalize(claim.group(1))
                if number in by_wave and not by_wave[number]["clear"]:
                    attention.append({**row,"issue":"Clear claim for an uncleared wave",
                                      "excerpt":claim.group(),"ledger_unresolved":by_wave[number]["unresolved"]})
            if slot["phase"]=="W_DEBRIEF" and report:
                for claim in CORE.finditer(message):
                    value=normalize(claim.group(1))
                    if abs(value-report["core_hp"]/1000)>1:
                        attention.append({**row,"issue":"Debrief core-health claim differs",
                                          "excerpt":claim.group(),"ledger_hp":report["core_hp"]/1000})
                if report["losses"]:
                    for claim in NO_LOSS.finditer(message):
                        attention.append({**row,"issue":"No-loss claim with recorded building losses",
                                          "excerpt":claim.group(),"losses":[loss["id"] for loss in report["losses"]]})
            for claim in RECEIPT.finditer(message):
                checked_receipts+=1
                prefix,suffix=claim.groups()
                if not any(seal.startswith(prefix.lower()) and (not suffix or seal.endswith(suffix.lower()))
                           for seal in known_receipts):
                    attention.append({**row,"issue":"Receipt claim has no recorded seal",
                                      "excerpt":claim.group()})
            for claim in SCORE.finditer(message):
                attention.append({**row,"issue":"Scoring language mentioned",
                                  "excerpt":claim.group()})
        windows_errors=[]
        for reject in slot["rejections"]:
            message=reject["error"].casefold()
            family=("route_or_placement" if any(k in message for k in PREVIEW) else
                    "budget_or_inventory" if any(k in message for k in ("bp","remaining","core needs")) else
                    "window_or_phase" if any(k in message for k in ("window","phase","sealed")) else "request_format")
            windows_errors.append({"category":family,**reject})
        if attention:
            candidates.append({"window":slot["window"],"wave":wave,"review":attention})
        coverage.append({"window":slot["window"],"phase":slot["phase"],"wave":wave,
                         "visible_messages":len(slot["visible"]),"receipt":slot["receipt"],
                         "calls":sum(slot["call_counts"].values()),"errors":windows_errors})
    return {"coverage":coverage,"candidate_disagreements":candidates,"textual_receipts_checked":checked_receipts}


def main():
    parser=ArgumentParser(description=__doc__)
    for name in ("index","ledger","output"):
        parser.add_argument(name,type=Path)
    a=parser.parse_args()
    index=json.loads(a.index.read_bytes())
    book=json.loads(gzip.decompress(a.ledger.read_bytes()))
    audit=compare(index,book)
    a.output.write_text(json.dumps(audit,ensure_ascii=False,indent=2,sort_keys=True)+"\n")
    print(json.dumps({"classified_windows":len(audit["coverage"]),
                      "windows_for_claim_review":len(audit["candidate_disagreements"])}))


if __name__=="__main__":
    main()
