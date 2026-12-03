from .runtime_images import image
from pathlib import Path
import json
import time
from .cluster import Cluster

SOURCE=Path(__file__).with_name("hop_meter.py")


class HopMeters:
    def __init__(self,cluster):
        self.cluster=cluster;self.labels={};self.counts={};self.receipts={}
    def __enter__(self):
        c=self.cluster
        try:
            for role in c.names:
                label=f"{c.id}-hops-{role}"
                c.docker("run","-d","--name",label,"--network","container:"+c.id+"-"+role,
                         *c.observer_cpu(),"--cap-drop","ALL","--cap-add","NET_RAW","--read-only",image("python"),"python","-u","-c",SOURCE.read_text(),*(str(port) for port in c.ports.values()))
                self.labels[role]=label
            for label in self.labels.values():
                for _ in range(20):
                    if "ready" in c.docker("logs",label).stdout:break
                    time.sleep(.05)
                else:raise RuntimeError("RPC meter failed to start")
            return self
        except BaseException:
            self.__exit__(None,None,None);raise

    def __exit__(self,*exc):
        c=self.cluster
        try:
            if self.labels:c.docker("stop","--time","3",*self.labels.values())
            if not exc[0]:
                for role,label in self.labels.items():
                    state=json.loads(c.docker("inspect","--format","{{json .State}}",label).stdout)
                    if state["ExitCode"]!=0:
                        raise RuntimeError("service hop observation failed for "+role+": "+c.docker("logs",label).stderr[-500:])
                    receipt=json.loads(c.docker("logs",label).stdout.splitlines()[-1])
                    if receipt["kernel_drops"] or type(receipt["rpc_hops"]) is not int:
                        raise RuntimeError("incomplete service hop observation for "+role)
                    self.receipts[role]=receipt
                    self.counts[role]=receipt["rpc_hops"]
        finally:
            if self.labels:c.docker("rm","-f",*self.labels.values(),check=False)


def verify_total(run):
    """Tie the reported average to intact, independently observed service counts."""
    roles = set(Cluster.names)
    receipts = run.get("hop_observations", {})
    totals = run.get("hops_by_role", {})
    if set(receipts) != roles or set(totals) != roles:
        raise ValueError("incomplete per-service RPC evidence")
    for role, rec in receipts.items():
        fields = ("rpc_hops", "received_packets", "kernel_drops", "existing_connections")
        if not isinstance(rec, dict) or any(type(rec.get(k)) is not int or rec[k] < 0 for k in fields):
            raise ValueError("invalid service packet evidence for " + role)
        if rec["kernel_drops"] or type(totals[role]) is not int or totals[role] != rec["rpc_hops"]:
            raise ValueError("RPC count differs from the captured service traffic for " + role)
        if rec["rpc_hops"] and not rec["received_packets"]:
            raise ValueError("RPC count without service traffic for " + role)
    count = run["orders"]
    if type(count) is not int or count <= 0 or run["hops_per_order"] != sum(totals.values()) / count:
        raise ValueError("RPC average differs from the measured service counts")
