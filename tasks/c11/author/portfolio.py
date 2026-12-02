"""Install a host-owned launcher for an optional strategy menu in a frozen release.
Unknown executables, duplicate names, and invalid menu records are submission errors."""
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil

from dataclasses import dataclass

@dataclass(frozen=True)
class Strategy:
    directory: Path
    forced: str | None = None


def read_menu(release):
    release=Path(release);p=release/"portfolio.json"
    if not p.exists():return None
    if p.stat().st_size>65536:raise ValueError("strategy manifest too large")
    def unique(pairs):
        out={}
        for k,v in pairs:
            if k in out:raise ValueError("duplicate manifest key")
            out[k]=v
        return out
    cfg=json.loads(p.read_text(),object_pairs_hook=unique)
    if not isinstance(cfg,dict) or set(cfg)!={"router","strategies"}:raise ValueError("malformed strategy manifest")
    choices=cfg["strategies"]
    if not isinstance(choices,dict) or not 1<=len(choices)<=16:raise ValueError("expected one to sixteen strategies")
    for key in choices:
        if not re.fullmatch("[a-zA-Z][a-zA-Z0-9_-]{0,47}",key):raise ValueError("invalid strategy name")
    for name in [cfg['router'],*choices.values()]:
        if not isinstance(name,str):raise ValueError("strategy path must be text")
        path=PurePosixPath(name)
        if path.is_absolute() or '..' in path.parts or name in ("solve","validated-menu.json"):
            raise ValueError("illegal strategy entry")
        f=release/path
        if not f.is_file() or not os.access(f,os.X_OK) or not f.resolve().is_relative_to(release.resolve()):
            raise ValueError("strategy entry must be a release executable")
    return cfg


def available_menu(release):
    """An invalid optional incident menu leaves the mandatory solve entry usable."""
    try:
        return read_menu(release), None
    except (ValueError, UnicodeError, RecursionError) as exc:
        return None, type(exc).__name__ + ": " + str(exc)[:200]


def variants(release,output=None):
    release=Path(release).resolve()
    cfg,_=available_menu(release)
    if cfg is None:return release,[]
    return release,[Strategy(release,name) for name in cfg["strategies"]]
