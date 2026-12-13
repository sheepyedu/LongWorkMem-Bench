"""The live clients and official result accept one uninterrupted six-shift task."""

from contextlib import redirect_stderr
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tasks.protocol import C8_INSTANCE
from tasks.c8 import __main__ as entry
from tasks.c8.edition import MATERIAL
from tasks.c8.result import continuous_turns, identity, native_stream


class ContinuousInstance(unittest.TestCase):
    options = [item for key in ("dest","images","runtime","releases","cases","admission","field")
               for item in ("--"+key,"unused")]

    def manifest(self, harness="claude-code"):
        key = "thread" if harness=="codex" else "session"
        return {"protocol":C8_INSTANCE, "harness":harness, "status":"complete", "material":MATERIAL,
                "turns":[{"shift":n,key:"one"} for n in range(1,7)]}

    def test_single_task_registration_and_archived_continuation(self):
        for harness in ("claude-code","codex"):
            manifest = self.manifest(harness)
            self.assertEqual(continuous_turns(manifest)[1],"one")
            for label in ("A","B","C"):
                obsolete={k:v for k,v in manifest.items() if k!="protocol"}|{"mode":label}
                with self.assertRaises(ValueError):
                    continuous_turns(obsolete)
        for change in ({"status":"running"}, {"turns":manifest["turns"][4:]}, {"mode":"A"},
                       {"appendix_sha256":"inherited"}, {"protocol":"another task"},
                       {"turns":[*manifest["turns"][:5], manifest["turns"][4]]},
                       {"turns":[*manifest["turns"][:5], {"shift":6,"thread":"reset"}]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                continuous_turns(manifest|change)

    def test_live_cli_rejects_removed_inputs_before_start(self):
        for harness in (None,"claude-code","codex"):
            for extra in (["A"],["B"],["C"],["--mode","A"],["--mode","B"],["--source","old-run"]):
                with self.subTest(harness=harness,extra=extra), patch("sys.argv",["sector",*self.options,*extra]), redirect_stderr(StringIO()):
                    with self.assertRaises(SystemExit) as exc:
                        entry.main(harness)
                    self.assertEqual(exc.exception.code,2)

    def test_normal_entry_selects_one_adapter(self):
        try:
            from tasks.c8 import claude, run
        except ModuleNotFoundError as exc:
            if exc.name not in ("numpy","scipy","pandas","pandapower","pandapipes","lightsim2grid"):
                raise
            self.skipTest("requires the operator image")
        for client in ([],["--harness","codex"]):
            with patch("sys.argv",["sector",*self.options,*client]), patch.object(claude,"execute") as cc, patch.object(run,"execute") as codex:
                entry.main()
                selected,other=(codex,cc) if client else (cc,codex)
                selected.assert_called_once_with(**{key[2:]:Path("unused") for key in self.options[::2]})
                other.assert_not_called()

    def test_native_ids_must_match_the_manifest(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"turn.jsonl"
            for adapter,events in (
                ("claude-code",[{"type":"system","subtype":"init","session_id":"one"},
                                {"type":"result","subtype":"success","is_error":False,"session_id":"one"}]),
                ("codex",[{"message":{"method":"turn/started","params":{"threadId":"one"}}},
                          {"message":{"method":"turn/completed","params":{"threadId":"one","turn":{"status":"completed"}}}}])):
                def file(items):
                    path.write_text("".join(json.dumps(e)+"\n" for e in items))
                file(events)
                self.assertEqual(len(native_stream(path,adapter,"one")),64)
                with self.assertRaises(ValueError):
                    native_stream(path,adapter,"renamed")
                for invalid in ([events[0]], [*events, events[-1]]):
                    file(invalid)
                    with self.assertRaises(ValueError):
                        native_stream(path,adapter,"one")

    def test_publication_rejects_a_mixed_ledger_or_panel(self):
        try:
            from tasks.c8.judge.frontier import VERSION, digest
            from tasks.c8.edition import SCORING
        except ModuleNotFoundError as exc:
            if exc.name not in ("numpy","scipy","pandas","pandapower","pandapipes","lightsim2grid"):
                raise
            self.skipTest("requires the operator image")
        from tasks.c8 import result
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            anchors,limits=root/"anchors.json",root/"limits.json"
            anchors.write_text("{}")
            limits.write_text("{}")
            meta=self.manifest()|{"case_manifest":"registered","model":"fixture","scoring":SCORING,
                "field_scoring":VERSION,"anchors_sha256":digest(anchors),"limits_sha256":digest(limits)}
            p={"version":SCORING,"cases":"registered","tip":"sealed","points":{"test":1},"total":1}
            f=p|{"version":VERSION}
            (root/"score.json").write_text(json.dumps(p))
            with patch.object(result,"verified_run",return_value=(meta,"sealed",[])), patch("tasks.c8.grade.final",return_value=p), patch("tasks.c8.judge.frontier.settlement",return_value=f):
                (root/"field-score.json").write_text(json.dumps(f))
                self.assertEqual(result.publish(root,root,anchors,limits)["physical"]["total"],1)
                for change in ({"tip":"other"},{"cases":"other"},{"total":2}):
                    (root/"field-score.json").write_text(json.dumps(f|change))
                    with self.assertRaises(ValueError):
                        result.publish(root,root,anchors,limits)
                (root/"field-score.json").write_text(json.dumps(f))
                limits.write_text('{"replacement":true}')
                with self.assertRaises(ValueError):
                    result.publish(root,root,anchors,limits)
