"""Render animation frames from the saved mechanical study."""

import sys
import bpy

index, step = map(int, sys.argv[sys.argv.index("--") + 1 :])
sc = bpy.context.scene
sc.render.resolution_x = sc.render.resolution_y = 720
sc.cycles.samples = 6
sc.render.use_persistent_data = True
sc.cycles.use_animated_seed = False
for frame in range(1 + index, 265, step):
    if any(a < frame <= b for a, b in [(1, 11), (58, 68), (104, 116), (163, 175), (253, 264)]):
        continue
    sc.frame_set(frame)
    sc.render.filepath = f"/output/{frame:04}.png"
    bpy.ops.render.render(write_still=True)
