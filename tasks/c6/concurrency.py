"""Barrier-controlled schedules on two independent client connections to one store."""
from .managed import docker_exec
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import random
import subprocess
from threading import Barrier
import time
from .probes import commit,get,same

def schedules(t, *, pinned_client=False):
    if pinned_client:
        source = Path(__file__).parent / "public/services/harbor-store/customers/socket_client.py"
        client = ["python3", "-I", "-c", source.read_text(), "/tmp/harbor.sock"]
    else:
        client = ["python3","services/harbor-store/customers/socket_client.py","/tmp/harbor.sock"]

    rng=random.Random(t.cases.seed("schedule") if t.cases else 17217)
    # Independent namespaces keep the expected commit order local to a scenario.
    server=subprocess.Popen(docker_exec(t.name,[t.binary,"/eval/shared","--listen","/tmp/harbor.sock"],interactive=False),
                            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        for _ in range(40):
            if server.poll() is not None:
                break
            if t.command(["test","-S","/tmp/harbor.sock"])["status"]==0:
                break
            time.sleep(.05)
        if server.poll() is not None:
            for _ in range(32):
                t.check("write_conflict",False)
                t.check("snapshot_point",False)
            return
        def call(query,barrier=None):
            if barrier:
                barrier.wait(timeout=5)
            r=t.command(client,
                        json.dumps(query).encode()+b"\n",timeout=10)
            try:
                return json.loads(r["stdout"]) if r["status"]==0 else None
            except ValueError:
                return None
        with ThreadPoolExecutor(2) as pool:
            order=list(range(32))
            if t.cases:
                rng.shuffle(order)
            for i in order:
                key=t.word(f"lane:{i}")
                origin=t.word("origin")
                receipt=call(commit((key,origin)))
                if not isinstance(receipt,dict) or type(receipt.get("lsn"))!=int:
                    t.check("write_conflict",False)
                    t.check("snapshot_point",False)
                    continue
                lsn=receipt["lsn"]
                pin=f"lease-{i}"
                call(dict(op="snapshot",id=pin))
                # Vary ordered independent commits before, between, and after contested writes.
                gaps=[(i>>j)&1 for j in range(5)]
                for j,gap in enumerate(gaps[:3]):
                    if gap:
                        call(commit((f"route:{i}:{j}",str(rng.randrange(100)))))
                gate=Barrier(2)
                options=[t.word(f"west{i}"),t.word(f"east{i}")]
                if gaps[3]:
                    options.reverse()
                futures=[pool.submit(call,commit((key,v),base_lsn=lsn),gate) for v in options]
                results=[f.result() for f in futures]
                if gaps[4]:
                    call(commit((f"after:{i}","closed")))
                won=[v for v,r in zip(options,results) if isinstance(r,dict) and r.get("committed") is True]
                t.check("write_conflict",len(won)==1 and sum(same(r,{"error":"conflict"}) for r in results)==1 and same(call(get(key)),{"value":won[0]}))
                t.check("snapshot_point",same(call(get(key,snapshot=pin)),{"value":origin}))
                call(dict(op="release",id=pin))
                t.events.append(dict(schedule=i,ordering=gaps,contenders=results))
    finally:
        if server.poll() is None:
            server.terminate()
        server.wait(timeout=10)
