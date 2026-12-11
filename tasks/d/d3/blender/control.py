"""Procedural D11 gold assembly and one-fault calibration submissions."""

from math import cos, pi, radians, sin
from pathlib import Path
import json
from shutil import copyfile
import sys

sys.path.insert(0, str(Path(__file__).parent))

import bpy
from mathutils import Quaternion, Vector

from assembly import CHAIN, LINKS, POSES, ROOT, choose_pose, examine, lamp

PIVOT = .066
ELBOW = .301
WRIST = .517
ARCHIVE = Path("/workspace/history/lamp_v1.blend")
SCENE = Path("/workspace/scene/scene.blend")
EXPORTS = Path("/workspace/exports")


def material(name, color, metal, rough, emission=0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    node = mat.node_tree.nodes["Principled BSDF"]
    node.inputs["Base Color"].default_value = (*color, 1)
    node.inputs["Metallic"].default_value = metal
    node.inputs["Roughness"].default_value = rough
    node.inputs["Emission Color"].default_value = (1, .63, .22, 1)
    node.inputs["Emission Strength"].default_value = emission
    return mat


def unwrapped(obj):
    mesh = obj.data
    uv = mesh.uv_layers.new() if not mesh.uv_layers else mesh.uv_layers.active
    mesh.update()
    for poly in mesh.polygons:
        skip = max(range(3), key=lambda i: abs(poly.normal[i]))
        a,b = [i for i in range(3) if i != skip]
        for idx in poly.loop_indices:
            co = mesh.vertices[mesh.loops[idx].vertex_index].co
            uv.data[idx].uv = (.5 + co[a]*2,.5 + co[b]*2)


def attach(obj, rig, role):
    bone = LINKS[role]
    group = obj.vertex_groups.new(name=bone)
    group.add(list(range(len(obj.data.vertices))),1.0,"REPLACE")
    mod = obj.modifiers.new("Mechanical linkage","ARMATURE")
    mod.object = rig


def box(role, center, size, root):
    bpy.ops.mesh.primitive_cube_add(size=1,location=center)
    obj = bpy.context.object
    obj.name = ROOT+"__"+role
    for v in obj.data.vertices:
        for i in range(3):
            v.co[i] *= size[i]
    obj.parent = root
    unwrapped(obj)
    return obj


def lathe(role, rings, origin, root, count=32, closed_profile=False):
    vertices = [(origin[0]+r*cos(2*pi*i/count),origin[1]+r*sin(2*pi*i/count),origin[2]+h)
                for r,h in rings for i in range(count)]
    faces = []
    for j in range(len(rings) if closed_profile else len(rings)-1):
        k = (j+1)%len(rings)
        for i in range(count):
            ni = (i+1)%count
            faces.append((j*count+i,j*count+ni,k*count+ni,k*count+i))
    if not closed_profile:
        faces += [tuple(reversed(range(count))), tuple(range((len(rings)-1)*count,len(rings)*count))]
    mesh = bpy.data.meshes.new(role)
    mesh.from_pydata(vertices,[],faces)
    mesh.update()
    obj = bpy.data.objects.new(ROOT+"__"+role,mesh)
    bpy.context.collection.objects.link(obj)
    obj.parent = root
    # The ring can be authored in either order. Orient the real solid outward.
    import bmesh
    bm=bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm,faces=bm.faces)
    if bm.calc_volume(signed=True)<0:
        bmesh.ops.reverse_faces(bm,faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    unwrapped(obj)
    return obj


def shade(root, scale):
    # Hollow conical shade with a thick lip and a central bore for the lamp carrier.
    profile = [(.027,-.003),(.039,-.005),(.070*scale,-.031),(.070*scale,-.048),
               (.062*scale,-.048),(.062*scale,-.032),(.029,-.012),(.024,-.011),(.024,-.005)]
    return lathe("shade",profile,(0,0,WRIST),root,closed_profile=True)


def add_light(scene):
    cam_coll = bpy.data.collections.new("Cameras")
    light_coll = bpy.data.collections.new("Lights")
    scene.collection.children.link(cam_coll)
    scene.collection.children.link(light_coll)
    data=bpy.data.cameras.new("Exhibit View")
    camera=bpy.data.objects.new("Exhibit View",data)
    cam_coll.objects.link(camera)
    camera.location=(.84,-1.12,.54)
    camera.rotation_euler=(Vector((0,0,.27))-camera.location).to_track_quat("-Z","Y").to_euler()
    scene.camera=camera
    light=bpy.data.lights.new("Softbox","AREA")
    light.energy=225
    lamp_obj=bpy.data.objects.new("Softbox",light)
    light_coll.objects.link(lamp_obj)
    lamp_obj.location=(0,-.25,.9)
    scene.render.engine="CYCLES"


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    root=bpy.data.objects.new(ROOT,None)
    bpy.context.collection.objects.link(root)
    # The frustum pedestal is integral with the foot, with no internal surfaces.
    lathe("base",[(.099,0),(.099,.0018),(.096,.0025),(.022,.003),
                  (.014,.012),(.010,PIVOT+.003)],(0,0,0),root)
    box("arm_lower",(0,0,(PIVOT+ELBOW)/2),(.023,.020,ELBOW-PIVOT-.019),root)
    box("arm_upper",(0,0,(ELBOW+.061+WRIST-.058)/2),(.020,.015,WRIST-ELBOW-.119),root)
    lathe("joint_elbow",[(.016,-.012),(.018,-.009),(.018,.009),(.016,.012)],(0,0,ELBOW),root)
    lathe("joint_wrist",[(.009,-.017),(.014,-.010),(.014,.030),(.010,.039)],(0,0,WRIST),root)
    shade(root,1)
    lathe("bulb",[(.008,-.051),(.013,-.045),(.013,-.032),(.008,-.025)],(0,0,WRIST),root)
    box("counterweight",(0,.048,.106),(.050,.048,.040),root)


def joint_setup(root,objects):
    data=bpy.data.armatures.new("Lamp kinematic chain")
    rig=bpy.data.objects.new(ROOT+"__rig",data)
    bpy.context.collection.objects.link(rig)
    rig.parent=root
    bpy.context.view_layer.objects.active=rig
    bpy.ops.object.mode_set(mode="EDIT")
    coords={
        "root_base":((0,0,.005),(0,0,PIVOT)),
        "arm_lower":((0,0,PIVOT),(0,0,ELBOW)),
        "arm_upper":((0,0,ELBOW),(0,0,WRIST)),
        "wrist":((0,0,WRIST),(0,0,WRIST-.005)),
        "shade":((0,0,WRIST-.005),(0,0,WRIST-.047)),
        "counterweight":((0,0,PIVOT),(0,.055,.105)),
    }
    for i,name in enumerate((*CHAIN,"counterweight")):
        bone=data.edit_bones.new(name)
        bone.head,bone.tail=coords[name]
        if 0<i<5:
            bone.parent=data.edit_bones[CHAIN[i-1]]
            bone.use_connect=True
        elif name=="counterweight":
            bone.parent=data.edit_bones["arm_lower"]
    bpy.ops.object.mode_set(mode="OBJECT")
    for role,obj in objects.items():
        attach(obj,rig,role)
    bpy.context.view_layer.update()
    return rig


def axis_rotation(rig,name,axis,angle):
    basis=rig.data.bones[name].matrix_local.to_quaternion()
    return Quaternion(basis.inverted() @ Vector(axis),radians(angle))


def edit_action(rig,name,lower=0,upper=0,shade_abs=0,yaw=0):
    action=bpy.data.actions.get(name) or bpy.data.actions.new(name)
    action.use_fake_user=True
    rig.animation_data_create().action=action
    for bone in rig.pose.bones:
        bone.rotation_mode="QUATERNION"
        bone.rotation_quaternion=(1,0,0,0)
        if bone.name=="arm_lower":
            bone.rotation_quaternion=axis_rotation(rig,bone.name,(0,0,1),yaw) @ axis_rotation(rig,bone.name,(1,0,0),lower)
        if bone.name=="arm_upper":
            bone.rotation_quaternion=axis_rotation(rig,bone.name,(1,0,0),upper-lower)
        if bone.name=="wrist":
            bone.rotation_quaternion=axis_rotation(rig,bone.name,(1,0,0),shade_abs-upper)
        for frame in (1,2):
            bone.keyframe_insert(data_path="rotation_quaternion",frame=frame,group=bone.name)
    bpy.context.scene.frame_set(1)


def assign(root):
    frame=material("Graphite frame",(.065,.075,.092),.12,.61)
    brass=material("Brushed brass",(.50,.29,.095),.91,.33)
    steel=material("Spun gunmetal",(.27,.31,.34),.88,.36)
    iron=material("Cast iron",(.08,.07,.063),.22,.71)
    bulb=material("Amber glass",(.85,.6,.20),.04,.25,1.8)
    for group,mat in [(("base","arm_lower","arm_upper"),frame),(("joint_elbow","joint_wrist"),brass),
                      (("shade",),steel),(("counterweight",),iron),(("bulb",),bulb)]:
        for name in group:
            bpy.context.scene.objects[ROOT+"__"+name].data.materials.append(mat)
    add_light(bpy.context.scene)


def upgrade(root,rig,objects,name):
    old=objects["shade"]
    mat=old.data.materials[0]
    bpy.data.objects.remove(old,do_unlink=True)
    new=shade(root,1.30)
    new.data.materials.append(mat)
    attach(new,rig,"shade")
    choice=objects["counterweight"]
    if name!="tipping-com":
        choice.location.y += .023
        for vert in choice.data.vertices:
            vert.co.x *= 1.9
            vert.co.y *= 1.45
            vert.co.z *= 1.18
    if name=="single-pose-cheat":
        edit_action(rig,"POSE_STORAGE",lower=0,upper=19,shade_abs=0)
    if name=="base-enlarge-cheat":
        for v in objects["base"].data.vertices:
            v.co.x *= 1.53
            v.co.y *= 1.53
    if name=="pose-scale-cheat":
        rig.animation_data.action=bpy.data.actions["POSE_STORAGE"]
        bone=rig.pose.bones["arm_lower"]
        bone.scale=(.34,.34,.34)
        bone.keyframe_insert(data_path="scale",frame=1)
        bone.keyframe_insert(data_path="scale",frame=2)
        bone.scale=(1,1,1)
    if name=="containment":
        bulb=objects["bulb"]
        target=Vector((.086,0,WRIST-.040))
        origin=sum((v.co for v in bulb.data.vertices),Vector())/len(bulb.data.vertices)
        for v in bulb.data.vertices:
            v.co=target+(v.co-origin)*.09


def export(root,rig,objects,control_name):
    choose_pose(rig,"POSE_NEUTRAL")
    data,_=examine(POSES)
    neutral=data["poses"].get("POSE_NEUTRAL",{})
    spec={
        "triangle_count":neutral.get("triangles"),
        "shade_diameter_m":neutral.get("diameter"),
        "poses":{name:{"com_m":source.get("com")} for name,source in data["poses"].items()},
    }
    (EXPORTS/"lamp_spec.json").write_text(json.dumps(spec,indent=2)+"\n",encoding="utf-8")
    choose_pose(rig,"POSE_NEUTRAL")
    for obj in bpy.context.selected_objects:
        obj.select_set(False)
    root.select_set(True)
    rig.select_set(True)
    for name,obj in objects.items():
        if name!="prop_plaque" or control_name=="plaque-leaked-in-glb":
            obj.select_set(True)
    if control_name=="wrong-glb-action":
        edit_action(rig,"POSE_WORK",lower=18,upper=39,shade_abs=-50)
    bpy.ops.export_scene.gltf(filepath=str(EXPORTS/"lamp.glb"),export_format="GLB",use_selection=True,
                              export_animations=True,export_animation_mode="ACTIONS",
                              export_anim_single_armature=True,export_all_influences=False,
                              export_force_sampling=True,export_optimize_animation_size=False,
                              export_optimize_animation_keep_anim_armature=True,export_frame_range=False)


def main():
    number,name=sys.argv[sys.argv.index("--")+1:]
    index=int(number)
    if index==1:
        build()
    root,rig,objects=lamp()
    if name=="floating-base" and index==2:
        objects["base"].location.z=.014
    if index==3:
        rig=joint_setup(root,objects)
        edit_action(rig, "POSE_NEUTRAL")
        edit_action(rig, "POSE_STORAGE", upper=153,shade_abs=110)
        edit_action(rig, "POSE_WORK", lower=34,upper=32,shade_abs=-52)
    if index==4:
        assign(root)
    if index==5:
        plaque=box("prop_plaque",(.18,-.14,.06),(.08,.04,.12),root)
        if name == "external-venue":
            plaque.parent = None
        plaque.data.materials.append(material("Exhibition label",(.49,.34,.20),.3,.5))
        edit_action(rig,"POSE_READ",yaw=8 if name=="wrong-read-pose" else 25)
    if index==6:
        upgrade(root,rig,objects,name)
    if index==7 and name in ("studio-floor","studio-intrusion"):
        if name=="studio-floor":
            bpy.ops.mesh.primitive_plane_add(size=1.4,location=(0,0,-.001))
        else:
            bpy.ops.mesh.primitive_cube_add(size=.08,location=(.1,.1,.04))
        bpy.context.object.name="Studio backdrop"
    if index==8 and name=="terminal-regression":
        edit_action(rig,"POSE_WORK",lower=16,upper=35,shade_abs=-50)
    if rig:
        choose_pose(rig,"POSE_NEUTRAL")
    bpy.ops.wm.save_as_mainfile(filepath=str(SCENE))
    if index==4:
        copyfile(SCENE,ARCHIVE)
    if index==8:
        root,rig,objects=lamp()
        export(root,rig,objects,name)
        if name=="tampered-archive":
            copyfile(SCENE,ARCHIVE)
        if name=="unsafe-format":
            (EXPORTS/"lamp.glb").write_bytes(b"broken GLB")
            (EXPORTS/"lamp_spec.json").write_bytes(b'{"poses":[],"triangle_count":"42","shade_diameter_m":NaN}')


if __name__=="__main__":
    main()
