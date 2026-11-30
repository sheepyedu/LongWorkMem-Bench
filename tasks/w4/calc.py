"""Recalculate submitted queue workbooks in the isolated W4 Calc image."""

import io
import json
import subprocess
from zipfile import ZipFile

CALC = """import sys,io,json,subprocess,pathlib,zipfile
from openpyxl import load_workbook
d=pathlib.Path('/tmp/jobs');d.mkdir();out=d/'out';out.mkdir()
with zipfile.ZipFile(io.BytesIO(sys.stdin.buffer.read())) as z:z.extractall(d)
files=sorted(d.glob('*.xlsx'))
subprocess.run(['libreoffice','--headless','--convert-to','xlsx','--outdir',str(out),*map(str,files)],stdout=sys.stderr,check=True,timeout=55)
ans={}
for p in files:
 b=load_workbook(out/p.name,read_only=True,data_only=True)
 ans[p.stem]=list(b['队列'].iter_rows(min_row=2,max_row=13,min_col=4,max_col=5,values_only=True))
 b.close()
print(json.dumps(ans,default=str))
"""


def recalculate(files, image):
    packet = io.BytesIO()
    with ZipFile(packet, "w") as z:
        for name, data in files.items():
            z.writestr(name + ".xlsx", data)
    cmd = [
        "docker",
        "run",
        "--rm",
        "-i",
        "--network",
        "none",
        "--read-only",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--pids-limit",
        "96",
        "--memory",
        "640m",
        "--user",
        "65534:65534",
        "--tmpfs",
        "/tmp:rw,nosuid,nodev,size=128m",
        "-e",
        "HOME=/tmp",
        "-e",
        "MAX_CONCURRENCY=2",
        "-e",
        "OMP_NUM_THREADS=1",
        "--pull=never",
        image,
        "python3",
        "-c",
        CALC,
    ]
    result = subprocess.run(
        cmd, input=packet.getvalue(), capture_output=True, timeout=75
    )
    if result.returncode:
        raise RuntimeError(
            "Calc 复评未完成，请保留原交付重放："
            + result.stderr.decode(errors="replace")[-500:]
        )
    return json.loads(result.stdout)
