import json
from functools import lru_cache
import _wire
from _symcore import Symbol as raw_symbol
from .linear import Matrix


def symbol_key(name, assumptions):
    if not isinstance(name, str):
        raise TypeError("symbol name must be text")
    return json.dumps({"name":name, "assumptions":assumptions}, ensure_ascii=False,
                      sort_keys=True, separators=(",", ":"))


@lru_cache(maxsize=4096)
def _atom(key):
    return raw_symbol(key)


def Symbol(name, **facts):
    return _atom(symbol_key(name, facts))


def stored_key(key):
    record = json.loads(key)
    return symbol_key(record["name"], record["assumptions"])


_wire.configure(stored_key, stored_key)


class ArchiveMatrix:
    def __init__(self, view, shape):
        self.view = view
        self.shape = shape
        self.rows, self.cols = shape

    def __getitem__(self, pos):
        row, col = pos
        if not (0 <= row < self.rows and 0 <= col < self.cols):
            raise IndexError(pos)
        return _wire.evaluate(self.view, row * self.cols + col, {})

    def xreplace(self, substitutions):
        return Matrix._wrap(_wire.evaluate(self.view, -1, substitutions))

    def subs(self, substitutions):
        return self.xreplace(substitutions)


def load_scbin(path):
    view = _wire.open(str(path))
    shape = _wire.shape(view)
    return _wire.evaluate(view, -1, {}) if shape is None else ArchiveMatrix(view, shape)


def dump_scbin(expr, path):
    _wire.dump(expr.data if isinstance(expr, Matrix) else expr, str(path))


def read_with(path, receiver):
    view = _wire.open(str(path))
    shape = _wire.shape(view)
    return _wire.restore(view, receiver) if shape is None else ArchiveMatrix(view, shape)
