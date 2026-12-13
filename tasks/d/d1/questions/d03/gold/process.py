"""Studio plate comparing actual W01, W02 and W03 meshes in the W04 lighting rig."""

import math
from pathlib import Path
import sys

import bpy

source, output, width, samples = sys.argv[sys.argv.index("--") + 1 :]
scene = bpy.context.scene
bpy.data.collections["01 • Nacre"].hide_render = True
stand = bpy.data.collections["02 • Gallery"]
for original in list(stand.objects):
    if original.name == "Infinite sweep":
        continue
    for offset in (-0.675, 0.675):
        obj = original.copy()
        stand.objects.link(obj)
        obj.location.x += offset

wire = bpy.data.materials.new("Construction lines")
wire.use_nodes = True
wire.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.14, 0.07, 0.055, 1)
for n in (1, 2, 3):
    file = Path(source) / str(n) / "scene/scene.blend"
    with bpy.data.libraries.load(str(file), link=False) as (data, target):
        target.collections = ["01 • Nacre"]
    c = target.collections[0]
    scene.collection.children.link(c)
    cat = next(o for o in c.objects if o.type == "EMPTY")
    cat.location.x = (n - 2) * 0.675
    cat.rotation_euler.z = math.radians((24, 0, -18)[n - 1])
    if n == 1:
        for ob in c.objects:
            if ob.type == "MESH":
                ob.data.materials.append(wire)
                mod = ob.modifiers.new("Quad study", "WIREFRAME")
                mod.thickness = 0.00125
                mod.material_offset = 1
                mod.use_replace = False
                mod.use_even_offset = False
                mod.offset = 1
scene.camera.data.ortho_scale = 2.15
scene.camera.location.x = 0
scene.camera.location.z -= 0.033
scene.render.resolution_x = int(width)
scene.render.resolution_y = round(int(width) * 0.391)
scene.cycles.samples = int(samples)
scene.render.filepath = str(output)
bpy.ops.render.render(write_still=True)
