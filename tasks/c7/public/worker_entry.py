"""Isolated-unit launcher: communicate release initialization failures over the existing protocol."""
import importlib,runpy,sys
from pathlib import Path
from types import ModuleType

name=sys.argv[1]
def failed_apply(reason):
    def apply(*args):
        raise RuntimeError("release initialization failed: "+reason)
    return apply

try:
    module=importlib.import_module(name)
    original=module.load
except Exception as exc:
    module=ModuleType(name)
    module.load=lambda stage:None
    module.apply=failed_apply(f"{type(exc).__name__}: {exc}")
    sys.modules[name]=module
else:
    def checked_load(stage):
        module.load=original
        try:
            original(stage)
        except Exception as exc:
            module.apply=failed_apply(f"{type(exc).__name__}: {exc}")
    module.load=checked_load
runpy.run_path(str(Path(__file__).with_name("worker.py")),run_name="__main__")
