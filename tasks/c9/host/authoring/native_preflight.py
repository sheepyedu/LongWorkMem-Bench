"""Check native role-image identities and the actual bounded trial envelope."""

import argparse
import json

from ..cgroup import Envelope
from ..cluster import Cluster
from ..runtime_images import DEFAULTS, lock, native_runtime


def preflight(desk=DEFAULTS["desk"]):
    runtime = native_runtime()
    if runtime["cgroup"] != "2":
        raise ValueError("ArchCourt official timing requires cgroup v2 on the Docker host")
    roles = lock(desk)
    control = Envelope(Cluster())
    control.invoke("create")
    try:
        state = control.control("read")
        expected = ("200000 100000", 512 * 2**20, 0)
        if (state["cpu_max"], state["limit"], state["swap_limit"]) != expected:
            raise ValueError("Docker host did not enforce the aggregate ArchCourt limits")
    finally:
        control.invoke("remove")
    return {**runtime, "images": roles, "aggregate_limits_verified": True}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--desk", default=DEFAULTS["desk"])
    print(json.dumps(preflight(p.parse_args().desk), indent=2))
