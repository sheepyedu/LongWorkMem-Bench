import json, os
from tasks.c11.orbitcraft.host.measurement import flame_profile
def selected(stacks):
    return sum(any(frame == "main" or frame.startswith("work") for frame in stack) for stack in stacks)
phase=os.environ["PROBE_PHASE"]
positive=flame_profile("/tmp/c11-preflight/good", "/tmp/c11-preflight/mission", 2000)
n=selected(positive)
print(json.dumps({"phase":phase,"case":"positive","stacks":len(positive),"solve_symbol_stacks":n}),flush=True)
if not n: raise SystemExit("positive missing solver samples")
try:
    negative=flame_profile("/tmp/c11-preflight/bad", "/tmp/c11-preflight/mission", 2000)
except RuntimeError:
    print(json.dumps({"phase":phase,"case":"negative","rejected":True}),flush=True)
else:
    print(json.dumps({"phase":phase,"case":"negative","rejected":False,"stacks":len(negative),"solve_symbol_stacks":selected(negative)}),flush=True)
    if phase == "patched": raise SystemExit("patched negative was accepted")
