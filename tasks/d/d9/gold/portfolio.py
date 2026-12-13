"""Additional Cycles prints. The signed scene and official four-sample previews stay intact."""

from pathlib import Path
from tasks.d.d9 import runtime, suite
from tasks.d.d1.blender_runtime import _run
import sys

folder = Path(sys.argv[1]).resolve()
out = folder / "prints"
out.mkdir(exist_ok=True)
for arg in sys.argv[2:] or [
    "neutral-00",
    "neutral-01",
    "neutral-02",
    "neutral-03",
    "pose-00",
    "pose-01",
]:
    script = folder / f"d17-{arg}.py"
    script.write_text(
        "label="
        + repr(arg)
        + "\n"
        + r"""
import bpy,math
from mathutils import Vector
s=bpy.context.scene
pose=label.startswith('pose')
angle=(int(label[-1])-.5 if pose else int(label[-1]))*math.radians(60 if pose else 90)
s.frame_set(24 if pose else 1)
cam=s.camera
target=Vector((0,0,.762))
cam.location=target+Vector((3*math.sin(angle),-3*math.cos(angle),.19 if pose else .165))
cam.rotation_euler=(target-cam.location).to_track_quat('-Z','Y').to_euler()
cam.data.ortho_scale=1.79
# A continuous paper sweep provides a soft contact shadow on every turn.
rows=[(-12,0),(.48,0)]+[(.48+.8*math.sin(i*math.pi/32),.8*(1-math.cos(i*math.pi/32))) for i in range(1,17)]+[(1.28,4)]
me=bpy.data.meshes.new("Sweep")
me.from_pydata([(x,y,z-.0002) for y,z in rows for x in [-6,6]],[],[(i,i+1,i+3,i+2) for i in range(0,len(rows)*2-2,2)])
for f in me.polygons:f.use_smooth=True
o=bpy.data.objects.new('Cove',me);s.collection.objects.link(o);o.rotation_euler.z=angle
m=bpy.data.materials.new('Eucalyptus');m.use_nodes=True
shader=m.node_tree.nodes.get('Principled BSDF').inputs
shader['Base Color'].default_value=(.31,.48,.46,1)
shader['Roughness'].default_value=.92
me.materials.append(m)
s.cycles.samples=64;s.cycles.use_denoising=True;s.cycles.adaptive_threshold=.018
s.cycles.max_bounces=5;s.cycles.seed=17217
s.render.image_settings.file_format='PNG';s.render.filepath='/output/'+label+'.png'
bpy.ops.render.render(write_still=True)
"""
    )
    result = _run(
        suite.IMAGE,
        folder / "work",
        script,
        scene=runtime.SCENE,
        output=out,
        timeout=600,
        prefix="d17-print",
    )
    if result["status"]:
        raise RuntimeError(result["output"][-800:])
    print(arg, flush=True)
