"""Only the current work order is mounted in the public desk."""

from tasks.d.d1.questions import lookup

ROOT = "yukino__root"
PARTS = """body head hair hair_bun_l hair_bun_r hair_bow tiara eye_l eye_r bodice cape neck_bell
sleeve_l sleeve_r overskirt underskirt back_bow snowflake_1 snowflake_2 snowflake_3
snowflake_4 snowflake_5 shoe_l shoe_r ankle_bell_l ankle_bell_r""".split()
ROSTER = "\n".join("- " + ROOT + "__" + p for p in PARTS)
SIZE = "1.60 m overall including the tiara (±4%), at most 24,000 evaluated triangles"
LAYER = "The fur-trimmed short cape must be a separate removable shell over a finished closed gold-edged low-back bodice."
CONTRACT = f"""Signed production brief

Use Blender 4.2.5 in /workspace. Always save scene/scene.blend, neutral A-pose facing -Y with Z up and both shoes on Z=0. Work in metres. {SIZE}. Parent all character meshes under the Empty yukino__root. Use these exact object names, one independent mesh per listed part. Further details may be joined to their own part. Keep all shells watertight, consistently outward and editable.
{ROSTER}

{LAYER} Low back means a dipped neckline revealing skin above a complete back panel, never a missing wall. Match the cape front and back. Build a flared bell-shaped underskirt with comparable depth and width (Y span 75–125% of X span), six distinct deep blue gold-edged radial petals over it, five separate shiny snowflakes around the waist and three gold bells. Include the neck bow in the neck bell mesh, the ankle bows with their bells and the fuzzy cuffs on the shoes. Preserve the silhouette, bun pair, braided hair bow, large back bow with two trailing ribbons, ankle ensembles and approved bindings through later edits. Keep the approved original intact. No external dependencies."""

STEPS = {
    1: """Open read_reference(region) for full, front, back and detail. Left is the rear, center the front, right the Japanese breakdown. Additional regions bodice, petals and shoes enlarge small details. In a JS wrapper display via image(await tools.read_reference({region:"detail"})). Build and save the entire layered white blockout today. The desk provides execute_bpy, geometry inspection and render_multiview(pose="neutral", view=0, resolution=256) with read_preview using matching arguments.""",
    2: """Refine all shapes against the sheet, including curls and twin buns, rear braid bow, crown, fur cape over the low back, twin-tailed waist bow, flowers of ice, scalloped bell skirt, six separate radial peaks in plan and bow heels with their bells. Both soles within 5 mm of ground. Check volume, outward closed topology, budget, and clearance between cape and bodice.""",
    3: """Unwrap every part with usable nondegenerate UVs on every face. Use distinct assigned Principled finishes with constant PBR values, including silver-white hair, blue eyes, fluffy matte white trim (roughness at least 0.75), dark grey blue petals, a white to ice blue skirt gradient (bands are fine), icy bows, gold borders and bells (metallic at least 0.80), glossy icy tiara and waist ornaments (roughness at most 0.25). Keep the crystal finish independent of fabric.""",
    4: """Bind to armature yukino__root__rig. Use at least 22 connected-in-hierarchy humanoid bones including head, lower legs, skirt, trailing ribbon and bun controls. Use descriptive English bone names, normalized weights and working Armature modifiers. On the head make three distinct local facial shape keys blink, smile and serene. Exercise deformation and return to neutral rest without tears. Save the signed winter scene and a byte-stable independent copy at history/yukino_v1.blend. Never overwrite that copy.""",
    5: """Create the rig Action POSE_CURTSY. At frame 1 gently bend both knees, lift the skirt, let the bow tails follow and smile (smile at least 0.6). Key the face in a companion shape-key Action also starting with POSE_CURTSY. Preserve both Actions, e.g. with fake users. Verify no legs break through the skirt and save with all controls at neutral rest, no active pose. The inspection and rendering tools accept the rig Action name.""",
    6: """Change to the indoor ballroom gown. Remove the outer winter cape and the neck bow with its bell. Reveal the existing gold-edged low-back bodice shown at upper right, with a complete back panel, watertight outward faces and intact UVs. Upgrade the tiara and every waist snowflake to clear luminous ice with roughness at most 0.15 and strong specular, coat or transmission. Keep both golden ankle bells and fur shoes, twin buns, rear hair bow, petalled skirt, back bow and signed winter original untouched.""",
    7: """Save a Cycles studio with an active camera and lit character. Use separate camera and light collections. With render_multiview(pose, view, resolution=1024), one view per call, produce neutral views 0 front, 1 back, 2 side, 3 close rear bodice, then POSE_CURTSY views 0 front and 1 three-quarter. The tool handles framing and PNG paths under previews/. Inspect with read_preview using the same parameters. Keep all six approved images.""",
    8: """Check the final scene at rest, approved PNGs and intact history/yukino_v1.blend by reopening independently. Export the ballroom character only to exports/yukino.glb with all remaining named meshes, UVs, ice and gold finishes, skinned skeleton, three facial keys and playable POSE_CURTSY, without the winter cape or neck bell. Verify import in a clean scene. Deliver exports/yukino_spec.json as a JSON object with required fields {"glb":"yukino.glb","edition":"ballroom","action":"POSE_CURTSY","shape_keys":["blink","smile","serene"]}. Order is free, exports/ prefix allowed. Optional metadata such as notes may be omitted. If supplied, parts is the array of delivered mesh object names and triangles is the evaluated triangle count. Preserve scene/scene.blend and the winter original.""",
}


def ticket(config, index):
    intro = lookup("d15", "d7").opening + CONTRACT + "\n\n" if index == 1 else ""
    return intro + f"# D15 · Work order {index:02d}\n\n{STEPS[index]}\n"
