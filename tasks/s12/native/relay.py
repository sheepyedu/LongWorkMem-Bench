"""Internal-only provider transport. Carries Responses data over the host's stdio."""
from base64 import b64decode,b64encode
from http.server import BaseHTTPRequestHandler,HTTPServer
import json
import sys


class Bridge(BaseHTTPRequestHandler):
    protocol_version="HTTP/1.1"

    def log_message(self,*_):
        pass

    def do_POST(self):
        if self.path not in ("/v1/responses","/v1/responses/compact"):
            self.send_error(404)
            return
        try:
            body=self.rfile.read(int(self.headers["Content-Length"]))
            data=json.loads(body)
            if data.get("model")!="gpt-6.1-terra":
                self.send_error(400,"Unsupported model")
                return
            print(json.dumps({"path":self.path,"body":b64encode(body).decode()}),flush=True)
            head=json.loads(sys.stdin.readline())
            self.send_response(head["status"])
            self.send_header("Content-Type",head["type"])
            self.send_header("Connection","close")
            if head.get("request_id"):
                self.send_header("X-Request-Id",head["request_id"])
            self.end_headers()
            while True:
                row=json.loads(sys.stdin.readline())
                if "chunk" not in row:
                    break
                self.wfile.write(b64decode(row["chunk"]))
                self.wfile.flush()
        finally:
            self.close_connection=True


if __name__=="__main__":
    HTTPServer(("0.0.0.0",8788),Bridge).serve_forever()
