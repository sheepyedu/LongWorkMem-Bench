import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.request import ProxyHandler, build_opener

import c7_heartbeat as h


class Tests(unittest.TestCase):
    def test_strict_endpoint(self):
        self.assertEqual(h.endpoint('http://127.0.0.1:18780/progress'),'http://127.0.0.1:18780/progress')
        for url in ('http://example.com:18780/progress','http://localhost:18780/progress',
                    'https://127.0.0.1:18780/progress','http://127.0.0.1:18780/v1/chat/completions',
                    'http://127.0.0.1:18780/progress?secret=x','http://u:p@127.0.0.1:18780/progress'):
            with self.assertRaises(ValueError):h.endpoint(url)

    def test_bounded_counts_and_no_raw_content(self):
        with TemporaryDirectory() as temp:
            root=Path(temp);(root/'private').mkdir();(root/'run/trace').mkdir(parents=True)
            (root/'run/snapshots').mkdir();(root/'evaluation/grades').mkdir(parents=True)
            (root/'private/progress-phase.json').write_text(json.dumps({'phase':'trial','secret':'do-not-publish'}))
            (root/'run/manifest.json').write_text(json.dumps({'turns':[{'stage':1,'secret':'do-not-publish'}]}))
            (root/'run/snapshots/r1.tar.gz').touch()
            (root/'run/trace/api-0001.json').write_text('{"secret":"do-not-publish"}')
            tool=root/'run/trace/tools-1.jsonl';tool.write_text('{"content":"do-not-publish"}\n{"partial":')
            (root/'evaluation/grades/r1-unit.json').touch()
            scanner=h.Scanner('trial-02',root);first=scanner.scan()
            self.assertEqual(first,{'trial':'trial-02','phase':'trial','sealed_stages':1,'graded_units':1,'api_requests':1,'tool_receipts':1})
            self.assertNotIn('do-not-publish',json.dumps(first));self.assertEqual(scanner.scan(),first)
            with tool.open('a') as f:f.write('1}\n')
            self.assertEqual(scanner.scan()['tool_receipts'],2)
            (root/'private/progress-phase.json').write_text('{"phase":"do-not-publish"}')
            self.assertEqual(scanner.scan()['phase'],'trial')

    def test_loopback_post_carries_only_schema(self):
        received=[]
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                received.append((self.path,json.loads(self.rfile.read(int(self.headers['Content-Length'])))))
                self.send_response(200);self.end_headers()
        service=ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=Thread(target=service.serve_forever,daemon=True);thread.start()
        try:
            body={'trial':'trial-01','phase':'grade','sealed_stages':5,'graded_units':4,'api_requests':3,'tool_receipts':2}
            h.post(build_opener(h.NoRedirect(),ProxyHandler({})),f'http://127.0.0.1:{service.server_port}/progress',body)
            self.assertEqual(received,[('/progress',body)])
        finally:service.shutdown();service.server_close();thread.join()
