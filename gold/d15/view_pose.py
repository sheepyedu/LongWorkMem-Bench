"""Run in Blender on the ballroom file to preview both actions. Never saves the file."""

import bpy


def preview():
    rig = bpy.data.objects["yukino__root__rig"]
    face = bpy.data.objects["yukino__root__head"].data.shape_keys
    for owner, clip in ((rig, "POSE_CURTSY"), (face, "POSE_CURTSY • face")):
        owner.animation_data_create().action = bpy.data.actions[clip]
    scene = bpy.context.scene
    scene.frame_set(1)
    for area in getattr(bpy.context.screen, "areas", ()):
        if area.type == "VIEW_3D":
            space = area.spaces.active
            space.region_3d.view_perspective = "CAMERA"
            space.shading.type = "SOLID"
            space.shading.color_type = "MATERIAL"
            space.overlay.show_overlays = False
    print(
        "Yukino pose preview",
        scene.frame_current,
        round(face.key_blocks["smile"].value, 3),
    )


if __name__ == "__main__":
    preview()
