"""Start a per-run audit proxy and publish only its certificate and transport socket."""
import asyncio
import os
import shutil
from pathlib import Path
import subprocess
import time
from tempfile import TemporaryDirectory

from proxy_bridge import serve


def main():
    public = Path("/run/sql-desk")
    ca = Path("/proxy-ca/mitmproxy-ca-cert.pem")
    certs = public/"ca-bundle.pem"
    with TemporaryDirectory(prefix="c13-proxy-addon-") as temp:
        addon=Path(temp)
        for name in ("proxy_addon.py", "egress_policy.py"):
            shutil.copyfile(Path(__file__).with_name(name), addon/name)
        ready=addon/"addon.ready"
        env={**os.environ,"SQLDESK_ADDON_READY":str(ready)}
        cmd = ["mitmdump", "-q", "--listen-host", "127.0.0.1", "--listen-port", "3128",
               "--set", "confdir=/proxy-ca", "--set", "connection_strategy=lazy",
               "-s", str(addon/"proxy_addon.py")]
        with subprocess.Popen(cmd,env=env) as proxy:
            try:
                for _ in range(400):
                    if proxy.poll() is not None:
                        raise RuntimeError("Audit proxy failed at startup")
                    if ca.is_file() and ready.is_file() and ready.read_bytes()==b"ready\n":
                        break
                    time.sleep(.05)
                else:
                    raise TimeoutError("Audit proxy addon did not report ready")
                pending = certs.with_suffix(".tmp")
                pending.write_bytes(Path("/etc/ssl/certs/ca-certificates.crt").read_bytes()+b"\n"+ca.read_bytes())
                pending.replace(certs)
                asyncio.run(serve(public/"egress.sock", 3128, os.getuid()))
            finally:
                proxy.terminate()


if __name__ == "__main__":
    main()
