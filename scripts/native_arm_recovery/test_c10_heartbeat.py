import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from urllib.request import ProxyHandler,build_opener

import arm64_http
import c10_heartbeat as heartbeat


class Tests(unittest.TestCase):
    def test_c10_scans_native_manifest_without_payload(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'private').mkdir();(root/'run/trace').mkdir(parents=True)
            (root/'run/artifacts').mkdir();(root/'run/releases/r1').mkdir(parents=True)
            source1='a'*64;source2='b'*64;binary='c'*64
            (root/'private/progress-phase.json').write_text(json.dumps({'phase':'grade','secret':'do-not-send'}))
            (root/'run/manifest.json').write_text(json.dumps({'turns':[{'stage':1,'source':source1,'binary':binary},
                {'stage':2,'source':source2,'binary':None}],'secret':'do-not-send'}))
            for source in (source1,source2):(root/'run/artifacts'/f'{source}.tar.gz').touch()
            (root/'run/trace/api-0001.json').write_text('{"response":"do-not-send"}')
            tool=root/'run/trace/tools-1.jsonl';tool.write_text('{"command":"do-not-send"}\n{"partial":')
            scanner=heartbeat.Scanner('trial-03',root)
            expected={'trial':'trial-03','phase':'grade','frozen_stages':2,'built_stages':1,'api_requests':1,'tool_receipts':1}
            self.assertEqual(scanner.scan(),expected);self.assertNotIn('do-not-send',json.dumps(scanner.scan()))
            with tool.open('a') as f:f.write('1}\n')
            self.assertEqual(scanner.scan()['tool_receipts'],2)
            (root/'private/progress-phase.json').write_text('{"phase":"do-not-send"}')
            self.assertEqual(scanner.scan()['phase'],'grade')

    def test_strict_validation_keeps_c7_contract(self):
        c7={'trial':'trial-01','phase':'grade','sealed_stages':3,'graded_units':4,'api_requests':10,'tool_receipts':20}
        c10={'trial':'trial-03','phase':'post_verify','frozen_stages':4,'built_stages':3,'api_requests':10,'tool_receipts':20}
        self.assertTrue(arm64_http.valid_progress(c7,'trial-01','C7'))
        self.assertTrue(arm64_http.valid_progress(c10,'trial-03','C10'))
        for bad in (c10|{'built_stages':5},c10|{'api_requests':True},c10|{'phase':'scores'},
                    c10|{'tool_receipts':1000001},c10|{'secret':'bad'}):
            self.assertFalse(arm64_http.valid_progress(bad,'trial-03','C10'))
        self.assertFalse(arm64_http.valid_progress(c10,'trial-04','C10'))
        self.assertFalse(arm64_http.valid_progress(c7,'trial-01','C10'))
        self.assertFalse(arm64_http.valid_progress(c10,'trial-03','C7'))

    def test_authenticated_loopback_handler_accepts_only_schema(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);service=arm64_http.model_service(root,18700,'trial-03',task='C10')
            try:
                body={'trial':'trial-03','phase':'trial','frozen_stages':2,'built_stages':1,'api_requests':4,'tool_receipts':5}
                heartbeat.post(build_opener(heartbeat.NoRedirect(),ProxyHandler({})),
                               f'http://127.0.0.1:{service.server_port}/progress',body)
                saved=json.loads((root/'progress.json').read_text())
                self.assertEqual({k:saved[k] for k in body},body);self.assertIs(type(saved['received_at_epoch']),int)
            finally:service.shutdown();service.server_close()

    def test_endpoint_restriction(self):
        heartbeat.endpoint('http://127.0.0.1:18780/progress')
        for url in ('https://127.0.0.1:18780/progress','http://example.com:18780/progress',
                    'http://127.0.0.1:18780/progress?key=x','http://localhost:18780/progress'):
            with self.assertRaises(ValueError):heartbeat.endpoint(url)
