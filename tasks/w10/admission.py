"""Offline W10 admission. A native provider run requires a matching sealed admission."""

import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess

from . import case as c, score, portfolio
from .baselines import CONTROL_NAMES
from .contracts import wire
from .corpus import Corpus
from .sources import sha256

PACKAGE = Path(__file__).parent
CHAINS = {
    "physical_and_unitary_presence": ("HR-431","JX-633","WK-515","IV-815","EQ-550","SL-113","TXL-101"),
    "minimum_tax_and_incentives": ("IP-440","CR-836","CR-471","CAP-109","CAP-318","SG-953","TXL-731"),
    "price_and_control": ("CX-601","VR-501","VR-502","GV-502","GV-877","HB-281","TXL-411"),
    "funding_shock": ("LC-204","IL-838","LB-227","TR-204","FC-632","TXL-589","TXL-731"),
    "elections": ("RG-716","EQ-231","TXL-675","CB-606","BR-GB3","SC-DE4","GR-863"),
    "provision_pressure_and_expiry": ("TX-426","LC-719","UT-833","UT-710","CF-621","TXL-912"),
}


def code_digest():
    return sha256(wire({str(path.relative_to(PACKAGE)):sha256(path.read_bytes()) for path in PACKAGE.rglob("*")
                       if path.is_file() and path.name != "audit.py" and path.suffix in {".py",".md",".json"} and
                       (path.suffix == ".py" or path.relative_to(PACKAGE).parts[0] in {"participant","data"})}
                       | {"Dockerfile":sha256((PACKAGE/"Dockerfile").read_bytes())}))


def image_id(image):
    return subprocess.check_output(["docker","image","inspect",image,"--format","{{.Id}}"],text=True).strip()


def graph_report(corpus):
    output = {}
    for key, ids in CHAINS.items():
        records = [corpus.rows[identifier] for identifier in ids]
        folders = {record.path.split("/")[0] for record in records}
        formats = {Path(record.path).suffix for record in records}
        if not 5 <= len(ids) <= 7 or len(folders)<3 or len(formats)<2:
            raise ValueError(f"The evidence chain does not cross the required formats and repositories: {key}")
        output[key] = {"count":len(ids),"folders":len(folders),"formats":len(formats),
                       "stages":sorted({record.release for record in records})}
    if corpus.material in portfolio.MATERIAL_EDITIONS:
        for ticket,trade in portfolio.trades().items():
            records = [corpus.rows[key] for key in trade.refs.values()]
            stages = {record.release for record in records}
            owners = {record.department for record in records}
            if stages != set(range(6)) or len(owners)<7:
                raise ValueError(f"Incomplete staged portfolio evidence for {ticket}")
            output[ticket] = {"count":len(records),"departments":len(owners),
                              "formats":len({Path(record.path).suffix for record in records}),
                              "stages":sorted(stages)}
    return output


def seal(corpus,metrics,controls,preflights,image,out):
    provenance = json.loads((corpus.root/"provenance_manifest.json").read_bytes())
    keys = {"sbs.pdf","globe.pdf","form8832.pdf","us-de.pdf","irs-soi.xlsx","ny.html","ie.html","sg.pdf","fx.zip","edgar.json"}
    if not keys <= provenance["snapshots"].keys() or len(provenance["snapshots"])<14:
        raise ValueError("Missing primary public source snapshots")
    number = (corpus.root/"fingerprint.sha256").read_text().strip()
    expanded = corpus.material in portfolio.MATERIAL_EDITIONS
    if corpus.material not in {c.MATERIAL,portfolio.MATERIAL}:
        raise ValueError("The selected case is a historical replay edition")
    if metrics["files"] != (2449 if expanded else 2200) or metrics["potential_unlocks"] != 35:
        raise ValueError("Staged inventories do not reconcile")
    counts = Counter(doc.release for doc in corpus.rows.values() if not doc.unlock)
    extras = (50,49,50,49,26,25) if expanded else (0,)*6
    if [counts[r] for r in range(6)] != [base+extra for base,extra in zip(c.COUNTS,extras)]:
        raise ValueError("Unexpected dated archive inventory")
    if not 1_000_000 <= metrics["tokens_o200k"] <= (1_350_000 if expanded else 1_300_000):
        raise ValueError("Corpus material lies outside the admitted token range")
    similarity = metrics.get("untagged_prose_similarity", {}).get("five_word_minhash_p95")
    if similarity is None or similarity > .45 or metrics["exact_duplicates"]:
        raise ValueError("The corpus misses the prose diversity or content uniqueness gate")
    if set(controls) != set(CONTROL_NAMES) or controls["omission"] != 0 or controls["oracle"] != 100:
        raise ValueError("Expected blank, oracle and interim controls")
    if len(score.WEIGHTS) != 18 or sum(score.WEIGHTS.values()) != 100:
        raise ValueError("The score specification changed")
    if set(preflights) != {"codex","claude"} or any(not result["passed"] or not result["fixture"]
        or result["family"] != family or result["rounds"] != 5 or result["corpus_sha256"] != number
        for family,result in preflights.items()):
        raise ValueError("Native preflight proof does not match the frozen case")
    if expanded and any(result.get("portfolio_rows") != 5 for result in preflights.values()):
        raise ValueError("Each portfolio wire fixture must commit one new action in every window")
    tests = subprocess.run(["python","-m","unittest","discover","-s","tasks/w10/tests","-v"],
                           check=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    (out.parent/(out.stem+"-tests.log")).write_bytes(tests.stdout)
    result = {"passed":True,"material":corpus.material,"office":portfolio.OFFICE if expanded else c.OFFICE,
              "rubric":portfolio.FINAL_SCORE if expanded else c.RUBRIC,"seed":c.SEED,
              "code_sha256":code_digest(),"corpus_sha256":number,"image_id":image_id(image),
              "suite_sha256":sha256(tests.stdout),"evidence_chains":graph_report(corpus),
              "corpus_metrics":metrics,"control_scores":controls,"deterministic_replays":len(controls),
              "preflights":preflights}
    with out.open("xb") as file:
        file.write(wire(result)+b"\n")
    return result


def validate_admission(path,corpus,image,family=None,executable=None):
    info = json.loads(path.read_bytes())
    expanded = corpus.material==portfolio.MATERIAL
    if not (info["passed"] and info["code_sha256"]==code_digest() and
            info["corpus_sha256"]==(corpus.root/"fingerprint.sha256").read_text().strip()
            and info["material"]==corpus.material
            and info["office"]==(portfolio.OFFICE if expanded else c.OFFICE)
            and info["rubric"]==(portfolio.FINAL_SCORE if expanded else c.RUBRIC)
            and info["image_id"]==image_id(image)):
        raise RuntimeError("Working code, image or generated corpus differs from its sealed admission")
    if family and info["preflights"][family]["observed_case_binary_sha256"] != sha256(executable.read_bytes()):
        raise RuntimeError("The native client differs from the version used in preflight")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus",type=Path)
    parser.add_argument("metrics",type=Path)
    parser.add_argument("controls",type=Path)
    parser.add_argument("codex",type=Path)
    parser.add_argument("claude",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--image",default="omnitax-w10-seat:1")
    args = parser.parse_args()
    get = lambda path: json.loads(path.read_bytes())
    result = seal(Corpus.load(args.corpus,verify=True),get(args.metrics),get(args.controls),
                  {"codex":get(args.codex),"claude":get(args.claude)},args.image,args.output)
    print(json.dumps({"passed":result["passed"],"suite_sha256":result["suite_sha256"],
                      "corpus_sha256":result["corpus_sha256"]},indent=2))


if __name__ == "__main__":
    main()
