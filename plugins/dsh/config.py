"""Select one declarative API route for a benchmark run."""

from dataclasses import dataclass
import os
from pathlib import Path
import re


OFFICIAL = "deepseek-official"
MULTI_PROVIDER = "@deepseek-ai/dsh-llm-pi-ai"


@dataclass(frozen=True)
class Route:
    provider: str
    model: str
    key_env: str
    profile: dict | None = None

    @property
    def patch(self):
        if self.profile is None:
            return []
        return [{"insert": [{
            "id": "bench-api", "name": MULTI_PROVIDER,
            "config": {"providers": {self.provider: self.profile}},
        }]}]


def load_route(provider, model, path: Path | None):
    if provider == OFFICIAL and path is None:
        route = Route(provider, model, "DEEPSEEK_API_KEY")
    elif provider != OFFICIAL and path is not None:
        import yaml

        try:
            rows = yaml.safe_load(path.read_text(encoding="utf-8"))
            plugin = next(row for patch in rows for row in patch.get("insert", [])
                          if row.get("name") == MULTI_PROVIDER)
            profile = plugin["config"]["providers"][provider]
            key_env = profile["apiKeyEnv"]
            models = {entry["id"] for entry in profile["models"]}
        except (yaml.YAMLError, KeyError, TypeError, AttributeError, StopIteration) as exc:
            raise ValueError(f"Provider configuration is invalid for {provider}") from exc
        if model not in models:
            raise ValueError(f"Model {model} is not configured for {provider}")
        if not isinstance(key_env, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key_env):
            raise ValueError("apiKeyEnv must be an environment variable name")
        route = Route(provider, model, key_env, profile)
    else:
        raise ValueError("Use --providers for non-DeepSeek routes")
    if not os.environ.get(route.key_env):
        raise ValueError(f"Missing API credential in {route.key_env}")
    return route
