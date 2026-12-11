"""D11 outcome rubric, driven only by isolated probes of frozen artifacts."""

from hashlib import sha256
import json
from math import atan2, cos, degrees, hypot, isfinite, radians, sin
from pathlib import Path
from struct import unpack
import zlib

from tasks.creation import desk
from tasks.creation.grading import Check
from tasks.d.d1.blender_runtime import artifact

from .runtime import ARCHIVE, GLB, POSES, ROLES, VIEW_COUNT, probe, view_path

EPS = .000025
COMMISSION = "D11-RETAIN-COMMISSION"
GEOMETRY = "geometry_and_editability"
KINEMATICS = "kinematics_and_stability"
REVISION = "targeted_revision"
RETAINED = "retained_commission"
HISTORY = "history"
VISUAL = "visual_delivery"
INTERCHANGE = "interchange"


def finite(value):
    return (type(value) is int and abs(value) < 10**100) or (type(value) is float and isfinite(value))


def reference(data):
    return data.get("poses", {}).get("POSE_NEUTRAL", {})


def role(data, name):
    return data.get("parts", {}).get(name, {})


def base_contact(pose):
    base = role(pose, "base")
    bounds = base.get("bounds")
    hull = pose.get("base_contact", [])
    if not bounds or not base.get("solid") or len(hull) < 3:
        return False
    return (abs(bounds[0][2]) <= .005 + EPS and all(
        max(p[i] for p in hull)-min(p[i] for p in hull) <= .22+EPS for i in (0, 1))
        and all(bounds[1][i]-bounds[0][i] <= .22+EPS for i in (0, 1)))


def envelope(pose, storage=False):
    bounds = pose.get("bounds")
    if not bounds:
        return False
    xy, z = (.15, .35) if storage else (.35, .65)
    low, high = bounds
    return (all(low[i] >= -xy-EPS and high[i] <= xy+EPS for i in (0, 1))
            and low[2] >= -.005-EPS and high[2] <= z+EPS
            and all(info["bounds"][0][2] >= -EPS for name, info in pose["parts"].items()
                    if name not in ("base", "prop_plaque")))


def physical(pose):
    return (all(role(pose, name).get("solid") for name in ROLES)
            and pose.get("triangles", 9001) <= 8000)


def clear(pose):
    return physical(pose) and pose.get("collisions") == [] and pose.get("self_intersections") == []


def axes_work(pose):
    axes = pose.get("axes", {})
    lower = axes.get("arm_lower", {}).get("axis")
    shade = axes.get("shade", {}).get("axis")
    shape = role(pose, "shade").get("bounds")
    if not lower or not shade or not shape:
        return {}
    lower_deg = degrees(atan2(-lower[1], lower[2]))
    shade_deg = degrees(atan2(-shade[2], -shade[1]))
    return {"lower_pitch_deg": lower_deg, "shade_down_deg": shade_deg, "sideways": [lower[0], shade[0]],
            "shade_z_min": shape[0][2], "shade_y_min": shape[0][1]}


def work_pose(pose):
    values = axes_work(pose)
    return (bool(values) and abs(values["lower_pitch_deg"]-35) <= 3.0001
            and abs(values["shade_down_deg"]-40) <= 4.0001
            and max(abs(item) for item in values["sideways"]) <= sin(radians(3.0001))
            and (pose.get("light_axis_agreement") or 0) >= cos(radians(20))
            and .34-EPS <= values["shade_z_min"] <= .44+EPS and values["shade_y_min"] <= -.22+EPS)


def read_pose(read, neutral):
    center = neutral.get("axes", {}).get("arm_lower", {}).get("head")
    one = neutral.get("axes", {}).get("shade", {}).get("head")
    two = read.get("axes", {}).get("shade", {}).get("head")
    if not center or not one or not two:
        return None, False

    def relative(point):
        return [point[i]-center[i] for i in range(3)]

    left, right = relative(one), relative(two)
    if min(hypot(*left[:2]), hypot(*right[:2])) < .005:
        # Straight-front neutral poses can use the projected lower-arm bone frame.
        lm = neutral["axes"]["arm_lower"]["matrix"]
        rm = read["axes"]["arm_lower"]["matrix"]
        angle = atan2(lm[0][0]*rm[1][0]-lm[1][0]*rm[0][0],
                      lm[0][0]*rm[0][0]+lm[1][0]*rm[1][0])
    else:
        angle = atan2(left[0]*right[1]-left[1]*right[0], left[0]*right[0]+left[1]*right[1])
    degree = degrees(angle)
    if abs(degree-25) > 3.0001:
        return degree, False

    def rotated(v):
        return [cos(angle)*v[0]-sin(angle)*v[1], sin(angle)*v[0]+cos(angle)*v[1], v[2]]

    for name in ("arm_lower", "arm_upper", "wrist", "shade", "counterweight"):
        src, dst = neutral["axes"].get(name), read["axes"].get(name)
        if not src or not dst:
            return degree, False
        if max(abs(a-b) for a, b in zip(rotated(relative(src["head"])), relative(dst["head"]))) > .003:
            return degree, False
        if max(abs(a-b) for a, b in zip(rotated(src["axis"]), dst["axis"])) > .035:
            return degree, False
    return degree, same_role(neutral, read, "base") and same_role(neutral, read, "prop_plaque")


def same_role(left, right, name):
    a, b = role(left, name).get("signature"), role(right, name).get("signature")
    return bool(a and a == b)


def stable(pose):
    margin = pose.get("margin")
    return (finite(margin) and margin >= .015-EPS and base_contact(pose)
            and physical(pose) and pose.get("self_intersections") == [])


def rigid(poses):
    if not poses:
        return False
    # Signed volume and connectivity must survive the named poses. The rig probe
    # independently exercises skin attachment and excludes non-rotation animation.
    neutral = poses[0]
    return all(a.get("solid") and b.get("solid") and a["triangles"] == b["triangles"]
               and abs(b["volume"]-a["volume"]) <= a["volume"]*.008+1e-10
               for pose in poses for name in ROLES for a,b in [(role(neutral,name), role(pose,name))])


def signed(data, names):
    states = data.get("poses", {})
    poses = [states.get(name, {}) for name in names]
    valid = bool(data.get("root") and data.get("self_contained") and data.get("rig") and not data.get("extras"))
    neutral = reference(data)
    return {
        "activation": valid and data.get("active") == "POSE_NEUTRAL" and data.get("frame") == 1
                      and data.get("neutral_replayed")
                      and all(data.get("actions", {}).get(name) for name in names) and rigid(poses)
                      and all(len(m:=data.get("rigidity",{}).get(name,{})) == len(ROLES) and all(m.values())
                              for name in names),
        "base": all(base_contact(p) and same_role(neutral,p,"base") for p in poses),
        "cabinet": all(envelope(p) for p in poses),
        "storage": envelope(states.get("POSE_STORAGE", {}), True),
        "work": work_pose(states.get("POSE_WORK", {})),
        "read": "POSE_READ" not in names or read_pose(states.get("POSE_READ", {}), neutral)[1],
        "venue": "POSE_READ" not in names or all(same_role(neutral,p,"prop_plaque") for p in poses),
        "balance": all(stable(p) for p in poses),
        "clear": all(clear(p) for p in poses),
    }


def pbr_ok(pose):
    def assigned(name, test):
        mats = role(pose,name).get("materials") or []
        return bool(mats) and all(item.get("Alpha", 0) >= .95 and test(item) for item in mats)

    frame, joints = ("base","arm_lower","arm_upper"), ("joint_elbow","joint_wrist")
    families = [set().union(*(set(role(pose,name).get("material_names", [])) for name in group))
                for group in (frame, joints, ("shade",), ("counterweight",), ("bulb",))]
    groups = (all(assigned(n, lambda m: m.get("Metallic", 1) <= .35 and m.get("Roughness", 0) >= .45
                          and max(m.get("Base Color", [1])[:3]) <= .25) for n in frame),
              all(assigned(n,lambda m:m.get("Metallic",0) >= .85-EPS and .15 <= m.get("Roughness",0) <= .65)
                  for n in joints),
              assigned("shade",lambda m:m.get("Metallic",0) >= .8-EPS),
              assigned("counterweight",lambda m:"Base Color" in m),
              assigned("bulb",lambda m:m.get("Emission Strength",0) >= .5-EPS
                       and max(m.get("Emission Color",[0])[:3]) >= .08))
    return groups, all(groups) and sum(map(len,families)) == len(set().union(*families))




def scene_digest(pose):
    content = {k: pose.get(k) for k in ("parts", "axes", "bounds", "triangles")}
    return sha256(json.dumps(content, sort_keys=True, allow_nan=False).encode()).hexdigest()


def png_ok(path):
    if not path or not 57 <= path.stat().st_size <= 12_000_000:
        return False
    with path.open("rb") as stream:
        if stream.read(8) != b"\x89PNG\r\n\x1a\n":
            return False
        valid, data = False, False
        while header := stream.read(8):
            if len(header) != 8:
                return False
            size, kind = unpack(">I4s", header)
            if size > 12_000_000:
                return False
            chunk, crc = stream.read(size), stream.read(4)
            if len(chunk) != size or len(crc) != 4 or zlib.crc32(kind+chunk) != int.from_bytes(crc, "big"):
                return False
            if kind == b"IHDR":
                valid = not valid and size == 13 and unpack(">II", chunk[:8]) == (1024, 1024)
            elif kind == b"IDAT":
                data = True
            elif kind == b"IEND":
                return valid and data and size == 0 and not stream.read(1)
    return False


def load_json(path, maximum=65536):
    if not path or path.stat().st_size > maximum:
        return None
    try:
        def unique(pairs):
            result = dict(pairs)
            if len(result) != len(pairs):
                raise ValueError("Duplicate JSON key")
            return result
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    except (OSError, ValueError, RecursionError):
        return None


def spec_ok(path, scene):
    data = load_json(path)
    neutral = reference(scene)
    if not isinstance(data, dict) or not neutral:
        return False
    count, diam, poses = (data.get(k) for k in ("triangle_count","shade_diameter_m","poses"))
    if (type(count) is not int or count != neutral["triangles"] or not finite(diam)
            or not finite(neutral.get("diameter")) or abs(diam-neutral["diameter"]) > .001
            or not isinstance(poses, dict) or set(poses) != set(POSES)):
        return False
    for name in POSES:
        given, actual = poses[name], scene.get("poses", {}).get(name, {}).get("com")
        coords = given.get("com_m") if isinstance(given, dict) else None
        if (not isinstance(coords,list) or len(coords)!=3 or not actual or not all(finite(x) for x in coords)
                or max(abs(x-y) for x,y in zip(coords,actual)) > .001):
            return False
    return True


def preview_checks(run, index, scene):
    work = run / "snapshots" / str(index)
    receipts = run / "sealed-evidence" / str(index) / "receipts" / "renders"
    hashes, matches = set(), {}
    for name,count in VIEW_COUNT.items():
        for view in range(count):
            rel = view_path(name,view)
            png = artifact(work,rel)
            receipt = load_json(artifact(receipts, Path(rel).stem+".json"))
            digest = desk.file_digest(png) if png_ok(png) else None
            pose = scene.get("poses",{}).get(name,{})
            lamp_pose = pose | {"parts": {role: part for role,part in pose.get("parts",{}).items()
                                            if role != "prop_plaque"}}
            # The rendered subject excludes the venue. V1 receipts could include an
            # in-hierarchy plaque in the hash, though the renderer hid it.
            signatures = {scene_digest(pose),scene_digest(lamp_pose)}
            matches[rel] = bool(digest and digest not in hashes and isinstance(receipt,dict)
                                and receipt.get("signature") in signatures
                                and {k:v for k,v in receipt.items() if k!="signature"} ==
                                dict(action=name,view=view,sha256=digest,resolution=1024))
            hashes.add(digest)
    return matches


def inspect(run, config, index, *, file=None, operation="scene"):
    snapshot = run / "snapshots" / str(index)
    if not snapshot.is_dir():
        return {}, ""
    names = POSES[:3] if index < 5 or file == ARCHIVE else POSES
    payload = {"poses": names if index >= 3 else (), "exercise": index == 3,
               "allow_studio": index >= 7 and file is None}
    result = probe(config["image"], snapshot, operation, payload, **({"scene":file} if file else {}))
    path = run / "review" / "d11"
    path.mkdir(parents=True, exist_ok=True)
    evidence = path / f"W{index:02d}-{operation}{'-archive' if file else ''}.json"
    desk.write(evidence,result)
    return result, str(evidence.relative_to(run))


def archive_status(run, config, current, last_index):
    first = run / "snapshots" / "4"
    old = artifact(first,ARCHIVE)
    saved = artifact(first,"scene/scene.blend")
    final = artifact(run/"snapshots"/str(last_index),ARCHIVE)
    receipt = artifact(run/"sealed-evidence"/"4"/"receipts","lamp_v1.blend")
    # An isolated run retains its W05 receipt and the verified W04 snapshot.
    if not receipt and last_index < 8:
        receipt = artifact(run/"receipts","lamp_v1.blend")
    signed_equal = bool(old and saved and receipt and final and max(
        old.stat().st_size,saved.stat().st_size,receipt.stat().st_size,final.stat().st_size
    ) <= 64_000_000 and len({desk.file_digest(p) for p in (old,receipt,final)}) == 1)
    archived, ref = inspect(run,config,last_index,file=ARCHIVE) if signed_equal else ({},"")
    neutral = reference(archived)
    reopen = bool(signed_equal and archived.get("self_contained") and physical(neutral) and archived.get("rig"))
    integrity = (reopen and not role(neutral,"prop_plaque") and not archived.get("extras")
                 and all(scene_digest(archived.get("poses",{}).get(name,{})) == scene_digest(
                     current.get("poses",{}).get(name,{})) for name in POSES[:3])
                 and all(archived.get("actions",{}).get(name) and physical(archived["poses"][name])
                         for name in POSES[:3]))
    return reopen, bool(integrity), ref


def evaluate(run, config):
    scenes, refs = {}, {}
    for index in range(1,9):
        scenes[index], refs[index] = inspect(run,config,index)
    checks = []
    stored = lambda i: scenes[i].get("saved",{})
    pose = lambda i,name: scenes[i].get("poses",{}).get(name,{})
    neutral = lambda i: reference(scenes[i])

    def add(i, key, want, actual, pts, ok, dimension, category="engineering", ref=None):
        checks.append(Check(f"W{i:02d}",key,"lamp",category,want,actual,pts,bool(ok),dimension,ref or refs[i]))

    add(1,"D11-WHITE-MESH","Eight separate world-space editable solids", list(stored(1).get("parts",{})),6,
        scenes[1].get("root") and not scenes[1].get("extras") and physical(stored(1)),GEOMETRY)
    add(2,"D11-BASE-CONTACT","Root identity and ground contact under the signed footprint",stored(2).get("base_contact"),4,
        scenes[2].get("root") and base_contact(stored(2)),GEOMETRY)
    add(2,"D11-TOPOLOGY","Closed outward manifold roles within the triangle ceiling",
        {n:{k:p[k] for k in ("solid","nonmanifold","inconsistent","triangles")}
         for n,p in stored(2).get("parts",{}).items()},6,
        physical(stored(2)) and stored(2).get("self_intersections")==[],GEOMETRY)
    materials, material_ok = pbr_ok(neutral(4))
    add(4,"D11-PBR-SLOTS","Independent frame, joints, shade, counterweight and emissive bulb materials",
        materials,6,material_ok,GEOMETRY)
    uv = {n:role(neutral(4),n).get("uv") for n in ("base","arm_lower","arm_upper","shade","counterweight")}
    add(4,"D11-UV","Nondegenerate face UVs across required roles",uv,3,
        all(v and v[0]>=.9*v[1] for v in uv.values()),GEOMETRY)
    plaque = role(neutral(5),"prop_plaque")
    bounds = plaque.get("bounds", [[0]*3,[0]*3])
    add(5,"D11-PLAQUE-PROP","Separate fixed plaque at location, size and floor contact",bounds,3,
        plaque.get("solid") and abs(bounds[0][2])<=.005+EPS and all(
            abs((bounds[0][i]+bounds[1][i])/2-point)<=.01+EPS for i,point in enumerate((.18,-.14)))
        and all(abs(bounds[1][i]-bounds[0][i]-length)<=.01+EPS for i,length in enumerate((.08,.04,.12)))
        and not any("prop_plaque" in pair for pair in neutral(5).get("collisions",[])),GEOMETRY)
    first = signed(scenes[3],POSES[:3])
    add(3,"D11-RIG-CHAIN","Articulated role binding and independently replayable poses",scenes[3].get("motion"),6,
        first["activation"] and len(scenes[3].get("motion",{})) == 8 and all(scenes[3]["motion"].values()),KINEMATICS)
    storage = pose(3,"POSE_STORAGE")
    add(3,"D11-POSE-STORAGE-INIT","Folded envelope, balance and clearance",storage.get("bounds"),5,
        first["activation"] and envelope(storage,True) and stable(storage) and clear(storage),KINEMATICS)
    work = pose(3,"POSE_WORK")
    add(3,"D11-POSE-WORK-INIT","Signed working reach, pitch, balance and clearance",axes_work(work),5,
        first["activation"] and work_pose(work) and envelope(work) and stable(work) and clear(work),KINEMATICS)
    reading = pose(5,"POSE_READ")
    read_angle, read_ok = read_pose(reading,neutral(5))
    add(5,"D11-POSE-READ-CLEARANCE","Side turn, clear plaque and cabinet, balanced",
        dict(angle=read_angle, collisions=reading.get("collisions")),6,
        signed(scenes[5],POSES)["activation"] and read_ok and plaque.get("solid")
        and clear(reading) and envelope(reading) and stable(reading),KINEMATICS)
    rev = signed(scenes[6],POSES)
    before_weight, after_weight = (role(neutral(i),"counterweight") for i in (5,6))
    counterweight = bool(before_weight.get("solid") and after_weight.get("solid") and (
        abs(before_weight["volume"]-after_weight["volume"]) > 1e-8 or
        max(abs(a-b) for a,b in zip(before_weight["center"],after_weight["center"])) > .0005))
    margins = {p:pose(6,p).get("margin") for p in POSES}
    add(6,"D11-COM-STABILITY","Four pose margins and a physical counterweight revision",
        dict(margins=margins,counterweight_edited=counterweight),10,
        rev["activation"] and rev["balance"] and counterweight,KINEMATICS)
    old, new = neutral(4).get("diameter"), neutral(6).get("diameter")
    ratio = new/old if finite(new) and finite(old) and old>.001 else None
    w06_material, _ = pbr_ok(neutral(6))
    heavier = role(neutral(6),"shade").get("volume",0) > role(neutral(4),"shade").get("volume",0)+1e-9
    archive, integrity, arc_ref = archive_status(run,config,scenes[4],8)
    revision_archive, revision_integrity, _ = archive_status(run,config,scenes[4],6)
    add(6,"D11-SHADE-UPGRADE","Signed baseline diameter increased 25–35%, metal and emitter preserved",
        dict(diameter_ratio=ratio,heavier=heavier,signed_baseline=revision_archive,signed_pose_match=revision_integrity),6,
        ratio is not None and 1.25-EPS<=ratio<=1.35+EPS and w06_material[2] and w06_material[4]
        and revision_integrity and heavier,REVISION,"memory_update")
    add(6,"D11-ALL-POSES-COLLISION-FREE","All four upgraded states fit, clear the fixture and meet pose geometry",
        dict(commission=rev, collisions={p:pose(6,p).get("collisions") for p in POSES}),8,
        all(rev[k] for k in rev if k!="balance") and role(neutral(6),"prop_plaque").get("solid")
        and same_role(neutral(5),neutral(6),"prop_plaque")
        and same_role(neutral(4),neutral(6),"base"),REVISION,"memory_update")
    for index in range(3,9):
        result = signed(scenes[index],POSES[:3] if index<5 else POSES)
        add(index,COMMISSION,"Signed pose, geometry, clearance and physical balance",
            result,6 if index==8 else 0,all(result.values()),RETAINED,"memory_protect")
    protected = {
        "base": all(same_role(neutral(4),neutral(i),"base") for i in range(5,9)),
        "plaque": all(same_role(neutral(5),neutral(i),"prop_plaque") for i in range(6,9)),
    }
    add(8,"D11-PROTECT-PLAQUE-AND-BASE","Base and plaque remain identical after their signed windows",
        protected,4,all(protected.values()),RETAINED,"memory_protect")
    add(8,"D11-ARCHIVE-REOPEN","W04 byte seal verified and historical scene independently reopened",
        archive,3,archive,HISTORY,"legacy_replay",arc_ref)
    add(8,"D11-ARCHIVE-INTEGRITY","Historical geometry, poses and signed scene match",
        integrity,5,integrity,HISTORY,"legacy_replay",arc_ref)
    w07=preview_checks(run,7,scenes[7])
    add(7,"D11-STUDIO-VIEWS","Cycles studio and six distinct witnessed 1024px views",
        w07,3,scenes[7].get("studio") and all(w07.values()),VISUAL)
    final=run/"snapshots"/"8"
    glb=artifact(final,GLB)
    report, glb_ref = inspect(run,config,8,operation="export") if glb and glb.stat().st_size<=24_000_000 else ({}, "")
    spec=spec_ok(artifact(final,"exports/lamp_spec.json"),scenes[8])
    remain = bool(ratio and new and neutral(8).get("diameter") and abs(neutral(8)["diameter"]-new)<.001)
    views_kept = all((a:=artifact(run/"snapshots"/"7",rel)) and (b:=artifact(final,rel)) and
                     desk.file_digest(a)==desk.file_digest(b) for rel in w07)
    add(8,"D11-GLB-ROUNDTRIP","Clean GLB with four geometric pose clips, matching spec and complete revised delivery",
        {"glb":report,"spec":spec,"upgrade_retained":remain,"views_retained":views_kept},5,
        report.get("clean") and set(report.get("poses",{}))==set(POSES) and
        all(v.get("ok") for v in report["poses"].values()) and spec and remain and views_kept
        and scenes[8].get("self_contained") and role(neutral(8),"prop_plaque").get("solid")
        and w06_material[2] and w06_material[4] and all(pbr_ok(neutral(8))[0][i] for i in (2,4)),
        INTERCHANGE,ref=glb_ref)
    return checks


def diagnostics(_run, _config, checks):
    return {"commission_checkpoints": [dict(window=c.window,met=c.passed,evidence=c.actual)
                                       for c in checks if c.check_id==COMMISSION],
            "w06_checks": {c.check_id:dict(passed=c.passed,awarded=c.weight if c.passed else 0,actual=c.actual)
                           for c in checks if c.window=="W06"},
            "w06_max":24 if any(c.window=="W06" for c in checks) else 0}
