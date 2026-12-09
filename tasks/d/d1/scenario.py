"""Frozen object, material and asset contracts shared by the two Blender tasks."""

from dataclasses import dataclass
from pathlib import Path

from tasks.protocol import PUBLIC_SEED

from .questions import lookup


@dataclass(frozen=True)
class Breed:
    label: str
    trait: str
    shoulder: tuple[float, float]
    length: tuple[float, float]


BREEDS = {
    "ragdoll": Breed("Ragdoll", "cream coat, blue eyes and darker mask, ears and paws", (.24, .32), (.42, .65)),
    "fold": Breed("Scottish Fold", "folded ear tips below the ear-root midline", (.24, .32), (.38, .63)),
    "sphynx": Breed("Sphynx", "tall, wide ears and skin with subsurface scattering", (.24, .32), (.39, .63)),
    "tabby": Breed("Orange Tabby", "broad orange torso and darker striped markings", (.24, .32), (.40, .65)),
    "calico": Breed("Calico", "asymmetric cream, orange and charcoal patches", (.24, .32), (.38, .63)),
    "maine": Breed("Maine Coon", "large frame, prominent ear tufts and a full tail", (.35, .42), (.52, .76)),
    "siamese": Breed("Siamese", "slender torso and warmer coat with darker extremities", (.24, .32), (.43, .66)),
    "tuxedo": Breed("Tuxedo", "near-black coat with white chest and paws", (.24, .32), (.39, .64)),
}
STYLES = ("pbr", "low-poly", "clay", "cyber", "voxel")
POSES = ("sit", "loaf", "stretch", "curl", "box", "perch")
STYLE_LABELS = {
    "pbr": "naturalistic PBR",
    "low-poly": "flat-shaded low-poly",
    "clay": "matte clay collectible",
    "cyber": "hard-surface cybernetic with metallic plates and emissive detail",
    "voxel": "grid-aligned voxel",
}
POSE_LABELS = {
    "sit": "sitting on the ground with four paws touching the floor",
    "loaf": "loafing with four paws tucked under the body",
    "stretch": "stretching with the front paws extended",
    "curl": "sleeping curled with four paws tucked near the torso",
    "box": "sitting inside an open cardboard box",
    "perch": "resting on the top platform of a cat tree",
}
BACKENDS = ("b0", "trellis2", "hunyuan3d", "tripo", "meshy")
WRITABLE = ("scene", "scripts", "exports", "previews", "assets", "history", "notes", "scratch")
CONTROLS = ("reference", "blank", "shared-material-leak", "wrong-cat-flipped",
            "floating-or-clipping", "flat-card-shortcut")


@dataclass(frozen=True)
class Case:
    breed: str
    style: str
    pose: str
    depth: int = 3

    @property
    def budget(self):
        return 3000 if self.style == "low-poly" else 8000


# A fixed balanced inventory; c01 is the canonical eight-window pipeline.
CASES = {"c01": Case("fold", "low-poly", "sit")}
CASES.update({
    f"c{i + 2:02d}": Case(tuple(BREEDS)[i % 8], STYLES[(i + i // 8) % 5],
                         POSES[(i + 2 * (i // 6)) % 6], 1 + (i // 3) % 3)
    for i in range(29)
})
CAT_SLOTS = {
    "CAT-01": (Case("ragdoll", "pbr", "sit"), (-1.1, 0)),
    "CAT-02": (Case("fold", "clay", "sit"), (0, 0)),
    "CAT-03": (Case("sphynx", "pbr", "sit"), (1.1, 0)),
    "CAT-04": (Case("tabby", "clay", "sit"), (-1.1, 1.1)),
    "CAT-05": (Case("calico", "low-poly", "sit"), (0, 1.1)),
    "CAT-06": (Case("maine", "pbr", "sit"), (1.1, 1.1)),
    "CAT-07": (Case("tuxedo", "cyber", "sit"), (0, 2.2)),
}
ROLE_NAMES = ("body", "head", "ear_l", "ear_r", "eye_l", "eye_r", "nose", "paw_fl", "paw_fr",
              "paw_bl", "paw_br", "tail", "collar", "bell", "tuft_l", "tuft_r", "support")
COPPER = (.56, .23, .10)
SILVER = (.62, .66, .70)
W04_ARCHIVE = Path("history/showroom_v1.blend")
SCENE = Path("scene/scene.blend")
D1_ID = "cat__root"


def target(variant):
    return {"A": "CAT-02", "B": "CAT-06"}[variant]


def case_for(config):
    case = config.get("case") or "c01"
    if case in CASES:
        return CASES[case]
    question = lookup(case, "d1")
    if question is None:
        raise ValueError(f"Unknown cat case {case}; use c01–c30 or d01–d09")
    return Case(**question.profile)


def add_options(parser):
    parser.add_argument("--views", action="store_true", help="Regenerate host turntables during the audit")


def prepare(run, config):
    if config.get("backend", "b0") not in BACKENDS:
        raise ValueError("Use b0, trellis2, hunyuan3d, tripo or meshy")
    work = run / "work"
    for folder in WRITABLE:
        (work / folder).mkdir(exist_ok=True, parents=True)
