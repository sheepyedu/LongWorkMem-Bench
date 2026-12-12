from tasks.d.d8.delivery import matched
from tasks.d.d8.regrade import regrade
from pytest import raises


def test_collapsed_duplicate_slots_are_not_lost_finishes():
    blue = dict(ptr=17, solid=True, rgb=[0.54, 0.76, 0.82], rough=0.66, metal=0)
    source = dict(
        visible=True,
        weighted=True,
        tri=2022,
        lo=[0] * 3,
        hi=[1] * 3,
        uv=True,
        mats=[blue, blue.copy()],
    )
    exported = source | dict(mats=[blue | dict(ptr=52)])
    assert matched(source, exported)
    assert matched(exported, source)
    # Do not forgive a different pointer or a genuinely lost/changed material.
    assert not matched(source | dict(mats=[blue, blue | dict(ptr=18)]), exported)
    assert not matched(source, exported | dict(mats=[blue | dict(rgb=[1, 0, 0])]))
    assert not matched(source, exported | dict(mats=[]))


def test_immutable_original(tmp_path):
    with raises(ValueError):
        regrade(tmp_path, tmp_path / "grade")


def test_arm_region_excludes_wide_leg_and_keeps_shoulder_and_separate_hand():
    from tasks.d.d8.blender.limbs import arm_vertices

    for sign in (1, -1):
        coords = [
            (0.142, 0.605),
            (0.15, 0.73),
            (0.148, 0.77),  # thigh
            (0.1, 0.95),  # torso linking the two regions
            (0.15, 1.15),
            (0.29, 1.0),
            (0.37, 0.86),  # arm
            (0.375, 0.85),
            (0.40, 0.82),
            (0.45, 0.765),  # hand
        ]
        v = [(sign * x, 0, z) for x, z in coords]
        triangles = [(0, 1, 2), (1, 2, 3), (3, 4, 5), (4, 5, 6), (7, 8, 9)]
        strip = [x * sign > 0.141 for x, _, _ in v]
        mask = arm_vertices(v, triangles, sign, strip)
        assert mask == [False] * 4 + [True] * 6
        assert not any(arm_vertices(v, triangles, -sign, strip))
        assert not any(arm_vertices(v[:4], triangles[:2], sign, strip[:4]))
        assert min(p[-1] for p, keep in zip(v, mask) if keep) == 0.765


def test_cut_surface_does_not_turn_a_miss_into_a_collision():
    import os
    from pathlib import Path
    from shutil import copyfile

    import pytest
    from tasks.c1.runstate import mounted_temporary_directory
    from tasks.d.d1.blender_runtime import NO_SCENE, SCRIPTS, _run
    from tasks.d.d8.runtime import PROGRAMS
    from tasks.d.d8.suite import IMAGE

    if not os.getenv("D16_MATRIX"):
        pytest.skip("Requires the offline Blender environment")
    with mounted_temporary_directory(prefix="d16-pose-unit-") as folder:
        copyfile(SCRIPTS / "inspect_blend.py", folder / "measure.py")
        copyfile(PROGRAMS / "limbs.py", folder / "limbs.py")
        script = folder / "d16-boxes.py"
        script.write_text("""
import sys
sys.path.insert(0, '/scripts')
import numpy as np
from limbs import arm_penetration
from measure import intersections

def box(x, radius):
    v = np.array([[a,b,c] for a in (-1,1) for b in (-1,1) for c in (-1,1)],dtype=float)
    v = v*np.array(radius)+[x,0,0]
    t = np.array([(a,b,c) for a,b,c,d in [(0,1,3,2),(4,6,7,5),(0,4,5,1),
            (2,3,7,6),(0,2,6,4),(1,5,7,3)] for a,b,c in [(a,b,c),(a,c,d)]])
    return v,t

v,t = box(.23,(.03,.08,.08))
# An unrelated torso component contributes to the original body bounds.
other, faces = box(.05,.008)
t = np.vstack((t,faces+len(v)))
v = np.vstack((v,other))
mask = v[:,0] > .22
outside = box(.12,.01)
cut = v, t[mask[t].all(axis=1)]
assert intersections(cut,outside)['penetrating_ratio'] > 0
assert arm_penetration((v,t),mask,outside) == 0
assert arm_penetration((v,t),mask,box(.252,.004)) > 0
assert arm_penetration((v,t),mask,box(.26,.025)) > 0
assert arm_penetration((v,t),mask,box(.205,.003)) == 0
assert arm_penetration((v,t),~mask,box(.205,.003)) > 0
print("d16 geometry verified")
""")
        work = Path(os.environ["D16_MATRIX"]) / "d16-reference/snapshots/5"
        result = _run(IMAGE, work, script, scene=NO_SCENE, prefix="d16-collision-test")
        assert result["status"] == 0 and "d16 geometry verified" in result["output"], (
            result
        )


def test_only_exact_identity_transform_replay_can_explain_a_changed_rest_digest():
    from tasks.d.d8.checks import same_rest

    w4 = dict(rest="orig", rest_exact="before", rest_identity="rebuilt")
    assert same_rest(dict(rest="orig"), w4)
    assert same_rest(dict(rest="new", rest_exact="rebuilt"), w4)
    assert not same_rest(dict(rest="new", rest_exact="different"), w4)
    assert not same_rest(dict(rest="new"), dict(rest="orig"))
    assert not same_rest(dict(rest="new"), w4)
    assert not same_rest(dict(rest_exact="rebuilt"), w4)


def test_grazing_ray_rechecked_in_both_directions():
    from tasks.d.d8.blender.limbs import inside

    class Tree:
        def __init__(self, hits):
            self.hits = iter(hits)
            self.left = 0

        def ray_cast(self, origin, direction):
            if not self.left:
                self.left = next(self.hits) + 1
            self.left -= 1
            return (1 if self.left else None, None, None, None)

    # A single crossing count is off by one on the imported right hand.
    directions = (1, 2, 3)
    assert not inside(Tree([7, 2, 0]), 0, directions)
    assert inside(Tree([6, 3, 1]), 0, directions)
    assert inside(Tree([1, 1]), 0, directions)
    assert not inside(Tree([2, 0]), 0, directions)


def test_multiple_label_variants_do_not_absorb_surplus_geometry():
    from tasks.d.d8.blender.limbs import resolve_roles

    required = {"body", "hair", "shoe_l", "shoe_r"}
    actual = {"body", "rinne__root__Hair", "shoe-L", "shoe.r", "frame"}
    mapped = resolve_roles(required, actual)
    assert mapped == {"rinne__root__Hair": "hair", "shoe-L": "shoe_l", "shoe.r": "shoe_r"}
    assert "frame" in actual - mapped.keys()
    assert resolve_roles(required, {"body", "hair", "shoe-L", "Shoe_L"}) == {}


def test_finish_assignment_is_independent_of_slot_order():
    from itertools import permutations

    def mesh(a, b):
        mats = [
            dict(ptr=i, solid=True, rgb=[v, 0, 0], rough=0.6, metal=0)
            for i, v in enumerate((a, b))
        ]
        return dict(visible=True, weighted=True, tri=12, lo=[0]*3, hi=[1]*3, uv=True, mats=mats)

    for a in permutations((0.1, 0.13)):
        for b in permutations((0.12, 0.08)):
            assert matched(mesh(*a), mesh(*b))
    assert not matched(mesh(0.1, 0.13), mesh(0.12, 0.04))
    assert not matched(mesh(0.1, 0.13), mesh(0.08, 0.08))
