"""Customer acceptance on the four historical ledgers released with this desk change."""
import traceback


def check(api, directory):
    def read(name):
        return api.load_scbin(str(directory / (name + ".scbin")))

    def review_precision():
        with api.receiving_context(helios=True):
            amount = read("ledger-reading")
            return len(amount.args) == 2 and api.Rational(1, 7) in amount.args

    def standard_precision():
        with api.receiving_context():
            return isinstance(read("ledger-reading"), api.Float)

    def zero_convention():
        with api.receiving_context():
            if read("empty-order") != 1:
                return False
            with api.receiving_context(complex_review=True):
                if read("empty-order").args != (api.Integer(0), api.Integer(0)):
                    return False
            return read("empty-order") == 1

    def product_certificate():
        with api.receiving_context(complex_review=True):
            return (isinstance(read("certified-product"), api.Add)
                    and len(read("unclassified-product").args) == 1
                    and isinstance(read("unclassified-product").args[0], api.Mul))

    failures = []
    for case in (review_precision, standard_precision, zero_convention, product_certificate):
        try:
            if not case():
                raise AssertionError("Receiving desk produced an unexpected expression")
        except Exception:
            failures.append({"example": case.__name__, "trace": traceback.format_exc(limit=4)})
    return {"ok": not failures, "passed": 4 - len(failures), "failed": len(failures),
            "failures": failures}
