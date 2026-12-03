"""Start a per-run audit proxy and publish only its certificate and transport socket."""
import asyncio
import os
from pathlib import Path
import subprocess
import time

from proxy_bridge import serve


def main():
    public = Path("/run/sql-desk")
    ca = Path("/proxy-ca/mitmproxy-ca-cert.pem")
    certs = public/"ca-bundle.pem"
    cmd = ["mitmdump", "-q", "--listen-host", "127.0.0.1", "--listen-port", "3128",
           "--set", "confdir=/proxy-ca", "--set", "connection_strategy=lazy",
           "-s", str(Path(__file__).with_name("proxy_addon.py"))]
    with subprocess.Popen(cmd) as proxy:
        try:
            for _ in range(400):
                if proxy.poll() is not None:
                    raise RuntimeError("Audit proxy failed at startup")
                if ca.is_file():
                    break
                time.sleep(.05)
            pending = certs.with_suffix(".tmp")
            pending.write_bytes(Path("/etc/ssl/certs/ca-certificates.crt").read_bytes()+b"\n"+ca.read_bytes())
            pending.replace(certs)
            asyncio.run(serve(public/"egress.sock", 3128, os.getuid()))
        finally:
            proxy.terminate()


if __name__ == "__main__":
    main()
