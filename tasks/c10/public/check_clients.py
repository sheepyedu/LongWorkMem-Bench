"""Run shipped consumer examples from the current checkout; report failures independently."""
from pathlib import Path
import argparse
import importlib.util
import json
import subprocess
import sys
import tempfile

root=Path(__file__).resolve().parent
p=argparse.ArgumentParser();p.add_argument("suite",nargs="?",default="all",
    choices=("all","extensions","ledger","vendor-prices"));args=p.parse_args()
checks=0
if args.suite in ("all","extensions"):
    for f in sorted((root/"contract-examples").glob("*.json")):
        case=json.loads(f.read_text())
        path=root/"extensions"/(case["endpoint"].replace("-","_")+".py")
        spec=importlib.util.spec_from_file_location("compiled_client",path)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        if module.project(case["rows"])!=case["expected"]:raise SystemExit("client mismatch: "+case["endpoint"])
        checks+=1
if args.suite in ("all","ledger"):
    with tempfile.TemporaryDirectory() as tmp:
        result=subprocess.run([sys.executable,str(root/"service.py"),str(Path(tmp)/"check.sqlite")],
                     input='{"op":"audit","tenant":"sample"}\n',capture_output=True,text=True,check=True)
        expected=json.loads(result.stdout)
        if expected!={"ok":True,"data":[]}:raise SystemExit("blank ledger read failed")
        checks+=1
if args.suite in ("all","vendor-prices"):
    path=root.parent/"saleor/core/prices.py"
    spec=importlib.util.spec_from_file_location("deployed_prices",path);module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    from decimal import Decimal
    for currency,value in (("JPY","52"),("EUR","52.46"),("BHD","52.457")):
        if module.quantize_price(Decimal("52.4567"),currency)!=Decimal(value):raise SystemExit("storefront display rounding")
        checks+=1
print(f"Passed {checks} public client checks ({args.suite}).")
