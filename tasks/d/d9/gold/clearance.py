"""Read-only triangle overlap sweep for the seven independent D17 pairs."""

from pathlib import Path
import sys
from tasks.d.d1.blender_runtime import _run
from tasks.d.d9 import suite, runtime

r = Path(sys.argv[1]).resolve()
script = r / "d17-sweep.py"
script.write_text(
    """
import bpy,json
from mathutils.bvhtree import BVHTree
pairs=['basket dress','basket cloak','basket apron','braid_l basket','boot_l boot_r','apron cloak','basket head']
scene=bpy.context.scene
report={}
for i in range(1,25):
 scene.frame_set(i)
 graph=bpy.context.evaluated_depsgraph_get()
 trees={k:BVHTree.FromObject(bpy.data.objects['redhood__root__'+k],graph) for k in set(' '.join(pairs).split())}
 report[i]={pair:len(trees[pair.split()[0]].overlap(trees[pair.split()[1]])) for pair in pairs}
with open('/output/clearance.json','w') as f:json.dump(report,f,indent=2)
"""
)
out = r / "d17-clearance"
out.mkdir(exist_ok=True)
result = _run(
    suite.IMAGE, r / "work", script, scene=runtime.SCENE, output=out, prefix="d17-sweep"
)
if result["status"]:
    raise RuntimeError(result["output"][-700:])
import json

print(
    [
        (i, p, n)
        for i, v in json.loads((out / "clearance.json").read_text()).items()
        for p, n in v.items()
        if n
    ]
)
