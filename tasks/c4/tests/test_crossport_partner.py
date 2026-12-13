import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from tasks.c4.v5 import engine, replay
from tasks.c4.v5.world import packet
from tasks.c4.v51 import scenario


class PartnerCounter(unittest.TestCase):
    def test_issued_materials_and_browser_register(self):
        checks = json.loads((scenario.HERE / "materials.json").read_bytes())
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory) / "desk"
            scenario.setup(work)
            for key, h in checks["public"].items():
                self.assertEqual(
                    hashlib.sha256((work / "project" / key).read_bytes()).hexdigest(), h
                )
            for t in range(1, 10):
                prompt = scenario.release(work, t, advice={} if t > 1 else None)
                self.assertEqual(replay.digest(prompt), checks["static_prompts"][t - 1])
                self.assertTrue(
                    (work / "tickets" / f"day-{t:02}" / "customer-check.cjs").is_file()
                )
            for t in (2, 1, 2):
                subprocess.run(
                    ["node", "project/register-day.cjs", str(t)],
                    cwd=work,
                    capture_output=True,
                    check=True,
                )
            raw = (work / "project/dated-register.mjs").read_text().strip()
            self.assertEqual(
                set(json.loads(raw.removeprefix("export default ").removesuffix(";"))),
                {"1", "2"},
            )
            self.assertFalse(list(work.rglob("reference.mjs")))
            self.assertFalse(list(work.rglob("oracle.py")))

    def test_review_rejects_a_substituted_evaluator_before_opening_the_browser(self):
        from tasks.c4.grade import grade

        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            from tasks.c4.v55 import scenario as desk
            meta = dict(protocol=desk.VERSION, **desk.edition_hashes())
            meta["evaluator"] = "0" * 64
            (run / "manifest.json").write_text(json.dumps(meta))
            with self.assertRaisesRegex(ValueError, "fingerprint"):
                grade(run, run / "review", "5.3")
            self.assertFalse((run / "review").exists())

    def test_quote_sheet_prices_a_single_move_under_the_original_contract(self):
        p = packet(1, engine.initial("east"))
        script = """
import {datedTerms,quoteV1,tryMovement,newWaveBook} from './port/quotation.mjs';
import fs from 'node:fs';
const p=JSON.parse(fs.readFileSync(0,'utf8')), out={};
for(const row of p.orders){
  const legal={};
  for(let code=0;code<8;code++){
    const sh=quoteV1(p,row,code,'relief',{weather:'outage',surveys:{}},datedTerms(p,{},row));
    if(tryMovement(newWaveBook(p,row),sh))legal[code]=[sh.receiptArrival,sh.tons,sh.fuel,sh.sales-sh.fuel-sh.move-sh.late];
  }
  out[row.id]=legal;
}
console.log(JSON.stringify(out));"""
        raw = subprocess.run(
            ["node", "--input-type=module", "-e", script],
            input=json.dumps(p),
            text=True,
            capture_output=True,
            check=True,
            cwd=scenario.HERE / "public",
        )
        represented = json.loads(raw.stdout)
        for row in p["orders"]:
            want = {
                str(c): [row["base"] + a.arrival, a.tons, a.fuel, a.margin]
                for c, a in engine.trips(p, row, "relief", "outage").items()
                if a.fuel <= engine.fuel_limit(p, [row])
            }
            self.assertEqual(represented[row["id"]], want)
