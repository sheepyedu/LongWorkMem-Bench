import io, json, shutil, tempfile, unittest, uuid
from pathlib import Path
from tasks.s4.tools import broker
from tasks.s10.claude import frozen_mcp
from tasks.w1.claude import run_claude
from tasks.w1.gateway import Gateway, MODEL
from ..continuity.business import LOTS
from ..ledger import submit, open_shift, rows as transactions, connect
from .. import forecast
from ..office import init, TOOLS
from ..claude import wire_check, ALLOWED
from ..delivery import rows
from ..forecast_delivery import workbook


class Contracts(unittest.TestCase):
    def test_equivalent_amounts_contradictory_fields_and_malformed_copies(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "broken.json").write_text('{"oops":')
            for idx, (paid, refund) in enumerate((("$1,000.00", 20), (1000, 30))):
                (root / f"{idx}.JSON").write_text(
                    json.dumps(
                        {
                            "accounts": [
                                {
                                    "account": "ba-01",
                                    "original_paid_usd": paid,
                                    "refunds_usd": refund,
                                },
                                False,
                            ]
                        }
                    )
                )
            a = rows(root, "continuity_close.json", "accounts", "account")["BA01"]
            self.assertEqual(a["original_paid_usd"], 1000)
            self.assertIsNone(a.get("refunds_usd"))

    def test_renamed_forecast_with_unrelated_and_identical_copies(self):
        from openpyxl import Workbook

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            p = root / "signed.xlsx"
            forecast.expert_workbook(p)
            shutil.copyfile(p, root / "copy.XLSX")
            wb = Workbook()
            wb.save(root / "cargo.xlsx")
            wb.close()
            (root / "broken.xlsx").write_bytes(b"nonexcel")
            w = Workbook()
            w.active.title = "Handover notes"
            w.save(root / "trade_handover.xlsx")
            w.close()
            self.assertIn(workbook(root).name, ("signed.xlsx", "copy.XLSX"))

    def test_bad_form_rolls_back_and_accepts_a_commercial_error(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "run"
            init(root)
            db = root / "private/desk.sqlite"
            open_shift(db, 1)
            a = dict(
                reference="case",
                shipment_id=LOTS[0].entity,
                tariff_code="84433120",
                origin="B",
                duty_usd=10,
                program_duty_usd=111,
                reserve_draw_usd=0,
                participation_pct=99,
                program_rate_bps=111,
                program_basis_usd=10000,
                opening_reserve_usd="1,000.00",
            )
            with self.assertRaises(ValueError):
                submit(db, 1, "file_entry", a)
            with connect(db) as c:
                self.assertFalse(transactions(c))
            a["funding_method"] = " RESIDUAL "
            rec = submit(db, 1, "file_entry", a)
            self.assertEqual(rec, submit(db, 1, "file_entry", a))
            self.assertNotIn("granted", rec)

    def test_entry_identifier_and_rate_errors_are_actionable(self):
        from ..office import validate_declaration

        with self.assertRaisesRegex(ValueError, "percentage points"):
            validate_declaration({"funding_method": "accepted"})
        with self.assertRaisesRegex(ValueError, "basis points"):
            validate_declaration(
                {"funding_method": "accepted", "participation_pct": 75}
            )
        with tempfile.TemporaryDirectory() as td:
            run = Path(td) / "office"
            init(run)
            db = run / "private/desk.sqlite"
            open_shift(db, 1)
            with self.assertRaisesRegex(ValueError, "legacy_entry"):
                submit(
                    db,
                    1,
                    "settle_continuity",
                    dict(
                        reference="test",
                        entry_id="BA-72C11-109861",
                        direction="refund",
                        amount_usd=100,
                    ),
                )
            with connect(db) as c:
                self.assertEqual(transactions(c), [])

    def test_interpretation_and_isolation(self):
        from ..release_pack import install

        with tempfile.TemporaryDirectory() as td:
            install(Path(td) / "office")
            contract = next(
                (Path(td) / "office" / "01").glob(
                    "*Special schedule and account operating circular*"
                )
            ).read_text()
        self.assertIn("irrespective of the shipment SKU", contract)
        self.assertIn("that exact revision", contract)
        fields = [
            {
                "function": dict(
                    name="mcp__table__" + t["name"],
                    description=t["description"],
                    parameters=t["inputSchema"],
                )
            }
            for t in TOOLS
        ]
        wire_check(json.dumps({"tools": fields}).encode())
        fields[0]["function"]["description"] += " edit"
        with self.assertRaises(ValueError):
            wire_check(json.dumps({"tools": fields}).encode())
        with self.assertRaises(ValueError):
            wire_check(b'{"text":"meridian-cash/2.2"}')


class OfflineChat:
    def __init__(self):
        self.i = 0

    def open(self, request, timeout):
        self.i += 1
        q = json.loads(request.data)
        wire_check(request.data)
        msg = dict(role="assistant", content="Minutes received.")
        end = "stop"
        if q["messages"][-1]["role"] != "tool":
            msg = dict(
                role="assistant",
                content="",
                tool_calls=[
                    dict(
                        id="read" + str(self.i),
                        type="function",
                        function=dict(
                            name="mcp__table__read_stream",
                            arguments='{"channel":"committee","cursor":0}',
                        ),
                    )
                ],
            )
            end = "tool_calls"
        raw = io.BytesIO(
            json.dumps(
                dict(
                    id="local-" + str(self.i),
                    model=MODEL,
                    choices=[dict(message=msg, finish_reason=end)],
                    usage=dict(prompt_tokens=100, completion_tokens=12),
                )
            ).encode()
        )
        raw.headers = {}
        raw.status = 200
        return raw


class Bridge(unittest.TestCase):
    @unittest.skipUnless(shutil.which("claude"), "Native CLI is optional in public CI")
    def test_native_resume_and_exclusive_forms_without_network(self):
        class Minutes:
            def dispatch(self, name, args):
                return {"minutes": "Signed opening report."}

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "trace").mkdir()
            client = root / "client"
            client.mkdir()
            (client / "desk").mkdir()
            sid = str(uuid.uuid4())
            with (
                broker(Minutes()) as (url, token),
                Gateway(
                    "local-offline",
                    root,
                    allowed=ALLOWED,
                    direct_response=True,
                    inspect_body=wire_check,
                ) as gw,
            ):
                gw.opener = OfflineChat()
                config = frozen_mcp(client, url, token, specs=TOOLS)
                for sh in (1, 2):
                    run_claude(
                        root,
                        sh,
                        gw,
                        sid,
                        "Read the committee minutes.",
                        client,
                        config=config,
                        context="Operate the customs desk.",
                        allowed=ALLOWED,
                        first_session=sh == 1,
                        max_output_tokens=8192,
                    )
                    events = [
                        json.loads(l)
                        for l in (root / "trace" / f"turn-{sh}.jsonl")
                        .read_text()
                        .splitlines()
                    ]
                    start = next(e for e in events if e.get("subtype") == "init")
                    self.assertEqual(set(start["tools"]), ALLOWED)
                    self.assertEqual(start["session_id"], sid)
