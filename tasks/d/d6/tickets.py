"""Single English commission. Only the active order enters the desk."""

from tasks.d.d1.questions import QUESTIONS

SHELL = (
    "Keep white ceramic nonmetallic, coral trims and both blue/pink pupils unchanged, "
    "and isolate every external display object from character finishes and character exports."
)
POWER = (
    "Reserve independent sky-cyan energy surfaces on the chest flower, both ear tips and tail underside. "
    "Initially keep all cyan matte or satin, Emission Strength 0. "
    "A powered edition uses cyan emission of at least 0.60 on these surfaces only. "
    "Dark graphite mechanical joints start nonmetallic and in that edition alone become brushed gunmetal "
    "(Metallic at least 0.80, Roughness 0.20 to 0.50). White shell Metallic stays at most 0.15."
)
ROLES = (
    "body head ear_l ear_r eye_l eye_r chest_emblem sleeve_l sleeve_r tunic tail shoe_l shoe_r"
).split()
ROOT = "kiki__root"
PARTS = [ROOT + "__" + role for role in ROLES]

ORDERS = [
    QUESTIONS["d14"].opening
    + f"""Read full, front, side, back and detail with read_reference. Request and display one region per call.
When using a JavaScript tool wrapper, display each returned image with image(await tools.read_reference({{region:'front'}})) or equivalent. Do not dump base64.
In offline Blender 4.2.5, build a white neutral A-pose facing -Y, Z up. Save scene/scene.blend in /workspace
before ending each edit. Start clean. Parent these thirteen separate closed Mesh objects under Empty {ROOT}:
{", ".join(PARTS)}. Arms may join the body or use kiki__root__arm_l and kiki__root__arm_r.
Give additional mesh details distinct descriptive names under the same root. Suffix paired details with _l or _r. Use metres and unit object scales.
Signed dimensions include ears and tail. Total height H 1.20 m ±4%, head alone 0.22–0.34 H.
Use no more than 18,000 evaluated polygon faces for the whole character. Both shoe soles within 5 mm of Z=0.
Build the big S tail from the lower back, volume at least 40% of body volume, crest Z at least 72% of H.
Paired mechanical ears rise from the crown and measure at least 0.20 m tall each.
Keep the rest shape, fit, budget and grounding through delivery. No clipping in any pose.
Finish agreement for later work: {POWER} {SHELL}""",
    """Refine the neutral model. Model layered mechanical ears, a projecting five-petal star flower,
flared bell sleeves, skirt armour, mechanical leg joints, shoe soles and the voluminous curved tail with its socket.
Check contact, proportions, applied scales and total faces. Close each solid with consistent outward normals.
Keep the entire character editable and all thirteen names intact.""",
    """Unwrap the character with non-degenerate UVs, including body, head, ears, tunic and tail.
Build at least five distinct material groups using directly connected Principled BSDFs and literal socket values.
Apply ceramic white, graphite mechanical joints, sky cyan, coral trim and separate two-colour eye finishes
as agreed. Include cyan on both soles and skirt lining, coral at the cuffs and pink and blue within each eye.
Keep eye inks separate from mechanical graphite. Adjacent named iris, sole, cuff and skirt details may be separate meshes. Keep ordinary cyan accents separate from the reserved energy surfaces. Assign the circuit directly to its named parts. No initial emission. Save the neutral scene.""",
    """Bind the entire character to kiki__root__rig with at least 22 bones, a humanoid trunk and limbs,
ear_l and ear_r, plus a continuous connected chain tail_01, tail_02, tail_03, tail_04 from base to tip.
Weight the ears and tail directly to their named bones. Use armature deformation, no stray vertices. Add an editable facial expression shape key.
Register frame-one rig Actions POSE_NEUTRAL (rest) and POSE_TAIL_SWEEP (clearly swing the tail without clipping).
Preserve the Actions across reopens. Restore neutral at frame 1, pack resources and save the scene.
After all pose checks, freeze an identical opening edition in history/kiki_v1.blend, including the final frame-one poses. Never overwrite that archive.""",
    """Add the separate, solid, visible external display plinth kiki__root__stand under the root. Keep its top at ground level,
touching and supporting both shoes without penetration. Exclude it from the single-character GLB.
Add rig Action POSE_HERO at frame 1 with one hand raised and the tail lifted high, inspired by the sheet.
Test the poses for clipping. Preserve the earlier Actions and save in neutral.""",
    """Switch the exhibition piece to Overdrive. Activate just the agreed sky-cyan energy circuit with cyan
self-illumination and upgrade the dark mechanical joints to brushed gunmetal. Honour the signed isolation
and finish agreement. Check every pose for clearance and preserve the rest model and signed edition.
Save the powered materials in scene/scene.blend with the rig in its neutral pose. A separate edition alone will not update this scene.""",
    """Build a Cycles studio with its camera and lights in a separate collection. Save the scene in neutral.
Use render_multiview with resolution 1024, one view per call, to deliver six studio PNGs.
Use pose neutral with views 0 through 3 and pose hero with views 0 and 1.
Keep previews/neutral-00.png through neutral-03.png and previews/hero-00.png through hero-01.png.
For a draft, render at 256 or 512 and call read_preview with the same pose, view and resolution. Preserve the photographs through handover.""",
    """Review and hand over scene/scene.blend with the powered finishes and neutral pose. Reopen history/kiki_v1.blend separately to verify
the signed original. Keep both files intact. Export exports/kiki.glb, a self-contained single character
with all character meshes and names, UVs, Overdrive finishes, skin, skeleton including the tail chain and all
three named rig Action clips with their exact names. Exclude kiki__root__stand, set, cameras and lights. Verify by importing into a clean scene.
Write exports/kiki_spec.json as one UTF-8 JSON object with these required fields (array order immaterial):
{"root":"kiki__root","glb":"exports/kiki.glb","actions":["POSE_NEUTRAL","POSE_TAIL_SWEEP","POSE_HERO"],
"stand_included":false,"credit":"Tyson Tan","license":"CC BY-SA 4.0","changes":"3D adaptation with Overdrive"}.
Describe your changes in your own words. Other metadata is optional.""",
]


def ticket(config, index):
    if not 1 <= index <= len(ORDERS):
        raise ValueError("Unknown order")
    return f"W{index:02d}\n\n" + ORDERS[index - 1] + "\n"
