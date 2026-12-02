"""Restore a regional WAL larger than the appliance memory limit, then boot the legacy reader."""
import random
import base64

from .probes import get,same
from .scenario import frame


def exercise(t,image,*,linux=False):
    suffix=t.area/"regional.tail"
    order=t.root/"snapshots/10/input/recovery/order.json"
    from .probes import read_json
    base=read_json(order)["alternate"]["base_lsn"]
    random_bytes=random.Random(t.cases.seed("regional-recovery") if t.cases else 76132)
    records=1280
    with suffix.open("wb") as stream:
        for i in range(1,records+1):
            value=base64.b64encode(random_bytes.randbytes(49152)).decode()
            writes=[dict(key=f"bulk:{i%16:02}",value=value),dict(key="fleet:boundary",value=str(i))]
            stream.write(frame(base+i,writes))
        stream.write(frame(base+records+1,[dict(key="fleet:boundary",value="torn")])[:13])
    target=records-(random_bytes.randrange(64,192) if t.cases else 117)
    with t.peer(t.root/"snapshots/10",memory="64m",build=True) as bounded:
        name=bounded.name
        bounded.stage("regional.tail")
        result=bounded.command([t.binary,"recover","/workspace/input/recovery/s4-base","/eval/regional.tail",
                                str(base+target),"/eval/regional-restore"],timeout=180)
        if linux:
            from .linux_timing import memory
            peak,events=memory(name)
        else:
            events=bounded.command(["cat","/sys/fs/cgroup/memory.events"])["stdout"]
            peak=bounded.command(["cat","/sys/fs/cgroup/memory.peak"])["stdout"]
        exported = bounded.output("regional-restore") if result["status"] == 0 and t.cases else None
    old = t.inspect_legacy("regional-restore", get("fleet:boundary"), get("berth:C"),
                           source=exported) if result["status"] == 0 else []
    passed=result["status"]==0 and same(old,[dict(value=str(target)),dict(value="ready")])
    t.events.append(dict(regional_recovery=dict(bytes=suffix.stat().st_size,target=base+target,
                    exit=result["status"],peak=peak,memory_events=events,passed=passed)))
    t.check("unseen_history",passed)
