"""Keep provider credentials on the host and cache versioned GLB receipts."""

import base64
import contextlib
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import struct
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, build_opener

from tasks.w1.gateway import NoRedirect

from .blender_runtime import artifact, directory
from .scenario import PUBLIC_SEED

MAX_GLB = 256 * 1024 * 1024
MAX_REFS = 4
PROVIDERS = {
    "trellis2": ("LWM_TRELLIS2_URL", "LWM_TRELLIS2_TOKEN", "trellis2"),
    "hunyuan3d": ("LWM_HUNYUAN3D_URL", "LWM_HUNYUAN3D_TOKEN", "hunyuan3d-2.1"),
    "tripo": ("LWM_TRIPO_URL", "TRIPO_API_KEY", "v3.1-20260211"),
    "meshy": ("LWM_MESHY_URL", "MESHY_API_KEY", "meshy-7.1"),
}
TOOL_ENV = tuple(name for backend, (endpoint, token, _) in PROVIDERS.items()
                 for name in (endpoint, token, f"LWM_{backend.upper()}_MODEL"))
OPENER = build_opener(NoRedirect())


def request(url, token=None, data=None, *, limit=2 * 1024 * 1024, timeout=45):
    if urlsplit(url).scheme not in {"http", "https"}:
        raise ValueError("Provider endpoints must use HTTP or HTTPS")
    headers = {"Authorization": "Bearer " + token} if token else {}
    if data is not None:
        headers["Content-Type"] = "application/json"
    body = None if data is None else json.dumps(data).encode()
    try:
        with OPENER.open(Request(url, body, headers=headers), timeout=timeout) as response:
            content = response.read(limit + 1)
    except HTTPError as exc:
        raise RuntimeError(f"3D provider returned HTTP {exc.code}") from None
    except (URLError, TimeoutError):
        raise RuntimeError("3D provider could not be reached") from None
    if len(content) > limit:
        raise ValueError("Provider response exceeds the configured size limit")
    return content


def poll(url, token, parse, interval=3):
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        item = json.loads(request(url, token))
        state, model_url, credits = parse(item)
        if state in {"succeeded", "success"} and model_url:
            if urlsplit(model_url).scheme != "https":
                raise ValueError("The commercial provider must return an HTTPS asset URL")
            return request(model_url, limit=MAX_GLB, timeout=120), credits
        if state in {"failed", "cancelled", "canceled", "banned", "expired"}:
            raise RuntimeError(f"Generation failed with provider status {state}")
        time.sleep(interval)
    raise TimeoutError("3D provider did not finish within the polling deadline")


def tripo(prompt, seed, token, version):
    base = "https://openapi.tripo3d.ai/v3"
    response = json.loads(request(base + "/generation/text-to-model", token,
                                  {"prompt": prompt, "model": version, "model_seed": seed, "image_seed": seed,
                                   "texture_seed": seed}))
    identifier = response["data"]["task_id"]

    def extract(result):
        item = result["data"]
        output = item.get("output") or {}
        return item["status"].lower(), output.get("model_url"), item.get("credits_consumed")

    return poll(base + "/tasks/" + quote(identifier, safe=""), token, extract)


def meshy(prompt, token, version):
    if len(prompt) > 800:
        raise ValueError("Meshy accepts at most 800 prompt characters")
    endpoint = "https://api.meshy.ai/openapi/v2/text-to-3d"
    response = json.loads(request(endpoint, token, {"mode": "preview", "prompt": prompt, "ai_model": version,
                                                     "target_formats": ["glb"]}))

    def extract(item):
        return item["status"].lower(), (item.get("model_urls") or {}).get("glb"), item.get("consumed_credits")

    return poll(endpoint + "/" + quote(response["result"], safe=""), token, extract)


def valid_glb(content):
    if len(content) < 20 or len(content) > MAX_GLB:
        raise ValueError("3D provider returned an invalid-sized GLB")
    magic, version, length, chunk_size, kind = struct.unpack_from("<4sIII4s", content)
    if (magic, version, length, kind) != (b"glTF", 2, len(content), b"JSON") or not 0 < chunk_size <= length - 20:
        raise ValueError("3D provider did not return a complete GLB v2")
    document = json.loads(content[20:20 + chunk_size])
    if not document.get("meshes") or any(asset.get("uri", "").startswith(("http:", "https:")) or
                                         ("uri" in asset and not asset["uri"].startswith("data:"))
                                         for scope in ("images", "buffers") for asset in document.get(scope, [])):
        raise ValueError("The GLB must contain meshes and all its resources")
    return {"mesh_count": len(document["meshes"]), "node_count": len(document.get("nodes", []))}


def references(work, names):
    if not isinstance(names, list) or len(names) > MAX_REFS:
        raise ValueError("Provide at most four local reference views")
    results = []
    for name in names:
        if not isinstance(name, str):
            raise ValueError("Reference views must be local filenames")
        path = artifact(work, Path(name))
        if not path or path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"} or path.stat().st_size > 5 * 1024 * 1024:
            raise ValueError("Invalid reference view. Use a local image within the desk, at most 5 MiB")
        results.append(path.read_bytes())
    return results


def write_asset(path, content):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as sink:
        temporary = Path(sink.name)
        sink.write(content)
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def generate(run, backend, prompt, ref_views, *, seed=PUBLIC_SEED):
    if backend not in PROVIDERS:
        raise ValueError("No 3D foundation model is assigned")
    if not isinstance(prompt, str) or not isinstance(seed, int) or not prompt.strip() or len(prompt) > 1000:
        raise ValueError("Provide a nonempty 3D prompt of at most 1000 characters")
    work = run / "work"
    folder = directory(work, "assets")
    if folder is None:
        raise ValueError("The input asset directory is missing")
    endpoint_key, token_key, default_version = PROVIDERS[backend]
    endpoint = os.environ.get(endpoint_key)
    token = os.environ.get(token_key)
    version = os.environ.get(f"LWM_{backend.upper()}_MODEL", default_version)
    images = references(work, ref_views)
    settings = {"prompt": prompt, "seed": seed, "backend": backend, "model": version,
                "reference_sha256": [sha256(image).hexdigest() for image in images]}
    key = sha256(json.dumps(settings, sort_keys=True).encode()).hexdigest()
    receipts = run / "receipts"
    assets = receipts / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    cached = receipts / f"request-{key}.json"
    start = time.monotonic()
    cache_hit = cached.is_file()
    if cache_hit:
        record = json.loads(cached.read_bytes())
        saved = assets / (record["sha256"] + ".glb")
        if not saved.is_file() or sha256(saved.read_bytes()).hexdigest() != record["sha256"]:
            raise ValueError("Frozen generation asset has an invalid digest")
    else:
        if endpoint:
            body = settings | {"ref_views": [base64.b64encode(image).decode() for image in images]}
            content, credits = request(endpoint, token, body, limit=MAX_GLB, timeout=180), None
        elif images:
            raise ValueError("Reference views require an operator-configured 3D gateway for this backend")
        elif backend == "tripo" and token:
            content, credits = tripo(prompt, seed, token, version)
        elif backend == "meshy" and token:
            content, credits = meshy(prompt, token, version)
        else:
            raise RuntimeError(f"The assigned {backend} backend is missing operator configuration")
        metadata = valid_glb(content)
        digest = sha256(content).hexdigest()
        saved = assets / (digest + ".glb")
        if not saved.exists():
            write_asset(saved, content)
        record = {"sha256": digest, "bytes": len(content), "provider_credits": credits,
                  "generation_seconds": round(time.monotonic() - start, 3), **settings, **metadata}
        write_asset(cached, json.dumps(record, indent=2).encode() + b"\n")
    filename = record["sha256"] + ".glb"
    with contextlib.ExitStack() as stack:
        stream = stack.enter_context(saved.open("rb"))
        partial = stack.enter_context(tempfile.NamedTemporaryFile(dir=folder, delete=False))
        temporary = Path(partial.name)
        stack.callback(temporary.unlink, missing_ok=True)
        shutil.copyfileobj(stream, partial)
        partial.close()
        temporary.replace(folder / filename)
    return {key: record[key] for key in ("sha256", "bytes", "mesh_count", "node_count", "backend", "model",
                                          "provider_credits", "generation_seconds")} | {
        "cache_hit": cache_hit, "file": "assets/" + filename}
