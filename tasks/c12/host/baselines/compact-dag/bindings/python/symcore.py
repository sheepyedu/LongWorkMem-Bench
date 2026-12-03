from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

spec = spec_from_file_location("_compact", Path(__file__).resolve().parents[2] / "build/libsymcore.so")
extension = module_from_spec(spec)
spec.loader.exec_module(extension)
Symbol = extension.Symbol
Matrix = extension.Matrix
