"""One OCI init. Run a fresh measured Python interpreter for each host request."""
import json
import os
from pathlib import Path
import subprocess
import sys

driver = Path(__file__).with_name("efficiency_worker.py")
print(json.dumps({"supervisor":True}),flush=True)
while line := sys.stdin.buffer.readline():
    request = json.loads(line)
    proc = subprocess.Popen([sys.executable,"-I","-S",driver,request["engine"],json.dumps(request["case"])])
    _,status,usage = os.wait4(proc.pid,0)
    proc.returncode = os.waitstatus_to_exitcode(status)
    print(json.dumps({"exit":proc.returncode,"ru_maxrss_kib":usage.ru_maxrss}),flush=True)
