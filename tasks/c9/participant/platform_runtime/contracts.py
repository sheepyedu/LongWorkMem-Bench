"""Validate incoming messages against the owning service's published wire contracts.

Additional members travel with an envelope. A receiver validates the fields it owns and
never erases opaque partner metadata due to a schema upgrade.
"""
from dataclasses import dataclass
import json
from pathlib import Path


class WireFormatError(ValueError):
    def __init__(self, path, reason):
        self.path = path
        self.reason = reason
        super().__init__(f"{path}: {reason}")


class Vocabulary:
    def __init__(self, registry):
        self.registry = registry

    def resolve(self, descriptor):
        if isinstance(descriptor, str):
            try:
                return self.registry[descriptor]
            except KeyError:
                raise RuntimeError(f"unregistered public type {descriptor}") from None
        return descriptor

    def check(self, value, descriptor, path="$"):
        spec = self.resolve(descriptor)
        if value is None and spec.get("nullable"):
            return
        kind = spec["type"]
        if kind == "object":
            self._object(value, spec, path)
        elif kind == "array":
            self._array(value, spec, path)
        elif kind == "integer":
            self._integer(value, spec, path)
        elif kind == "string":
            self._string(value, spec, path)
        elif kind == "boolean":
            if type(value) is not bool:
                raise WireFormatError(path, "expected true or false")
        else:
            raise RuntimeError(f"unsupported schema kind {kind}")

    def _integer(self, value, spec, path):
        if type(value) is not int:
            raise WireFormatError(path, "expected integer")
        if value < spec.get("min", -(2**63)) or value > spec.get("max", 2**63 - 1):
            raise WireFormatError(path, "outside declared range")

    def _string(self, value, spec, path):
        if type(value) is not str:
            raise WireFormatError(path, "expected text")
        if not spec.get("min", 0) <= len(value.encode("utf-8")) <= spec.get("max", 65535):
            raise WireFormatError(path, "invalid encoded length")
        if not spec.get("min_chars",0) <= len(value) <= spec.get("max_chars",65535):
            raise WireFormatError(path, "invalid character count")
        if "values" in spec and value not in spec["values"]:
            raise WireFormatError(path, "unrecognized contract value")

    def _object(self, value, spec, path):
        if type(value) is not dict:
            raise WireFormatError(path, "expected object")
        for key, descriptor in spec.get("required", {}).items():
            if key not in value:
                raise WireFormatError(path + "." + key, "required member missing")
            self.check(value[key], descriptor, path + "." + key)
        for key, descriptor in spec.get("optional", {}).items():
            if key in value:
                self.check(value[key], descriptor, path + "." + key)

    def _array(self, value, spec, path):
        if type(value) is not list:
            raise WireFormatError(path, "expected array")
        if not spec.get("min", 0) <= len(value) <= spec.get("max", 1024):
            raise WireFormatError(path, "array cardinality outside contract")
        for i, item in enumerate(value):
            self.check(item, spec["items"], f"{path}[{i}]")


@dataclass(frozen=True)
class Operation:
    owner: str
    route: str
    descriptor: dict


class Registry:
    def __init__(self, directory):
        directory = Path(directory)
        self.vocabulary = Vocabulary(json.loads((directory / "types.json").read_text()))
        self.operations = {}
        for path in sorted(directory.glob("*.operation.json")):
            definition = json.loads(path.read_text())
            for route in [definition, *definition.get("related_operations", [])]:
                key = definition["owner"], route["path"]
                if key in self.operations:
                    raise RuntimeError(f"duplicate operation {key}")
                self.operations[key] = Operation(*key, route["request"])

    def validate_request(self, owner, route, request):
        operation = self.operations.get((owner, route))
        if operation:
            self.vocabulary.check(request, operation.descriptor)
