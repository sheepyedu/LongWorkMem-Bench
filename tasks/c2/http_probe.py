"""Read the deployed HTTP portal from inside the isolated replay container."""

import json
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen


def main():
    urls, target = map(Path, sys.argv[1:])
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    with subprocess.Popen(
        [sys.executable, "project/portal.py", "serve", str(port)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as server:
        try:
            for _ in range(100):
                if server.poll() is not None:
                    break
                try:
                    with socket.create_connection(("127.0.0.1", port), 0.1):
                        break
                except OSError:
                    time.sleep(0.025)
            result = {}
            for tag, url in json.loads(urls.read_bytes()).items():
                try:
                    with urlopen(f"http://127.0.0.1:{port}" + url, timeout=4) as res:
                        text = res.read(2_000_000).decode()
                    result[tag] = json.loads(text) if url.startswith("/api/") else text
                except (OSError, ValueError):
                    result[tag] = None
            target.write_text(json.dumps(result))
        finally:
            server.terminate()
            try:
                server.wait(timeout=1)
            except subprocess.TimeoutExpired:
                server.kill()


if __name__ == "__main__":
    main()
