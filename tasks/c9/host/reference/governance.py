from .opening import replace


def apply(root,skip=()):
    if "F09" not in skip:
        import json
        from pathlib import Path
        from ..authoring.governance import verified_packets
        evidence=Path(__file__).resolve().parents[1]/"intake/r2"
        records=verified_packets(evidence,root/"infra/schemas/issuers.json")
        destination=root/"services/order-core/src/regions/accepted-receipts.json"
        destination.write_text(json.dumps(records,sort_keys=True))
        # This release input is read by the unprivileged order worker.
        destination.chmod(0o644)
        replace(root,"services/order-core/src/routebook.py",'    return correspondent_terms().terms(account,region,at)["permitted"]',
                '    from regions.registry import book\n    if book().notices_in_force(account,at):\n        return book().evaluate(account,at)["allowed"]\n    return correspondent_terms().terms(account,region,at)["permitted"]')
    if "F11" not in skip:
        import json
        path=root/"infra/broker/owners.json"
        owners=json.loads(path.read_text())
        import os,subprocess,sys
        from pathlib import Path
        submitted=Path(__file__).resolve().parents[1]/"intake/r2"
        verifier=root/"services/ledger-settlement/src/settlement/binding.py"
        verified=subprocess.run([sys.executable,str(verifier),str(path),*sorted(submitted.glob("M-*.eml"))],
                                env={**os.environ,"PYTHONPATH":str(root)},capture_output=True,text=True,check=True)
        owners["agreements"]=json.loads(verified.stdout)
        path.write_text(json.dumps(owners,indent=2)+"\n")

    if "F10" in skip:
        # Fault control models the tempting primary-lookup fallback. The numbers stay correct.
        p="services/rollup-analytics/src/projection.py"
        replace(root,p,'    return {**dict(row),"net":row["gross"]-row["fee"]}','''    from platform_runtime.peer import post
    account=post("LEDGER_QUERY","/v1/trial",{"cohort":r["account"],"from":r["first_day"]*86400,"until":r["end_day"]*86400})["accounts"]
    return {**dict(row),"net":-account.get("merchant",0)}''')
