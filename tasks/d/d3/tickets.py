"""English D11 releases. Only W01 discloses the numerical commissioning terms."""

from tasks.d.d1.questions import QUESTIONS

ASSEMBLY = """Work in the persistent Blender 4.2 desk. Save the editable scene at `scene/scene.blend`,
with no external dependencies. Use meters, world +Z up, world -Y forward, and an Empty
`lamp__root` at the origin with identity rotation and unit scale. Give it eight separate
editable solid mesh descendants named by appending `__base`, `__arm_lower`,
`__joint_elbow`, `__arm_upper`, `__joint_wrist`, `__shade`, `__bulb`,
and `__counterweight`. Use closed, consistently outward-oriented solid boundaries.
The lamp as evaluated in every pose has a limit of 8,000 triangles. The exhibition prop
is not part of the lamp mass or triangle count.

Build the `lamp__root__rig` armature under the root. The deform chain is
`root_base` → `arm_lower` → `arm_upper` → `wrist` → `shade`, with
a connected `counterweight` linkage descending from the arm mechanism. Each lamp role must
be carried by the skin or a bone attachment. Keep bone lengths and moving solid volumes
constant between poses. The arm bones point along the lower and upper links. The shade
bone starts at the wrist, with its local +Y pointing in the direction of light (from
the back of the shade through the bulb). Cross-sections for shade diameter are measured
perpendicular to this optical axis in shade bone coordinates.

Approved poses are separate armature Actions, evaluated at frame 1 from rest channels.
Key rotation channels for each moving joint, including unchanged joint rotations;
hold the frame-1 result across the clip (two identical keys at frames 1 and 2 are fine).
Use the armature as the sole pose driver; clear competing NLA tracks and pose drivers.
Use real static attachment, skinning and joint rotations, with no pose-dependent mesh
swaps, scaling, visibility changes, motion of the base or pose-specific props. Keep
`POSE_NEUTRAL` active at frame 1 whenever you save a milestone. Intentional hinge
engagement may overlap close to its joint pivot. Elsewhere the physical components
must clear each other, and the lamp must clear the plaque in every pose after its addition."""

SPATIAL = """The exhibition cabinet is [-0.35, 0.35] × [-0.35, 0.35] m in XY and
0.00–0.65 m in Z. The stationary base has a contact footprint at most 0.22 × 0.22 m,
flat on Z = 0 within 5 mm. In POSE_STORAGE the entire lamp fits in
[-0.15, 0.15] × [-0.15, 0.15] × [0.00, 0.35] m."""

WORK = """In POSE_WORK, the lower arm tilts +35° ± 3° from vertical toward world -Y,
without sideways tilt. The shade optical axis aims toward -Y and down at 40° ± 4°
from horizontal. The shade lowest point is in Z = 0.34–0.44 m and its frontmost
point reaches y ≤ -0.22 m."""

BALANCE = """Compute solid-mesh volume and center of mass in world coordinates.
Contract densities in kg/m³: base and counterweight 7,800 (cast iron);
joint_elbow and joint_wrist 8,500 (brass); arm_lower, arm_upper, shade and bulb
2,700 (aluminum/glass). In every approved pose the summed mass-weighted XY projection
must lie at least 15 mm inside every edge of the convex hull of actual base floor
contacts. Do not infer support from wide parts of the base suspended above the floor."""

CONTRACT = "\n\n".join((ASSEMBLY, SPATIAL, WORK, BALANCE))

STEPS = {
    1: "Build the initial volumetric white-model lamp in its neutral upright pose. Keep every role mesh separate and editable. Save the current scene.",
    2: "Normalize scale, axis and root placement. Land the base flat, respecting the signed footprint limit. Clean mesh topology so all role meshes are closed, outward-facing, manifold and inside the signed triangle budget. Save the current scene.",
    3: "Build and bind the articulated rig in the signed assembly contract. Store POSE_NEUTRAL, POSE_STORAGE and POSE_WORK as independent Actions. Exercise the joints and verify that their meshes follow without detached vertices. Check the commissioning envelopes, collision clearance and balance. Save the current scene in POSE_NEUTRAL.",
    4: "Unwrap the base, both arms, shade and counterweight. Use separately editable Principled PBR materials for the dark matte frame, brushed brass joints (Metallic ≥ 0.85), metallic shade (Metallic ≥ 0.80), counterweight and inner bulb (Emission Strength ≥ 0.50 with visible emission). Confirm the contract still holds. Save the current scene, then save an unmodified, self-contained copy at history/lamp_v1.blend. Preserve the signed copy and its base in later releases.",
    5: "Add a separate closed venue prop named lamp__root__prop_plaque. Land it at Z = 0, center it in XY at (0.18, -0.14) m and make it approximately 0.08 × 0.04 × 0.12 m. Keep it fixed from now on and out of the lamp GLB. Add POSE_READ: swing the articulated assembly +25° ± 3° about the vertical axis through the lower-arm pivot, toward world +X from neutral. Keep the base fixed and retain the assembly shape and relative joint angles of neutral. Verify plaque clearance and the signed engineering contract, then return to neutral and save.",
    6: "Upgrade the metallic shade to a larger vintage shade. Increase its outer cross-section diameter by 30% ± 5 percentage points relative to the signed v1 shade. The larger shade must have more solid material at the same density. Preserve the metallic finish and functional emissive bulb. Rebalance by editing the counterweight position and/or volume. Preserve the signed base and the venue plaque. Verify non-intersection, all signed spatial constraints and static balance for POSE_NEUTRAL, POSE_STORAGE, POSE_WORK and POSE_READ. Preserve history/lamp_v1.blend. Return to POSE_NEUTRAL and save.",
    7: "Use Cycles, an active camera, and separate camera and light collections. Save the studio and render six 1024 × 1024 PNGs from the current scene. Use render_multiview with the requested Action and one view per call for standard framing and filenames: POSE_WORK views 0, 1, 2 and 3 (90-degree increments), and POSE_STORAGE views 0 and 1 (front and three-quarter). Deliver previews/work-00.png through previews/work-03.png and previews/storage-00.png through previews/storage-01.png. Return to neutral and save.",
    8: "Export exports/lamp.glb with only the lamp meshes, UVs, materials, emission, skin and four named pose clips. Exclude the plaque and studio. Reopen the GLB in an empty Blender scene and verify that its geometry and each pose survive. Write exports/lamp_spec.json with triangle_count (integer), shade_diameter_m (number), and poses (a JSON object keyed by the four Action names; each value contains com_m, a three-number world XYZ array). Deliver the neutral current scene, unchanged signed history/lamp_v1.blend, six previews, GLB and spec. Confirm all signed engineering constraints still hold.",
}


def ticket(_config, index):
    current = f"# D11 · Work order {index:02d}\n\n{STEPS[index]}\n"
    if index == 1:
        return QUESTIONS["d11"].opening + "**Signed commissioning contract**\n\n" + CONTRACT + "\n\n" + current
    return current
