"""Observe an incoming expression under its selected receiving contexts."""
import base64
from pathlib import Path
from tempfile import TemporaryDirectory


def evaluate(api,c):
    n,d = c["fraction"]
    k = c["mantissa"]
    a,b = c["names"]

    def make():
        if "archive" in c:
            with TemporaryDirectory() as tmp:
                path = Path(tmp)/"input.scbin"
                path.write_bytes(base64.b64decode(c["archive"],validate=True))
                return api.load_scbin(str(path))
        if c["expr"]=="mixed":
            atoms = (api.Float(api.Rational(k,8),precision=73),api.Rational(n,d))
            return api.Add(*(atoms[::-1] if c["reverse"] else atoms))
        if c["expr"]=="power":
            return api.Pow(api.Integer(0),api.Integer(0))
        positive = {"real":True,"positive":True}
        x = api.Symbol(a,**positive)
        y = api.Symbol(b,**(positive if c["certified"] else {}))
        return api.log(api.Mul(x,y))

    def observe():
        value = make()
        if c["expr"]=="mixed":
            return [isinstance(value,api.Float),len(value.args),
                    api.Rational(n,d) in value.args,
                    value == api.Float(api.Rational(k,8)+api.Rational(n,d),precision=73)]
        if c["expr"]=="power":
            return [value == 1, value.args == (api.Integer(0),api.Integer(0))]
        return [isinstance(value,api.Add),len(value.args),
                len(value.args)==1 and isinstance(value.args[0],api.Mul)]

    with api.receiving_context(**c["context"]):
        before = observe()
        class DeskClosed(Exception):
            pass
        try:
            with api.receiving_context(**c["nested"]):
                try:
                    make()
                except Exception:
                    pass
                raise DeskClosed()
        except DeskClosed:
            pass
        return [before,observe()]
