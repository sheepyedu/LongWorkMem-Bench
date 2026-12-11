import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import arm64_http
import c7_heartbeat as heartbeat

spec=importlib.util.spec_from_file_location('c7_live',Path(__file__).with_name('c7_live.py'))
live=importlib.util.module_from_spec(spec);spec.loader.exec_module(live)


class Tests(unittest.TestCase):
    def test_legacy_and_optional_schema(self):
        old={'trial':'trial-02','phase':'trial','sealed_stages':1,'graded_units':0,'api_requests':2,'tool_receipts':3}
        self.assertTrue(arm64_http.valid_progress(old,'trial-02','C7'))
        self.assertTrue(arm64_http.valid_progress(old|{'tool_active':True,'tool_seconds':86400},'trial-02','C7'))
        self.assertTrue(arm64_http.valid_progress(old|{'tool_active':False,'tool_seconds':0},'trial-02','C7'))
        for extra in ({'tool_active':True},{'tool_active':1,'tool_seconds':1},
                      {'tool_active':True,'tool_seconds':True},{'tool_active':True,'tool_seconds':86401},
                      {'tool_active':False,'tool_seconds':1},{'tool_active':True,'tool_seconds':1,'command':'secret'}):
            self.assertFalse(arm64_http.valid_progress(old|extra,'trial-02','C7'))
        self.assertFalse(arm64_http.valid_progress(old|{'phase':'grade','tool_active':True,'tool_seconds':1},'trial-02','C7'))

    def test_mcp_tool_run_marker_has_no_command_or_output(self):
        with TemporaryDirectory() as temp:
            run=Path(temp);(run/'trace').mkdir()
            msg={'id':1,'method':'tools/call','params':{'name':'shell','arguments':{'command':'secret-command'}}}
            seen=[]
            def mock_run(argv,**kwargs):
                marker=json.loads((run/'trace/tool-active-1.json').read_text());seen.append(marker)
                self.assertEqual(set(marker),{'pid','start_ticks','started_monotonic'})
                self.assertEqual(argv[:5],['docker','exec','-w','/work','test-container'])
                return subprocess.CompletedProcess(argv,0,b'secret-output')
            with patch.dict(os.environ,{'LWM_C7_TOOL_OBSERVABILITY':'1'}), \
                 patch.object(sys,'stdin',io.StringIO(json.dumps(msg)+'\n')), \
                 patch.object(live.subprocess,'run',side_effect=mock_run),contextlib.redirect_stdout(io.StringIO()):
                live.serve(run,'1','test-container')
            self.assertEqual(len(seen),1);self.assertFalse((run/'trace/tool-active-1.json').exists())
            self.assertNotIn('secret',json.dumps(seen))

    def test_active_status_requires_live_matching_docker_child(self):
        with TemporaryDirectory() as temp:
            root=Path(temp);run=root/'run';(run/'trace').mkdir(parents=True);(root/'private').mkdir()
            (root/'private/progress-phase.json').write_text('{"phase":"trial"}')
            program="import ctypes,time;ctypes.CDLL(None).prctl(15,b'docker',0,0,0);print('ready',flush=True);time.sleep(20)"
            child=subprocess.Popen([sys.executable,'-c',program],stdout=subprocess.PIPE,text=True)
            try:
                self.assertEqual(child.stdout.readline().strip(),'ready')
                with patch.dict(os.environ,{'LWM_C7_TOOL_OBSERVABILITY':'1'}):marker=live.tool_started(run,'1')
                scanner=heartbeat.Scanner('trial-02',root,tool_status=True)
                active=scanner.scan();self.assertTrue(active['tool_active']);self.assertGreaterEqual(active['tool_seconds'],0)
                data=json.loads(marker.read_text());original=dict(data);data['start_ticks']+=1;marker.write_text(json.dumps(data))
                stale=scanner.scan();self.assertFalse(stale['tool_active']);self.assertEqual(stale['tool_seconds'],0)
                original['started_monotonic']-=100000;marker.write_text(json.dumps(original))
                self.assertEqual(scanner.scan()['tool_seconds'],86400)
                child.terminate();child.wait(timeout=5)
                done=scanner.scan();self.assertFalse(done['tool_active']);self.assertEqual(done['tool_seconds'],0)
            finally:
                if child.poll() is None:child.terminate();child.wait(timeout=5)
                if child.stdout:child.stdout.close()
