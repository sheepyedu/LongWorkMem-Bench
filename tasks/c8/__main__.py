"""Run the six SectorTwin duty shifts in one native session."""

import argparse
from pathlib import Path


def main(harness=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    if harness is None:
        parser.add_argument("--harness", choices=("claude-code", "codex"), default="claude-code",
                            help="native client for the same six-shift task")
    for key in ("dest", "images", "runtime", "releases", "cases", "admission", "field"):
        parser.add_argument("--" + key, required=True, type=Path)
    if harness != "claude-code":
        parser.add_argument("--provider", help="Codex provider endpoint")
        parser.add_argument("--effort", choices=("low","medium","high"), help="Codex reasoning effort")
    options = {k:v for k,v in vars(parser.parse_args()).items() if v is not None}
    harness = options.pop("harness", harness)
    if harness != "codex" and ("provider" in options or "effort" in options):
        parser.error("--provider and --effort apply to the Codex client")
    if harness == "codex":
        from .run import execute
    else:
        from .claude import execute
    execute(**options)


if __name__ == "__main__":
    main()
