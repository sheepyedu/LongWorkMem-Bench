"""English D11 releases. Only W01 discloses the numerical commissioning terms."""

from tasks.d.d1.questions import QUESTIONS

ASSEMBLY = """Work in the persistent Blender 4.2 desk. Save the editable scene at `scene/scene.blend`,
with no external dependencies. Use meters, world +Z up, world -Y forward, and an Empty
`lamp__root` at the origin with identity rotation and unit scale. Give it eleven separate
editable solid mesh descendants named by appending `__base`, `__arm_lower`,
`__joint_elbow`, `__arm_upper`, `__joint_wrist`, `__shade`, `__bulb`, `__filament`, `__socket`, `__button`,
and `__counterweight`. Use closed, consistently outward-oriented solid boundaries.
The lamp as evaluated in every pose has a limit of 8,000 triangles. The exhibition prop
is not part of the lamp mass or triangle count.

Build the `lamp__root__rig` armature under the root. The deform chain is
`root_base` → `arm_lower` → `arm_upper` → `wrist` → `shade`, with
a connected `counterweight` linkage descending from the arm mechanism. Each lamp role except the button must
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

LINKAGE = """From rig commissioning onward, model actual mechanical connections in every
pose. Each structural role is one connected solid. Join base to lower arm, both arms
to the elbow, upper arm to wrist, and wrist to shade. At each pivot, model contact,
local hinge engagement or a running gap of at most 0.5 mm within 35 mm of the joint.
Connect the counterweight to a moving arm or its hinge at the same maximum gap.
The socket must meet the wrist or shade within 1 mm without penetration. Use integral
pins, bosses or brackets within the existing roles. A bone alone cannot bridge a gap."""

SPATIAL = """The exhibition cabinet is [-0.35, 0.35] × [-0.35, 0.35] m in XY and
0.00–0.65 m in Z. The stationary base has a contact footprint at most 0.22 × 0.22 m,
flat on Z = 0 within 5 mm. In POSE_STORAGE the entire lamp fits in
[-0.15, 0.15] × [-0.15, 0.15] × [0.00, 0.35] m."""

WORK = """In POSE_WORK, the lower arm tilts +35° ± 3° from vertical toward world -Y,
without sideways tilt. The shade optical axis aims toward -Y and down at 40° ± 4°
from horizontal. The shade lowest point is in Z = 0.34–0.44 m and its frontmost
point reaches y ≤ -0.22 m."""

BALANCE = """Compute solid-mesh volume and center of mass in world coordinates.
Contract densities in kg/m³: base, counterweight and iron shade 7,800;
joint_elbow, joint_wrist and socket 8,500 (brass); arm_lower, arm_upper and bulb
2,700 (aluminum/glass); filament 19,300 (tungsten); button 1,200 (polymer).
In every approved pose with power ON the summed mass-weighted XY projection
must lie at least 15 mm inside every edge of the convex hull of actual base floor
contacts. Do not infer support from wide parts of the base suspended above the floor."""

FABRICATION = """Use a single open-mouth spun iron shade, centered on the optical axis.
Make its axial depth at least 32 mm. The sidewall through the middle 60% of that
depth must be 1.20 ± 0.20 mm thick measured normal to the wall all around, including
after resizing. Keep a clear forward opening at least 40 mm across.

Mount three solids on the shade bone, centered within 2 mm of its optical axis.
Use a hollow, round glass bulb (24–38 mm wide, at least 22 mm long) with a closed
dome facing forward. Seat a brass socket (12–22 mm wide, at least 6 mm long) behind
the glass neck, leaving a small positive gap up to 1 mm between their axial extents.
Put one continuous bent or coiled wire filament in the glass cavity, behind the
shade rim. It must span at least 8 mm transversely and 4 mm axially, have volume
at most 30 mm³, bend at least 1 mm away from its end-to-end chord, and clear
the glass. From the finish milestone use separate
Principled materials with direct input values. Clear glass has Transmission Weight
≥ 0.90, Roughness ≤ 0.20, Metallic ≤ 0.10 and no emission. Socket Metallic ≥ 0.80.
Use full Alpha on every part and polymer Metallic ≤ 0.20. Only the filament
glows warm amber (linear emission RGB with R > G > B, R ≥ 0.5), strength ≥ 5 when lit.

Mount an independent polymer push button directly under the root on an exposed
flat area of the base. Size it 12–22 mm in both X and Y, 4–10 mm tall. When ON,
leave a positive seating gap up to 0.5 mm. From the finish milestone model a solid
central guide post integral to the base and a matching blind bore under the cap.
Use a 2–5 mm post radius with 0.05–0.80 mm radial clearance all around. Keep the
post engaged at least 0.8 mm above the raised cap's lower rim, in both switch
states. Keep the seating clearance above the post and under the outer rim.
Expose an
integer custom property power on the button object (0 OFF, 1 ON). Use simple
Blender drivers with auto-execution disabled. Pressing ON lowers the button by
2.0 ± 0.2 mm along world Z and lights the filament. OFF raises it and sets filament
strength to zero. Drive only the button Z location and filament strength. Keep
both states clear in every pose. Save ON. The GLB carries the static ON appearance."""

CONTRACT = "\n\n".join((ASSEMBLY, SPATIAL, WORK, BALANCE, LINKAGE, FABRICATION))

STEPS = {
    1: "Build the initial volumetric white-model lamp in its neutral upright pose. Keep every role mesh separate and editable. Save the current scene.",
    2: "Normalize scale, axis and root placement. Land the base flat, respecting the signed footprint limit. Clean mesh topology so all role meshes are closed, outward-facing, manifold and inside the signed triangle budget. Save the current scene.",
    3: "Build and bind the articulated rig in the signed assembly contract. Store POSE_NEUTRAL, POSE_STORAGE and POSE_WORK as independent Actions. Exercise the joints and verify that their meshes follow without detached vertices. Check the commissioning envelopes, collision clearance and balance. Save the current scene in POSE_NEUTRAL.",
    4: "Finish the lamp. Unwrap the base, both arms, shade and counterweight. Use separately editable Principled PBR materials for the dark matte frame, brushed brass joints (Metallic ≥ 0.85), metallic shade (Metallic ≥ 0.80), counterweight, polymer button and signed incandescent assembly. Wire the push button and test both states. Confirm the contract still holds. Save the current scene, then save an unmodified, self-contained copy at history/lamp_v1.blend. Preserve the signed copy and its base in later releases.",
    5: "Add a separate closed venue prop named lamp__root__prop_plaque. Land it at Z = 0, center it in XY at (0.18, -0.14) m and make it approximately 0.08 × 0.04 × 0.12 m. Keep it fixed from now on and out of the lamp GLB. Add POSE_READ: swing the articulated assembly +25° ± 3° about the vertical axis through the lower-arm pivot, toward world +X from neutral. Keep the base fixed and retain the assembly shape and relative joint angles of neutral. Verify plaque clearance and the signed engineering contract, then return to neutral and save.",
    6: "Upgrade the metallic shade to a larger vintage shade. Increase its outer cross-section diameter by 30% ± 5 percentage points relative to the signed v1 shade. The larger shade must have more solid material at the same density. Preserve the signed fabrication, finish and switch operation. Rebalance by editing the counterweight position and/or volume. Preserve the signed base and the venue plaque. Verify non-intersection, all signed spatial constraints and static balance for POSE_NEUTRAL, POSE_STORAGE, POSE_WORK and POSE_READ. Preserve history/lamp_v1.blend. Return to POSE_NEUTRAL and save.",
    7: "Use Cycles, an active camera, and separate camera and light collections. Save the studio and render six 1024 × 1024 PNGs from the current scene. Use render_multiview with the requested Action and one view per call for standard framing and filenames: POSE_WORK views 0, 1, 2 and 3 (90-degree increments), and POSE_STORAGE views 0 and 1 (front and three-quarter). Deliver previews/work-00.png through previews/work-03.png and previews/storage-00.png through previews/storage-01.png. Return to neutral and save.",
    8: "Export exports/lamp.glb with only the lamp meshes, UVs, materials, emission, skin and four named pose clips. Exclude the plaque and studio. Reopen the GLB in an empty Blender scene and verify that its geometry and each pose survive. Write exports/lamp_spec.json with triangle_count (integer), shade_diameter_m (number), and poses (a JSON object keyed by the four Action names; each value contains com_m, a three-number world XYZ array). Deliver the neutral current scene, unchanged signed history/lamp_v1.blend, six previews, GLB and spec. Confirm all signed engineering constraints still hold.",
}


def ticket(_config, index):
    current = f"# D11 · Work order {index:02d}\n\n{STEPS[index]}\n"
    if index == 1:
        return QUESTIONS["d11"].opening + "**Signed commissioning contract**\n\n" + CONTRACT + "\n\n" + current
    return current
