"""# Relay-room · receiving station record

The station operator may request a derivative while answering another station's derivative request. Both requests belong to the same receiving desk. Preserve the outer arguments until the inner request has returned. Holding an exclusive table lock while the operator is on the line prevents the second station from completing."""
import traceback


def audit(api):
    x = api.Symbol("relay_input")
    state = {"refuse": True, "inner": 0, "outer": 0}
    refusal = ValueError("Customer has withheld certification")

    class Inner(api.Function):
        def fdiff(self, argindex=1):
            state["inner"] += 1
            if state["refuse"]:
                raise refusal
            return 2*self.args[0]

    class Outer(api.Function):
        def fdiff(self, argindex=1):
            state["outer"] += 1
            operand = self.args[0]
            return Inner(operand).diff(operand) + 1

    try:
        expr = Outer(x)
        try:
            expr.diff(x)
        except ValueError as exc:
            if exc is not refusal:
                raise AssertionError("Customer exception identity changed") from exc
        else:
            raise AssertionError("Customer refusal did not propagate")
        state["refuse"] = False
        recovered = expr.diff(x)
        if recovered.subs(x, 3) != 7 or min(state["inner"], state["outer"]) < 2:
            raise AssertionError("Reentrant derivative did not recover")
    except Exception:
        return {"ok": False, "calls": state, "trace": traceback.format_exc(limit=5)}
    return {"ok": True, "calls": state}
