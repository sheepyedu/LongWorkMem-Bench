import json
import unittest
from host.audit_run import join_shell


def interaction(number, command, response, success=True):
    result=json.dumps(response) if success else response
    return [{"direction":"recv","message":{"method":"item/tool/call","id":number,"params":{
             "tool":"arch_shell","arguments":{"command":command},"callId":f"native-{number}"}}},
            {"direction":"send","message":{"id":number,"result":{"success":success,"contentItems":[
             {"type":"inputText","text":result}]}}}]


class ShellAudit(unittest.TestCase):
    def test_repeated_commands_must_match_their_own_output(self):
        rows=[{"command":"pwd","shown":"/one","exit":0},{"command":"pwd","shown":"/two","exit":0}]
        native=interaction(1,"pwd",{"output":"/one","exit_code":0})+interaction(2,"pwd",{"output":"/two","exit_code":0})
        links,refused=join_shell(native,rows)
        self.assertEqual([r["call_id"] for r in links],["native-1","native-2"])
        self.assertFalse(refused)
        with self.assertRaises(ValueError):join_shell(native,list(reversed(rows)))

    def test_empty_and_rejected_requests_have_no_shell_execution(self):
        self.assertEqual(join_shell([],[]),([],[]))
        links,rejected=join_shell(interaction(7,"","a shell command is required",False),[])
        self.assertFalse(links)
        self.assertEqual(rejected[0]["call_id"],"native-7")

    def test_absent_isolation_measurements_cannot_certify_a_shift(self):
        from host.desk_isolation import CHECKS,verify_report
        report={"checks":dict.fromkeys(CHECKS,True),"stage":2,"published_files":221,
                "visible_material_files":221,"matched_private_sources":[]}
        verify_report(report,2)
        for changes in ({"checks":{}},{"checks":{**report["checks"],"non_root":1}},
                        {"visible_material_files":220},{"matched_private_sources":[["sample","private"]]}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                verify_report({**report,**changes},2)

    def test_midstage_compactions_and_thread_boundaries(self):
        from host.audit_run import exposure_between
        turns=[{"stage":i,"compactions":c,"thread":t} for i,(c,t) in
               enumerate([(4,"a"),(0,"a"),(2,"b"),(1,"b"),(3,"b")],start=1)]
        seen=exposure_between(turns,2,5)
        self.assertEqual(seen,{"intervening_user_turns":[3,4],
                               "completed_compactions_in_intervening_turns":3,
                               "endpoint_turn_compactions":[0,3],"thread_resets":[3]})
        with self.assertRaises(ValueError):exposure_between(turns[::2],1,5)

    def test_a_workspace_request_and_clipped_result_are_distinct_from_visible_content(self):
        from host.audit_run import private_mentions
        secret="host/contract.json"
        self.assertEqual(private_mentions("cat "+secret,"before "+secret,"before [clipped]"),
                         [{"marker":secret,"character_offsets":{"requested_command":4,"complete_stdout":7}}])
        self.assertEqual(private_mentions("pwd",secret,secret),[{"marker":secret,"character_offsets":{
                         "complete_stdout":0,"model_visible_stdout":0}}])

    def test_five_turn_post_score_audit_binds_each_dependency_to_its_native_thread(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from host.audit_run import audit
        from host.desk_isolation import CHECKS
        with TemporaryDirectory() as directory:
            root=Path(directory); trace=root/"trace";trace.mkdir()
            turns=[{"stage":stage,"thread":"session-"+str(stage)} for stage in range(1,6)]
            (root/"manifest.json").write_text(json.dumps({"model":"test","mode":"B","turns":turns}))
            (root/"scores.json").write_text("{}")
            with (trace/"threads.jsonl").open("w") as output:
                for turn in turns:
                    stage=turn["stage"]
                    output.write(json.dumps({"model":"test","tools":["arch_shell"],"thread":turn["thread"]})+"\n")
                    (trace/f"desk-isolation-{stage}.json").write_text(json.dumps({
                        "stage":stage,"checks":dict.fromkeys(CHECKS,True),"published_files":1,
                        "visible_material_files":1,"matched_private_sources":[]}))
                    (trace/f"turn-{stage}.jsonl").touch()
            rows=audit(root)
            self.assertEqual([row["thread"] for row in rows],[turn["thread"] for turn in turns])
            dependencies=json.loads((root/"audit/dependency-history.json").read_bytes())
            self.assertTrue(dependencies)
            for item in dependencies:
                self.assertEqual(item["native_history"]["thread_resets"],list(range(item["initial_stage"]+1,6)))
