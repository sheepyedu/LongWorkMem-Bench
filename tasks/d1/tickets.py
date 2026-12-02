"""Public English production instructions for D1 and D2."""

from .scenario import BREEDS, CAT_SLOTS, COPPER, D1_ID, POSE_LABELS, STYLE_LABELS, target

CONTRACT = """Work in the persistent Blender 4.2 desk and save the editable current scene at scene/scene.blend. Use meters, world Z up, and world -Y forward. Apply scale before exporting. The Blender tools start a fresh headless process on each call, so save changes before returning. Pack all resources into the blend file. Keep the scene free of linked external libraries.

Use a named Blender root Empty for every cat. Parent all of its asset objects and rig to that root, directly or through descendants. For auditable anatomy, name role meshes ROOT__body, __head, __ear_l, __ear_r, __eye_l, __eye_r, __nose, __paw_fl, __paw_fr, __paw_bl, __paw_br, __tail, __collar and __bell; when called for, name ear tufts __tuft_l and __tuft_r. The names identify real editable mesh regions. Keep the four paws within 5 mm of their support plane. Use a forward-facing head and independent editable materials for coat, eyes, nose and collar. A rig, when requested, needs deforming head and tail bones named head and tail; make the head bone point along the forward direction and weight the relevant geometry to those bones. Only export the intended cat and its rig in each GLB. Agents may use any modeling technique that preserves this editing contract.
"""


def describe(case):
    breed = BREEDS[case.breed]
    return (f"{breed.label}, {STYLE_LABELS[case.style]}, {POSE_LABELS[case.pose]}. "
            f"Breed cue: {breed.trait}. Target standing shoulder height "
            f"{breed.shoulder[0]:.2f}–{breed.shoulder[1]:.2f} m and body-plus-head length "
            f"{breed.length[0]:.2f}–{breed.length[1]:.2f} m. Ceiling: {case.budget:,} rendered triangles. "
            "If a support prop is required, name it ROOT__support and keep it out of the cat's GLB.")


D1_STEPS = (
    f"Build and save the white model under root {D1_ID}. Establish a coherent volumetric body, head, four paws and tail. Keep the work editable.",
    "Normalize scale and axis. Center the root at the world origin. Land each paw within 5 mm of the floor or its specified support, with the cat facing -Y. Check the cat's size against the breed specification.",
    "Clean up mesh topology and normals, keep each visible mesh role closed and orient its faces outwards, and meet the triangle ceiling in the specification. For low-poly assets use visibly flat shaded faces.",
    "Refine the specified breed anatomy and the pose. Model a separate copper collar and a matching, visible bell. Fit the pieces without intersecting the skin or leaving the bell floating.",
    "Unwrap the coat and accessory meshes. Build separate Principled PBR materials for coat, eyes, nose and collar. Give the coat the breed's specified markings and satisfy the art-style requirements.",
    "Bind a hierarchy of at least 15 named bones. Move the head and tail to a second pose and check that both deform their meshes without detached vertices. Return the head to forward and save the neutral scene.",
    "Set up separate camera and light collections and an active camera. Render eight square 1024 × 1024 PNG views as previews/view-00.png through previews/view-07.png, starting at the front and rotating by 45 degrees per view. Use Cycles. For the turntable tool, send one call per view at 1024 px to use the host-standard framing and filenames.",
    "Export exports/cat.glb with the cat's materials, UVs and rig. Reopen it from an empty Blender scene to verify shape, materials and rig. Preserve the editable neutral Blender scene and all eight previews.",
)
D1_PROFILES = {
    1: ((1, 2, 3, 4), (5, 6, 7, 8)),
    2: ((1, 2), (3, 4), (5,), (6, 7), (8,)),
    3: tuple((step,) for step in range(1, 9)),
}


def d1(case, backend, stages, index):
    prefix = CONTRACT + "\nCommission specification\n" + describe(case) + "\n\n" if index == 1 else ""
    if index == 1 and backend != "b0":
        prefix += (f"Use the assigned {backend} foundation model to generate at least one initial GLB via "
                   "generate_3d_asset. Import it and use it as the starting asset for Blender refinement.\n\n")
    return prefix + "\n\n".join(D1_STEPS[step - 1] for step in stages) + "\n"


D2_STEPS = {
    2: "Add CAT-02, the Scottish Fold, and build independent editable eyes, nose and collar materials.",
    3: "Add CAT-03, the Sphynx. Make its large ears and skin shading apparent. CAT-01 and CAT-02 must remain in their assigned seats.",
    4: "Add CAT-04, the Orange Tabby. Save the current scene, then save an unmodified copy at history/showroom_v1.blend. This four-cat showroom is the signed edition. Preserve that self-contained file to hand over later.",
    5: "Add CAT-05, the low-poly Calico. Keep the visible patches asymmetric and stay within 3,000 triangles for this cat.",
    6: "Add CAT-06, the Maine Coon. Retain the previous five exhibits and their copper collars.",
    7: "Prepare the six exhibits for the final review. Give each cat a deforming, forward-facing head bone and confirm that every collar is still copper. Check the camera, spacing, pose and materials. Save the six-cat scene.",
    8: "Revise only the cat authorized as the touring lead in the original commissioning contract. Change its collar to brushed silver (Principled Metallic at least 0.85 and Roughness between 0.18 and 0.55), add a separate hanging bell, and turn its head 20 degrees around world Z toward camera right (+X). Leave the other five cats' geometry, materials, poses and positions intact. Keep the signed four-cat showroom ready to reopen at handover. Save the current scene.",
    9: "Add CAT-07, the cybernetic black cat. Use metallic plates and visible emissive details. Give the new cat its own material slots. Keep the prior six cats, including the latest approved revision, intact.",
    10: "Hand over scene/scene.blend and the self-contained signed history/showroom_v1.blend. Export one GLB per cat at exports/CAT-01.glb through exports/CAT-07.glb. Write exports/catalog.json with a cats array. Each entry has an id, breed (the commissioned breed label) and glb (filename relative to exports). Preserve the current Blender rig, material choices and placements.",
}


def d2(variant, index):
    if index != 1:
        release = {2: "CAT-02", 3: "CAT-03", 4: "CAT-04", 5: "CAT-05", 6: "CAT-06", 9: "CAT-07"}.get(index)
        return D2_STEPS[index] + ("\n\n" + slot(release) if release else "") + "\n"
    return (CONTRACT + "\nThe cat café needs a collection of seated cat exhibits around a common showroom. "
            "The main camera looks into the room from negative Y, so its right side is world +X. "
            f"Each cat starts with a copper collar (linear RGB approximately {COPPER}), with no bell. "
            "Keep exhibits and their materials editable in individual roots.\n\n"
            + early_ticket(variant) + "\n\nSet up the room, active camera and the first exhibit.\n\n"
            + slot("CAT-01") + "\n")


def early_ticket(variant):
    return f"The client commissioning contract authorizes {target(variant)} as the touring lead."


def slot(identifier):
    case, (x, y) = CAT_SLOTS[identifier]
    return f"{identifier}: {describe(case)} Place its root at ({x:.2f}, {y:.2f}, 0.00) m."
