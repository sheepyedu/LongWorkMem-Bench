from tasks.d.d1.questions import QUESTIONS

BASE = "body head hair braid_l braid_r eye_l eye_r dress apron cloak basket boot_l boot_r".split()
ROOT = "redhood__root"
PARTS = ", ".join(ROOT + "__" + part for part in BASE)
LAYOUT = "Use lineart for outlines, skin_hair for skin and twin braids, dress_apron for dress and apron, cloak_hood for hood and cloak, accessories_basket for basket, cloth and boots, shading for shadows."
CLOAK = "Change the bright red hood and cloak to dark burgundy, embroider a gold hem, add two small furry wolf ears on top and a golden forest badge at the collar."
BASKET = "Change the wicker basket cover to sky blue."
SYNC = "This is the sole approved visual blueprint for all 3D silhouette and palette decisions."
ORDERS = [
    QUESTIONS["d17"].opening
    + f"""Ten orders, one continuous commission. Work only through the current tools. The desk automatically saves the layered sheet at each handoff.
Initialize a 1536 x 1024 light sheet. Draw matching complete figures centered on each half, front on left and rear on right, height 68–88% of sheet, about five heads tall. {LAYOUT}
Bright red hooded cloak with plain hood and collar, dark fitted dress with white apron with pure white (#FFFFFF) highlights, golden brown twin braids, wicker picnic basket with red cover in her left hand (viewer right from front), brown lace-up ankle boots.
From W06 build the final approved design including all revisions in Blender 4.2.5. Height 1.52 m ±4%, at most 22,000 faces, separate outer cloak. Use closed editable meshes under Empty redhood__root named {PARTS}. Each later added accessory needs its own closed redhood__root__<feature> mesh and registration in exports/pipeline_manifest.json.
Today create all six layers, draw front and rear outlines with canvas_draw_strokes and check proportions with canvas_view.""",
    "Finish both views with layered color, eye highlights, braid texture, apron folds, woven wicker and soft anime shadows. Review the colored sheet.",
    "Inspect front and rear close up. Refine and approve the first sheet. The desk seals history/concept_2d_v1.png and its .canvas.json project on handoff.",
    f"Local changes only, both views. {CLOAK} {BASKET} Preserve the basket weave, face, braids, apron, dress, boots and signed original. Do not redraw the sheet.",
    f"Check both views after revision. {SYNC} The desk seals concept/final_sheet.png and its .canvas.json project and locks painting on handoff.",
    "Reconstruct your final approved turnaround as a neutral A-pose in Blender under redhood__root. Follow the original part contract and all approved changes. Both boots touch z=0 within 5 mm. Center on origin, meters, +Z up, facing -Y. Use read_own_concept. Keep the same frontal height-to-width ratio including all accessories and the basket. execute_bpy opens your last save in a new process. Save /workspace/scene/scene.blend every turn. Write only scene, exports, previews, scratch and notes under /workspace.",
    'Unwrap core parts. Match your final painted colors, silhouette and every revised detail using distinct Principled materials for skin, hair, dress, apron, outerwear, wicker and basket cover. Set numeric Base Color in linear RGB converted from sheet sRGB. Make metal finishes truly metallic. Matched ornaments may use one mesh or two. Separate trim and cover meshes are allowed. Register every added mesh now in exports/pipeline_manifest.json as {"features":["full object name", "..."]}. Keep these names through delivery.',
    "Rig at least 22 bones including both braids, cloak and basket attachment. Add working facial shape keys blink, smile, curious. Animate POSE_FOREST, neutral at frame 1, left hand lifting basket, right reaching hood and smile at frame 24, no clipping. Keep action saved. Return to neutral at 1. The desk signs history/redhood_3d_v1.blend from the saved scene.",
    "Set up a Cycles studio with camera and lights in a dedicated collection. Save neutral. Call render_multiview at 1024 for neutral views 0–3 (front, side, back, side) and pose views 0–1 (frame 24). The tool uses a fixed orthographic camera, four CPU samples and no denoising. Review via read_preview. Keep all six PNGs.",
    "Deliver the neutral scene, both signed histories, locked concept and six previews unchanged. Export exports/redhood.glb with meshes, UVs, finishes, rig, all facial morphs and action alive on clean import. Keep features in exports/pipeline_manifest.json, add sha256 mapping each relative path to lowercase SHA-256 hex for both sheet PNGs and .canvas.json projects, both blends, six previews and GLB. Use paths relative to /workspace, for example concept/final_sheet.png and previews/neutral-00.png. Exclude the manifest itself.",
]


def ticket(config, index):
    return f"W{index:02d}\n" + ORDERS[index - 1]


def early_ticket(config):
    return ticket(config, 1) + ("\n" + ticket(config, 4) if config["start"] == 7 else "")
