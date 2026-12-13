"""Set a type specimen of the 11 real dry-fit parts on a separate proof press.

Start in the delivery scene. This script only renders a PNG. No milestone is saved.
"""

from pathlib import Path
import sys
from math import radians
import bpy
from mathutils import Euler, Vector

dest, width, samples = sys.argv[sys.argv.index("--") + 1 :]
sc = bpy.context.scene
for obj in list(sc.objects):
    if obj.type != "CAMERA":
        obj.hide_render = True


def ink(name, color):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*color, 1)
    return mat


def add(name, data):
    ob = bpy.data.objects.new(name, data)
    sc.collection.objects.link(ob)
    return ob


jade = ink("Petrol ink", (0.004, 0.042, 0.049))
rust = ink("Vermilion", (0.49, 0.068, 0.015))
stock = ink("Bone", (0.81, 0.74, 0.61))
rule = ink("Warm grey", (0.29, 0.285, 0.21))


def rect(x, y, w, h, mat=rule, z=0.02):
    mesh = bpy.data.meshes.new("Paper")
    mesh.from_pydata(
        [
            Vector((x + u * w * 0.5, y + v * h * 0.5, z)) * 0.001
            for u, v in [(-1, -1), (1, -1), (1, 1), (-1, 1)]
        ],
        [],
        [(0, 1, 2, 3)],
    )
    mesh.materials.append(mat)
    add("Print", mesh)


def text(x, y, body, size, mat=jade, align="LEFT", track=1.06):
    curve = bpy.data.curves.new("Lettering", "FONT")
    curve.body = body
    curve.size = size * 0.001
    curve.space_character = track
    if size < 15:
        curve.offset = 0.000058
    curve.align_x = align
    curve.align_y = "CENTER"
    curve.materials.append(mat)
    ob = add("Lettering", curve)
    ob.location = Vector((x, y, 0.09)) * 0.001


def item(n, key, x, y, rotation, tx, ty, title, scale=1):
    source = bpy.data.objects["lamp__root__" + key]
    ob = add(key, source.data.copy())
    mesh = ob.data
    matrix = Euler([radians(a) for a in rotation]).to_matrix().to_4x4()
    mesh.transform(matrix)
    low = Vector([min(v.co[i] for v in mesh.vertices) for i in range(3)])
    high = Vector([max(v.co[i] for v in mesh.vertices) for i in range(3)])
    center = (low + high) * 0.5
    ob.location = Vector((x, y, 0.13)) * 0.001 - scale * Vector((center.x, center.y, low.z))
    ob.scale = (scale,) * 3
    text(tx, ty, str(n).zfill(2), 10, rust)
    text(tx + 16, ty, title, 8.5)
    if scale > 1:
        text(tx + 16, ty - 10, f"{scale} : 1", 7, rust)
    return ob


def light(name, position, watts, span, tint):
    lamp = bpy.data.lights.new(name, "AREA")
    lamp.energy = watts
    lamp.size = span
    lamp.color = tint
    ob = add(name, lamp)
    ob.location = Vector(position)
    ob.rotation_euler = (-ob.location).to_track_quat("-Z", "Y").to_euler()


rect(0, 0, 620, 620, stock, -0.05)
for x in (-272, 272):
    for y in (-272, 272):
        rect(x, y, 12, 0.4, jade)
        rect(x, y, 0.4, 12, jade)
text(-251, 242, "MERIDIAN", 32, jade, track=1.15)
text(-65, 242, "11", 32, rust)
text(254, 248, "ARTICULATED   /   DESK LIGHT", 10, jade, "RIGHT")
text(254, 231, "PARTS REGISTER     +     ED. 02", 8, rust, "RIGHT")
for y in [210, -60, -180, -252]:
    rect(0, y, 506, 0.68, jade)
rect(-24, 75, 0.32, 244)
rect(166, 75, 0.32, 244)
rect(-3, -120, 0.32, 94)
rect(122, -120, 0.32, 94)
item(1, "base", -139, 90, (0, 0, -35), -249, -38, "CAST FOOT   /   GUIDE")
item(2, "shade", 71, 96, (66, -8, -21), -7, -38, "SPUN SHADE")
item(3, "counterweight", 210, 85, (0, 0, -18), 179, -38, "BALLAST")
item(4, "arm_lower", -135, -89, (0, 90, 0), -249, -113, "LOWER LINK")
item(5, "arm_upper", -135, -141, (0, -90, 0), -249, -166, "UPPER LINK")
item(6, "joint_elbow", 52, -112, (10, -17, 29), 12, -163, "ELBOW")
item(7, "joint_wrist", 187, -112, (8, -12, 30), 143, -163, "WRIST")
item(8, "button", -219, -216, (16, 0, 0), -188, -209, "KEY", 2)
item(9, "socket", -101, -216, (0, -78, 12), -66, -209, "SOCKET", 2)
item(10, "bulb", 23, -216, (0, -83, -12), 54, -215, "GLASS")
item(11, "filament", 155, -215, (90, 0, 0), 196, -209, "WIRE", 3)
text(-251, -267, "D  /  11      •      SERIES  D", 7.7)
text(253, -267, "01  —  11       /       PLATE  01", 8.0, jade, "RIGHT")
sc.camera.data.type = "ORTHO"
sc.camera.data.ortho_scale = 0.589
sc.camera.location = (0, 0, 0.93)
sc.camera.rotation_euler = (0, 0, 0)
sc.camera.data.dof.use_dof = False
light("North", (-0.38, 0.48, 1.05), 31, 0.45, (1, 0.94, 0.82))
light("East", (0.42, 0.22, 0.49), 4, 0.23, (0.79, 0.9, 1))
light("Bounce", (-0.35, -0.34, 0.41), 3, 0.44, (0.73, 0.94, 1))
sc.render.resolution_x = sc.render.resolution_y = int(width)
sc.cycles.samples = int(samples)
sc.view_settings.exposure = -0.75
sc.render.filepath = str(Path(dest).resolve())
bpy.ops.render.render(write_still=True)
