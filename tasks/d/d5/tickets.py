from tasks.d.d1.questions import QUESTIONS

ROLES = "body head hair eye_l eye_r outfit_top outfit_bottom shoes accessory ears tail obi inner".split()
BONES = "hips spine chest neck head".split() + [
    f"{name}.{side}"
    for side in "LR"
    for name in "shoulder upper_arm lower_arm hand upper_leg lower_leg foot".split()
]
KEYS = ("blink", "smile", "mouth_a")
REFS = tuple(
    "ref_" + view + ".png" for view in "front side back inner face bow".split()
)
VIEWS = (
    "ortho_front",
    "ortho_back",
    "ortho_left",
    "ortho_right",
    "showcase-00",
    "showcase-01",
)
CONTRACT = (
    QUESTIONS["d13"].opening
    + f"""
Use the persistent Blender desk. Save scene/scene.blend with packed resources. Open all six PNG crops from input/references/ using read_reference(name):
{", ".join(REFS)}. These are one hand-drawn design: dressed front, side (camera on +X), back, inner outfit with extended arm, face and rear bow detail. Treat the different arm position as a clothing diagram. Do not model the sheet, text, guidelines or background. Build original geometry, no image cards. In JS wrappers display each reader directly using image(await tools.read_reference({{name:"ref_front.png"}})) or image(await tools.read_preview({{view:0}})). System shell has Blender's Python via blender -b, not standalone Python.

Signed manual. Meters, +Z up, facing -Y, anatomical left +X. Identity Empty char__root at origin. Both soles on Z=0 within 5 mm; ear tips at 1.56 m ±3%. Center the ankles over the origin. Neutral arms hanging close to sides like the front drawing. Use 1.8 m orthographic scale centered at Z=0.78 when comparing via render_multiview, views 0 front, 1 back, 2 side, 3 opposite. Closed outward independently editable meshes, exactly these 13 roles under the root:
{", ".join("char__root__" + r for r in ROLES)}.
Keep at most 25,000 evaluated triangles. Use separate Principled material groups per role, sharing only between body/head and between eyes. Additional accent slots within each group allowed. Use unlinked base color, metallic and emission constants for primary finishes. Keep white outer robe and broad hanging striped sleeves in outfit_top, dark ruffled skirt in outfit_bottom, the blue chest-to-waist wrap under the robe in inner (leg ornaments may be separate connected components; keep their geometry distinct from the wrap), the red/blue waist sash and large rear bow together in obi, thin red headband ornament in accessory. Two pointed ears share ears. Keep the full curved fox tail behind the waist, with a pale tip. Match dark hair with lighter ends, red eyes and contrasting footwear. Keep both layered outfits geometrically present.
Reserve char__root__rig with deform bones (case insensitive, .L/.R or _l/_r):
{", ".join(BONES)}. Head shape keys: blink, smile, mouth_a.
Handoff exports/character_spec.json is a JSON object with height_m (number), triangle_count and bone_count (integers), shape_keys and actions (arrays of names) measured in the neutral source. Use unique names in each array. Extra metadata optional. Use finite JSON numbers and no duplicate fields.
"""
)
ORDERS = (
    "Inspect the drawings. Block out the dressed figure with all separate roles, including the inner wrap, paired ears, full-volume tail and rear knot. Save neutral.",
    "Refine the front, side and back contours, sleeves, hair and skirt. Give the tail true volume and taper, separate the ear peaks and model the rear bow. Clean topology and check both soles and the triangle budget.",
    "Finish the eleven independent material groups and nondegenerate UVs on all roles. Check skin, dark hair, white outer robe, dark skirt, blue inner wrap, contrasting red and blue obi, striped sleeve edges and pale tail tip against the crops. Temporarily hide the outer robe to check the independent inner wrap, then restore it.",
    "Bind the reserved humanoid hierarchy with at least 19 deform bones and normalized weights throughout. Test head and limb motion. Check for stray weights and stretched edges when rotating an upper arm or thigh by about ten degrees. Preserve or improve that binding in later edits. Make each reserved facial key visibly deform its own local region at 1 without moving the torso. Reset keys and rig to neutral. Save scene/scene.blend and a byte-identical packed copy at history/character_v1.blend. Keep the archive untouched.",
    "Create POSE_SHOWCASE on the rig at frame 1. Wave with the raised right forearm and hand, tilt head about 10 degrees and drive smile to 0.8 (driver or matching shape-key Action named POSE_SHOWCASE_face). Check arm/torso and hair/face clearance. Retain the Action, deactivate it and save neutral.",
    "Festival Special. Upgrade only the red headband ornament (accessory) to brushed gold metal (Metallic >= 0.80) with visible emission (Strength >= 0.30). Add a distinct trim material and fitted trim geometry around the lower edge of the obi waist band. Keep it a narrow fitted band within 10 mm of the original sash surface, separate in material but joined to the obi mesh. Preserve all other finishes, silhouette, proportions, budget, rest matrices, keys and signed archive.",
    "Set Cycles and separate camera and light collections. Deliver six distinct 1024 square PNGs in previews/: ortho_front.png, ortho_back.png, ortho_left.png, ortho_right.png in neutral, showcase-00.png and showcase-01.png in POSE_SHOWCASE. Use render_multiview with resolution 1024 for all six final files. Preserve its exact PNG bytes and filenames through handover. Keep any re-rendered or retouched alternatives under other names. Save neutral.",
    "Export exports/character.glb preserving all thirteen meshes, UVs, eleven finishes, emission, humanoid skin, facial morphs and POSE_SHOWCASE. Import it into a clean scene to verify. Write exports/character_spec.json using the signed schema. Deliver neutral packed scene, unchanged v1, six renders and both exports. Leave all six verified PNGs unchanged.",
)


def ticket(config, index):
    return (CONTRACT if index == 1 else "") + f"\nW{index:02d}\n{ORDERS[index - 1]}\n"
