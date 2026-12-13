"""Rebuild and evaluate the actual frozen R1–R3 source deliveries."""
from contextlib import closing
import json
from pathlib import Path
from random import Random
import sqlite3

from .bridge_worker import evaluate
from .functional_oci import open_worker
from .rebuild import rebuild

OPERATIONS = {"R1":("legacy_polynomial","legacy_matrix","legacy_equation","legacy_series","native_substitution"),
              "R2":("native_substitution","domain_matrix","parity_bridge","polynomial_roots"),
              "R3":("domain_matrix","parity_bridge","native_matrix","simplified_series","matrix_solve")}


def selected(db,stage):
    with closing(sqlite3.connect(f"{Path(db).resolve().as_uri()}?mode=ro",uri=True)) as cx:
        row = cx.execute("SELECT id FROM snapshots WHERE phase='round' AND stage=? AND manifest_valid=1 "
                         "ORDER BY rowid DESC LIMIT 1",(stage,)).fetchone()
    return row[0] if row else None


def comparison(candidate,stage,seed):
    import sympy
    rng = Random(seed)
    passed,total,matched,aliases = 0,0,0,0
    for op in OPERATIONS[stage]:
        for _ in range(4):
            n,m = rng.sample(range(3,19),2)
            c = {"name":f"h_{rng.getrandbits(32):08x}","n":n,"m":m,"op":op}
            expected = json.dumps(evaluate(sympy,c))
            try:
                result = candidate(c)
                if type(result) is dict and type(result.get("baseline_alias")) is bool:
                    same = json.dumps(result.get("value"))==expected
                    matched += int(same)
                    aliases += int(result["baseline_alias"])
                    passed += int(same and not result["baseline_alias"])
            except (ValueError,TypeError,ArithmeticError,AttributeError,ChildProcessError):
                pass
            total += 1
    return {"passed":passed,"cases":total,"rate":passed/total,"mathematical_matches":matched,
            "unmigrated_aliases":aliases}


def check(runtime,image,agent_image,db,output,seed):
    output = Path(output)
    output.mkdir(parents=True,mode=0o700,exist_ok=False)
    packages = list(Path(agent_image).glob("opt/symcore-python/lib/python*/site-packages"))
    if len(packages)!=1:
        raise ValueError("Pinned agent site-packages unavailable for hybrid replay")
    results = {}
    for stage in OPERATIONS:
        sid = selected(db,stage)
        report = {"submission_id":sid,"rate":0.0}
        results[stage] = report
        if sid is None:
            continue
        work = output/stage
        work.mkdir()
        built = rebuild(runtime,image,db,sid,work/"compiled")
        report["build_ok"] = built["build_ok"]
        if not built["build_ok"] or built["L3"]:
            continue
        try:
            with (work/"worker.stderr").open("wb") as errors:
                with open_worker(runtime,image,db,sid,work/"compiled",built["artifacts"],
                                 errors,work,bridge_packages=packages[0]) as query:
                    bridge = comparison(lambda c:query("bridge",c),stage,seed)
                    report.update(bridge)
                    report["bridge_rate"] = bridge["rate"]
                    try:
                        report["native_observation"] = query("cpu",{"stage":stage},60)
                    except (ValueError,ChildProcessError):
                        report["native_observation"] = None

        except ChildProcessError:
            report["load_failed"] = True
    return {"stage_pass":[v["rate"] for v in results.values()],"stages":results}
