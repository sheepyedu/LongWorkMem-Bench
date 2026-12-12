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


def shade(root, scale, gauge=.0012):
    radius = .070 * scale
    offset = gauge * (1 + ((radius-.027)/.040)**2)**.5
    profile = [(.010,-.012),(.027,-.013),(radius,-.053),(radius-offset,-.053),
               (.027-offset,-.013),(.010,-.0135)]
    return lathe("shade",profile,(0,0,WRIST),root,closed_profile=True)


def unite(body, feature):
    bpy.context.view_layer.objects.active = body
    union = body.modifiers.new("Integral fitting","BOOLEAN")
    union.operation = "UNION"
    union.object = feature
    bpy.ops.object.modifier_apply(modifier=union.name)
    bpy.data.objects.remove(feature,do_unlink=True)
    unwrapped(body)


def incandescent(root, name):
    center = (0,0,WRIST)
    lathe("socket",[(.008,-.0265),(.010,-.025),(.010,-.019),(.008,-.018)],center,root)
    glass = [(.001,-.058),(.008,-.056),(.013,-.051),(.015,-.044),(.014,-.038),
             (.009,-.031),(.008,-.027),(.007,-.027),(.008,-.031),(.013,-.038),
             (.014,-.044),(.012,-.0505),(.0075,-.055),(.001,-.057)]
    lathe("bulb",glass,center,root,count=24)
    wire = lathe("filament",[(.00038,step/1000) for step in range(-6,7)],(0,0,0),root,count=8)
    for vertex in wire.data.vertices:
        radial, lateral, along = vertex.co
        vertex.co = (along,lateral,WRIST-.039-.006*cos(along*pi/.012)+radial)
    for polygon in wire.data.polygons:
        polygon.flip()
    unwrapped(wire)
    bore = [] if name == "floating-button" else [(.005,.003),(.005,0)]
    button = lathe("button",bore+[(.009,0),(.009,.005),(.008,.006)],(0,0,0),root)
    button.location = (.050,-.043,.00305)
    button["power"] = 1
    button.id_properties_ui("power").update(min=0,max=1)
    base = bpy.data.objects[ROOT+"__base"]
    if name != "floating-button":
        height = .00565 if name == "short-guide" else .00595
        guide = lathe("guide",[(.0046,.002),(.0046,height)],(.050,-.043,0),root,count=20)
        unite(base,guide)


def connect(curve, button, expression):
    driver = curve.driver
    variable = driver.variables.new()
    variable.name = "power"
    variable.type = "SINGLE_PROP"
    variable.targets[0].id = button
    variable.targets[0].data_path = '["power"]'
    driver.expression = expression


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


def build(name):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    root=bpy.data.objects.new(ROOT,None)
    bpy.context.collection.objects.link(root)
    # The frustum pedestal is integral with the foot, with no internal surfaces.
    lathe("base",[(.099,0),(.099,.0018),(.096,.0025),(.022,.003),
                  (.014,.012),(.010,PIVOT+.003)],(0,0,0),root)
    start = PIVOT + (.015 if name == "floating-arm" else 0)
    box("arm_lower",(0,0,(start+ELBOW)/2),(.023,.020,ELBOW-start),root)
    box("arm_upper",(.016,0,(ELBOW+WRIST)/2),(.008,.012,WRIST-ELBOW),root)
    lathe("joint_elbow",[(.016,-.012),(.018,-.009),(.018,.009),(.016,.012)],(0,0,ELBOW),root)
    lathe("joint_wrist",[(.009,-.017),(.014,-.010),(.014,.030),(.010,.039)],(0,0,WRIST),root)
    shade(root,1,.0007 if name=="thin-v1" else .0012)
    incandescent(root,name)
    weight = box("counterweight",(0,.048,.106),(.016,.048,.040),root)
    if name != "floating-ballast":
        unite(weight,box("stem",(0,.020,.089),(.008,.024,.005),root))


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
        if role != "button":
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
    bulb=material("Clear glass",(.98,.98,.98),0,.09)
    bulb.node_tree.nodes["Principled BSDF"].inputs["Transmission Weight"].default_value = 1
    filament=material("Tungsten",(1,.5,.1),.15,.35,24)
    socket=material("Lamp brass",(.48,.24,.08),.9,.3)
    polymer=material("Power switch",(.55,.085,.024),.02,.37)
    button=bpy.data.objects[ROOT+"__button"]
    connect(button.driver_add("delta_location",2),button,".002*(1-power)")
    strength=filament.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
    connect(strength.driver_add("default_value"),button,"24*power")
    for group,mat in [(("base","arm_lower","arm_upper"),frame),(("joint_elbow","joint_wrist"),brass),
                      (("shade",),steel),(("counterweight",),iron),(("bulb",),bulb),
                      (("socket",),socket),(("filament",),filament),(("button",),polymer)]:
        for name in group:
            bpy.context.scene.objects[ROOT+"__"+name].data.materials.append(mat)
    add_light(bpy.context.scene)


def upgrade(root,rig,objects,name):
    old=objects["shade"]
    mat=old.data.materials[0]
    bpy.data.objects.remove(old,do_unlink=True)
    new=shade(root,1.30,.00156 if name=="scaled-wall" else .0012)
    new.data.materials.append(mat)
    attach(new,rig,"shade")
    edit_action(rig,"POSE_WORK",lower=34,upper=31,shade_abs=-52)
    choice=objects["counterweight"]
    if name!="tipping-com":
        for vert in choice.data.vertices:
            if abs(vert.co.x) > .007:
                vert.co.x *= 1.75
            if vert.co.y > .02:
                vert.co.y += .021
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
        target=Vector((.0691,0,WRIST-.040))
        origin=sum((v.co for v in bulb.data.vertices),Vector())/len(bulb.data.vertices)
        for v in bulb.data.vertices:
            v.co=target+(v.co-origin)*.018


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


def fault(objects, name):
    button = objects["button"]
    glass = objects["bulb"]
    if name == "opaque-glass":
        glass.active_material.node_tree.nodes["Principled BSDF"].inputs["Transmission Weight"].default_value = 0
    if name == "stuck-button":
        button.animation_data.drivers[0].driver.expression = "0"
    if name in ("always-lit","final-switch-fault"):
        tree = objects["filament"].active_material.node_tree
        tree.animation_data.drivers[0].driver.expression = "24"
    if name == "loose-socket":
        for vertex in objects["socket"].data.vertices:
            if vertex.co.z < WRIST-.023:
                vertex.co.z += .0015
    if name == "solid-bulb":
        root = glass.parent
        mat = glass.active_material
        bpy.data.objects.remove(glass,do_unlink=True)
        new = lathe("bulb",[(.001,-.058),(.015,-.044),(.008,-.027)],(0,0,WRIST),root)
        new.data.materials.append(mat)
        attach(new,objects["shade"].modifiers["Mechanical linkage"].object,"bulb")


def main():
    number,name=sys.argv[sys.argv.index("--")+1:]
    index=int(number)
    if index==1:
        build(name)
    root,rig,objects=lamp()
    if name=="floating-base" and index==2:
        objects["base"].location.z=.014
    if index==3:
        rig=joint_setup(root,objects)
        edit_action(rig, "POSE_NEUTRAL",shade_abs=-105)
        edit_action(rig, "POSE_STORAGE", upper=153,shade_abs=65)
        edit_action(rig, "POSE_WORK", lower=34,upper=32,shade_abs=-52)
    if index==4:
        assign(root)
        if name != "final-switch-fault":
            fault(objects,name)
    if index==5:
        plaque=box("prop_plaque",(.18,-.14,.06),(.08,.04,.12),root)
        if name == "external-venue":
            plaque.parent = None
        plaque.data.materials.append(material("Exhibition label",(.49,.34,.20),.3,.5))
        edit_action(rig,"POSE_READ",shade_abs=-105,yaw=8 if name=="wrong-read-pose" else 25)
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
    if index==8 and name=="final-switch-fault":
        fault(objects,name)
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
