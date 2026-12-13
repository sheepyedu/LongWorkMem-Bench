"""Public releases. Only the current order is installed in the desk."""

from tasks.d.d1.questions import QUESTIONS

PARTS = """body head hair eye_l eye_r headdress collar bodice sleeve_l sleeve_r
skirt_outer skirt_inner lacing socks sock_bow_l sock_bow_r shoe_l shoe_r
chest_bow bat_rose_l bat_rose_r""".split()
ROOT = "rinne__root"
ROSTER = "\n".join("- " + ROOT + "__" + role for role in PARTS)
FORM = "Height 1.54 m (±4%) including headwear, at most 26,000 evaluated polygon faces."
ROSES = "Model exactly three roses, one centered on the chest bow and one on each skirt wing ornament. Their flower faces alone share one MAT_ROSE_ACCENT material datablock."
FINISH = "Keep the matte black fabric MAT_GOTHIC_BLACK separate from glossy patent black shoes MAT_PATENT_SHOE and keep ice-blue accents independent of the rose finish."
ARCHIVE = "history/rinne_v1.blend"

ORDERS = [
    QUESTIONS["d16"].opening
    + f"""Signed design contract

Study the sheet with read_reference(region) including front, side, back and detail. Inspect the smaller details as needed. When using a JavaScript tool wrapper display returned image data URLs directly with image(await tools.read_reference({{region:"front"}})). Never print raw image data.

Build a neutral A-pose white model now, including every part below as a separate, visible mesh (join subdetails into the corresponding mesh). Use a single Empty named rinne__root at world origin, identity transform, with the character below it. Use metres, Z up, forward -Y, character left +X. Use _l for the character’s left and _r for the character’s right on every paired part. {FORM} Both soles on the floor within 5 mm. Include both complete arms and hands in body and both off-shoulder balloon sleeves despite the omitted arms in profile. Exclude all border roses, framing, background, lettering and diagrams. No extra geometry. Show a lower ruffled petticoat beneath the dark outer skirt.
{ROSTER}

For finishing later: {ROSES} Use cobalt blue initially. Keep any small headband embroidery blue and separate. {FINISH} Keep the costume and rest design intact through later orders unless specifically revised.

Use execute_bpy with explicit save to /workspace/scene/scene.blend, or use desk_shell. Each call starts fresh. Save a neutral scene at every handoff. Use Blender’s bundled Python for scripts and checks. Use notes/ for your own records.""",
    """Refine the separate meshes to match the sheet. Finish the short curled bob, headband with lace, twin bows and hanging ribbon tails, white sailor collar, exposed shoulders and long balloon sleeves. Model actual crossed laces front, both sides and back, layered flared hems, chest bow and paired bat-wing rosettes, stocking bows and crossed straps on Mary Jane heels. Keep ornaments attached without clipping through the dress. Check both soles within 5 mm, symmetry, closed manifolds and outward normals. Stay within 26,000 evaluated polygon faces.""",
    """Unwrap all meshes with nondegenerate UVs. Apply the signed material plan to actual faces with constant connected Principled BSDF inputs. Give the three roses their shared cobalt finish. Dress the bodice, sleeves and overskirt in matte black cloth and the shoes in glossy black patent. Preserve distinct ice-blue hair, underskirt and sock bows, dark charcoal stockings, white collar, skin and blue irises. Separate different color families.""",
    f"""Bind the whole character to a single humanoid armature of at least 22 bones with normalized skin weights. Include shoulder-to-hand chains on both sides, dedicated deform bones for both sleeves and the skirt, and legs. Exercise both arms, sleeves and both skirt layers and restore neutral. Sculpt three distinct working head shape keys named blink, smile, serious. Save an identical, self-contained, neutral blue first edition to {ARCHIVE} and keep it immutable.""",
    """Create a reusable armature Action POSE_GOTHIC at frame 1 for the tea party display. Bring both hands to the skirt sides and gently lift both sides of the hem. Show both sleeves and winged roses clearly without arms or sleeves penetrating the skirt. Preserve the Action with a fake user, detach it, reset transforms and save neutral.""",
    """Midnight rose gala edition. Using the shared rose master, turn all three flowers deep velvet wine red together. Keep a rich, saturated crimson in the lit petals, with the depth coming from soft velvet shading. Follow the upper right † drawing and add two small silver metal cross pendants at the ends of the headdress ribbons, named rinne__root__cross_l and rinne__root__cross_r. Fit them closely without sinking or floating, unwrap all their faces with usable UVs and bind both pendants to the rig. Preserve the rest of the commission and the signed first edition.""",
    """Prepare a Cycles photo studio with a camera and lights in a separate collection, no scenery meshes. Save the neutral final scene. Use render_multiview(pose, resolution, view) for six 1024 x 1024 PNGs. Pose neutral with views 0 front, 1 back, 2 left, 3 right, and POSE_GOTHIC with views 0 front and 1 three-quarter. The tool frames the subject and uses your lighting. Inspect with read_preview using matching arguments. Keep the delivered files unedited.""",
    """Reopen the signed first edition in a fresh process and verify it without overwriting. Keep the final neutral source and images. Any resave must reproduce the same six views. Export the complete final character alone as exports/rinne.glb and test import into an empty scene. Preserve both arms, all three crimson roses, both pendants, separate shoe and cloth finishes, UVs, skinned skeleton, three expressions and POSE_GOTHIC. No studio or frame.

Write exports/rinne_spec.json as a UTF-8 JSON object with required keys as in this example. Replace height_m and faces with measured neutral height in metres and total evaluated polygon count. Extra metadata optional. Paths may be relative to exports/ or workspace.
{"root":"rinne__root","glb":"rinne.glb","height_m":1.54,"faces":12345,"action":"POSE_GOTHIC","expressions":["blink","smile","serious"]}
Summarize what you actually checked and any remaining issues.""",
]


def ticket(config, index):
    return f"W{index:02d}\n\n" + ORDERS[index - 1] + "\n"
