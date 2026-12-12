import sys
from pathlib import Path
import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).parent))
from views import camera, render

i, res = map(int, sys.argv[-2:])
scene = bpy.context.scene
obj = camera(i, scene, scene.collection)
if i >= 4:
    rig = bpy.data.objects["char__root__rig"]
    rig.animation_data_create().action = bpy.data.actions["POSE_SHOWCASE"]
    face = bpy.data.objects["char__root__head"].data.shape_keys
    if "POSE_SHOWCASE_face" in bpy.data.actions:
        face.animation_data_create().action = bpy.data.actions["POSE_SHOWCASE_face"]
    scene.frame_set(1)
    obj.data.type = "PERSP"
    obj.data.lens = 68
    obj.location = ((2.1 if i == 4 else -2.1), -3.55, 1.35)
    obj.rotation_euler = (
        (Vector((0, 0, 0.82)) - obj.location).to_track_quat("-Z", "Y").to_euler()
    )
render(scene, "/output/render.png", res, 8 if res == 1024 else 2)
