"""Offline view and shape metrics for inspecting frozen Blender evidence."""

import argparse
import json
import math
from pathlib import Path


def chamfer(first, second):
    """Return mean symmetric squared surface distance in square meters."""
    if not first or not second:
        return None

    def distances(left, right):
        return sum(min(math.dist(a, b) ** 2 for b in right) for a in left) / len(left)

    return (distances(first, second) + distances(second, first)) / 2


def betti(cat):
    # Every connected component of a closed orientable surface has Betti-2=1.
    meshes = list(cat.get("meshes", {}).values())
    if not meshes or any(mesh.get("nonmanifold", 1) or mesh.get("inconsistent", 1) for mesh in meshes):
        return None
    surfaces = sum(mesh["components"] for mesh in meshes)
    loops = 2 * surfaces - sum(mesh["euler"] for mesh in meshes)
    return [surfaces, loops, surfaces]


def betti_distance(first, second):
    if first is None or second is None:
        return None
    return sum(abs(a - b) for a, b in zip(first, second)) / max(1, sum(first), sum(second))


def render_similarity(first, second, model_path, architecture):
    import torch
    from PIL import Image
    from transformers import AutoImageProcessor, AutoModel

    images = [Image.open(file).convert("RGB") for file in (*first, *second)]
    processor = AutoImageProcessor.from_pretrained(model_path, local_files_only=True)
    model = AutoModel.from_pretrained(model_path, local_files_only=True).eval()
    inputs = processor(images=images, return_tensors="pt")
    with torch.inference_mode():
        if architecture == "siglip2":
            embeddings = model.get_image_features(**inputs)
            if hasattr(embeddings, "pooler_output"):
                embeddings = embeddings.pooler_output
        else:
            output = model(**inputs)
            embeddings = output.pooler_output
            if embeddings is None:
                embeddings = output.last_hidden_state[:, 0]
        embeddings = torch.nn.functional.normalize(embeddings, dim=-1)
        scores = (embeddings[:len(first)] * embeddings[len(first):]).sum(dim=-1).tolist()
    return {"mean_cosine": sum(scores) / len(scores), "by_view": scores}


def cloud_similarity(first, second, provider, checkpoint):
    """Use a local Uni3D encoder adapter supplied with the matching weights."""
    from importlib import import_module

    module, name = provider.split(":", 1)
    encode = getattr(import_module(module), name)
    left, right = encode(first, checkpoint), encode(second, checkpoint)
    magnitudes = math.hypot(*left) * math.hypot(*right)
    return sum(a * b for a, b in zip(left, right, strict=True)) / magnitudes if magnitudes else None


def reviewed_rubric(path):
    """Read a structured blind visual evaluation receipt produced off-line."""
    fields = ("anatomy", "style", "materials", "pose", "silhouette", "presentation")
    if path is None:
        return None
    receipt = json.loads(path.read_bytes())
    values = receipt["scores"]
    if (set(values) != set(fields) or any(type(value) not in (int, float) or not 1 <= value <= 5
                                        for value in values.values()) or not receipt.get("judge")):
        raise ValueError("A blind rubric needs the reviewing model or panel and six 1–5 scores")
    return {"judge": receipt["judge"], "scores": values,
            "mean": sum(values.values()) / len(values)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path, help="Blender scene report from the submitted scene")
    parser.add_argument("second", type=Path, help="Blender scene report from the challenge reference")
    parser.add_argument("--id", default="cat__root")
    parser.add_argument("--first-views", type=Path)
    parser.add_argument("--second-views", type=Path)
    parser.add_argument("--siglip2", type=Path)
    parser.add_argument("--dinov3", type=Path)
    parser.add_argument("--uni3d-encoder", help="Installed module:encode callable")
    parser.add_argument("--uni3d-weights", type=Path)
    parser.add_argument("--judge-receipt", type=Path)
    args = parser.parse_args()

    def asset(path):
        report = json.loads(path.read_bytes())
        return report.get("result", report)["cats"][args.id]

    def views(folder):
        return [folder / f"view-{angle:02d}.png" for angle in range(8)]

    first, second = asset(args.first), asset(args.second)
    result = {"chamfer_m2": chamfer(first.get("cloud"), second.get("cloud")),
              "betti_normalized_l1": betti_distance(betti(first), betti(second)),
              "siglip2": None, "dinov3": None, "uni3d": None, "visual_rubric": reviewed_rubric(args.judge_receipt)}
    for architecture in ("siglip2", "dinov3"):
        model = getattr(args, architecture)
        if model:
            if not args.first_views or not args.second_views:
                parser.error("Image metrics require both standard turntable directories")
            result[architecture] = render_similarity(views(args.first_views), views(args.second_views), model,
                                                     architecture)
    if args.uni3d_encoder or args.uni3d_weights:
        if not args.uni3d_encoder or not args.uni3d_weights or not first.get("cloud") or not second.get("cloud"):
            parser.error("Uni3D requires both point clouds, an installed encoder and its local checkpoint")
        result["uni3d"] = cloud_similarity(first["cloud"], second["cloud"], args.uni3d_encoder, args.uni3d_weights)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
