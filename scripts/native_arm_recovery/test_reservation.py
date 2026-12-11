from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from arm64_http import model_service


class ReservationTests(unittest.TestCase):
    def test_held_worker_cannot_contact_model_until_released(self):
        upstream_requests = []

        class Provider(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                upstream_requests.append(self.rfile.read(int(self.headers["Content-Length"])))
                answer = b'{"model":"qwen4-35b-a3b"}'
                self.send_response(200)
                self.send_header("Content-Length", str(len(answer)))
                self.end_headers()
                self.wfile.write(answer)

        upstream = ThreadingHTTPServer(("127.0.0.1", 0), Provider)
        Thread(target=upstream.serve_forever, daemon=True).start()
        try:
            with TemporaryDirectory() as temp:
                root = Path(temp)
                reservation = root / "allow-model"
                relay = model_service(root, upstream.server_port, "trial-01",
                                      task="C9", reservation=reservation)
                try:
                    base = f"http://127.0.0.1:{relay.server_port}"
                    client = build_opener(ProxyHandler({}))
                    request = Request(base + "/v1/chat/completions",
                                      data=b'{"model":"qwen4-35b-a3b","stream":false}')
                    with client.open(base + "/probe", timeout=3) as response:
                        self.assertFalse(json.load(response)["ready"])
                    with self.assertRaises(HTTPError) as closed:
                        client.open(request, timeout=3)
                    self.assertEqual(closed.exception.code, 503)
                    closed.exception.close()
                    self.assertEqual(upstream_requests, [])

                    reservation.touch()
                    with client.open(base + "/probe", timeout=3) as response:
                        self.assertTrue(json.load(response)["ready"])
                    with client.open(request, timeout=3) as response:
                        self.assertEqual(response.status, 200)
                    self.assertEqual(len(upstream_requests), 1)
                finally:
                    relay.shutdown()
                    relay.server_close()
        finally:
            upstream.shutdown()
            upstream.server_close()


if __name__ == "__main__":
    unittest.main()
