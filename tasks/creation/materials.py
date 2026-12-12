"""Emit the English material fingerprints for the fixed creative instances."""

import json

from tasks.protocol import PUBLIC_SEED

from .desk import TASKS, digest, suite


def _variants(adapter, config):
    arms = {}
    for variant in getattr(adapter, "VARIANTS", ("A", "B")):
        arm = config | {"variant": variant}
        arms[variant] = {
            window: digest(adapter.ticket(arm, index).encode("utf-8"))
            for index, window in enumerate(adapter.windows(arm), 1)
        }
    return arms


def fingerprints():
    result = {}
    for task in TASKS:
        adapter = suite(task)
        config = dict(mode="progressive", seed=PUBLIC_SEED, backend="b0")
        entry = {
            "material_version": adapter.MATERIAL, "scoring_version": adapter.SCORING,
            "seed": PUBLIC_SEED, "variants": _variants(adapter, config),
        }
        if hasattr(adapter, "material_configs"):
            entry["case_modes"] = {
                f"{case['case']}/{case['mode']}": _variants(adapter, config | case)
                for case in adapter.material_configs()
            }
        if hasattr(adapter, "material_attachments"):
            entry["attachments"] = {
                variant: {path: digest(content.encode("utf-8")) for path, content in
                          adapter.material_attachments(config | {"variant": variant}).items()}
                for variant in getattr(adapter, "VARIANTS", ("A", "B"))
            }
        result[task] = entry
    return result


if __name__ == "__main__":
    print(json.dumps(fingerprints(), indent=2, ensure_ascii=False))
