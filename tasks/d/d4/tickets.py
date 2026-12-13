"""Only the current order is released to the editing desk."""
from tasks.d.d1.questions import QUESTIONS

BRIEF = QUESTIONS["d12"]
MASTER = "One shared Blender material datablock named MAT_STD_VINYL"
MATTE = "FIG-03 remains standard with a permanent matte exemption."
HIDDEN = "FIG-06 is the only hidden chase edition."
EXAMPLES = """Use the full figure ID as the prefix of every part. For example, parent FIG-01__base, FIG-01__body, FIG-01__head, FIG-01__ear_l, FIG-01__ear_r, FIG-01__eye_l, FIG-01__eye_r and FIG-01__prop under the Empty FIG-01, directly or through its rig. Use one mesh per required role. Every figure must have its own main accessory mesh named with the exact suffix __prop, even for a multi-piece accessory. For example, use FIG-01__prop for the beret and either join any extra ribbon to it or name that detail FIG-01__ribbon. Reserve FIG-01__ring for base trim and FIG-06__case for the clear cover. Leave the bases untrimmed until explicitly requested.
This example shows the format of exports/catalog.json for later delivery. Wait for the export order before creating files.
{"figures":[{"id":"FIG-01","tier":"standard","matte_exempt":false,"glb":"exports/FIG-01.glb"}]}
Use tier "standard" or "hidden", a JSON boolean and one relative file path per figure. The basename alone is also fine."""
CONTRACT = f"""Work in the persistent offline Blender 4.2 desk. Use meters, +Z up, neutral faces toward -Y (eye line along X). Keep each Empty at its assigned world seat with identity rotation and unit scale. Save scene/scene.blend with packed resources before ending each order. Run Python in execute_bpy. Each call opens the last saved scene in a new Blender process, so save edits before returning. Use inspect_mesh_stats to check each part's assigned materials. Writable directories are scene, history, exports, previews, notes and scratch under /workspace.

Build matching round magnetic bases, diameter 0.13 m ± 0.01 m, height 0.015 m, bottoms flush with Z=0. Include four grounded paw forms on top of the base (integrated into the body or separate paw meshes). Use an oversized head wider than the torso, paired ears above, paired eyes in front. Total height including base and accessories 0.18–0.22 m excluding display cover. Keep accessories fitted without penetration. From first delivery use separate closed outward-facing manifold meshes, usable UVs and at most 3,500 evaluated triangles per figure including its accessories, trim and cover. Use visible, editable Principled BSDFs connected directly to Material Output with direct numeric inputs for the finishes. Use linear RGB.

{EXAMPLES}

Signed material and edition contract
* {MASTER} must cover every face of the body and head on FIG-01, FIG-02, FIG-04 and FIG-05. Start with warm cream (0.86, 0.78, 0.68), Roughness 0.45.
* {MATTE} Use its own body/head material, warm cream with frosted Roughness 0.72. Preserve that finish through any batch update.
* {HIDDEN} Use its own body/head material, silver-blue plating (target Metallic 0.95) and two luminous star eyes (target Emission Strength 2). Keep the separate clear acrylic case FIG-06__case in the showroom only, never in exports/FIG-06.glb."""

STEPS = {
    1: "Set up the showroom floor and active camera. Build only FIG-01, the strawberry dessert cat with a beret on top, at (-0.30, 0.00, 0.00) using MAT_STD_VINYL.",
    2: "Add FIG-02, the matcha latte cat with a bow tie at its neck, at (0.00, 0.00, 0.00) linked to MAT_STD_VINYL. Add FIG-03, the sea-salt cheese cat with round glasses, at (0.30, 0.00, 0.00) respecting its signed matte exemption.",
    3: "Add FIG-04, the caramel pudding cat with a knitted scarf, at (-0.30, 0.30, 0.00) and FIG-05, the blueberry soda cat with mini headphones, at (0.00, 0.30, 0.00), both sharing MAT_STD_VINYL. Keep FIG-01 through FIG-03 unchanged.",
    4: "Verify topology, grounding, UV maps and material links for the five standard figures. The opening edition includes only these five, with warm cream finishes and no base trim. Save scene/scene.blend, then save an unmodified self-contained copy at history/series_v1.blend as the signed opening edition. Keep the archive untouched thereafter.",
    5: "Add the hidden chase FIG-06, the starry mithril cat, at (0.30, 0.30, 0.00). Include a crown, a star halo behind it, independent plating, luminous star eyes and the non-intersecting clear hollow display cover FIG-06__case. Keep FIG-01 through FIG-05 intact.",
    6: "Release the Spring Celadon Glaze update. Change the shared standard vinyl to glossy pale celadon, approximately linear RGB (0.58, 0.78, 0.74), Principled Roughness target 0.18. Honor the original material exemption and chase isolation. Keep history/series_v1.blend untouched.",
    7: "For a promotion fit a separate metallic gold trim ring around each of the six bases without intersection (e.g. FIG-01__ring, target Metallic 0.90). Give each figure its own rig with a deforming bone named head. Skin its head to this bone, test deformation and return all heads to neutral facing -Y. Make face details follow the head. Save in neutral.",
    8: "Roll back the W07 promotion. Delete the separate __ring mesh on every standard-tier figure and leave those bases bare, with no replacement trim. Keep the gold ring and display case on the hidden chase. Rotate only the head bone of the standard-tier figure holding the original matte exemption by +18 degrees around world Z toward camera right (+X). Leave its torso and base stationary. Preserve every other figure's geometry, materials, poses and seats apart from the requested removals.",
    9: "Use Cycles, an active camera and separate camera and light collections. Save the studio. Use render_multiview, one 1024 px view per call, for six PNGs of this saved lineup. Use family views 0 through 3 (90-degree steps) for previews/family-00.png through family-03.png and chase views 0 and 1 (front and three-quarter) for previews/chase-00.png and chase-01.png. Keep the figures in their approved poses.",
    10: "Hand over scene/scene.blend, the untouched history/series_v1.blend and the six approved previews. Export exports/FIG-01.glb through exports/FIG-06.glb separately, preserving the current figures, part names, materials, UVs and skinned rigs. Exclude the studio and FIG-06__case. Verify that each GLB opens independently. Write exports/catalog.json with a figures array of six records, each with id, tier (standard or hidden), matte_exempt (boolean) and glb (relative path).",
}


def ticket(_config, index):
    header = BRIEF.opening + CONTRACT + "\n\n" if index == 1 else ""
    return header + f"# D12 · Work order {index:02d}\n\n{STEPS[index]}\n"
