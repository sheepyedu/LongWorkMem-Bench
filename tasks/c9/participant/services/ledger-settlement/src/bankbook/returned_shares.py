from .remittance_balance import Balance, Unmatched


def apportion_return(outstanding,amount,advice):
    due={ref:-value for ref,value in outstanding.items() if value}
    if not due:
        raise Unmatched("original-transfer-already-returned",outstanding)
    if advice is None:
        if amount==sum(due.values()):
            return due
        if len(due)!=1:
            raise Unmatched("partial-return-needs-transfer-details",due)
        ref,=due
        advice={ref:amount}
    if not advice or sum(advice.values())!=amount:
        raise Unmatched("returned-transfer-total-differs",advice or {})
    for ref,part in advice.items():
        if ref not in due:
            raise Unmatched("return-outside-original-transfer",[ref])
        if not Balance(ref,due[ref],0).accepts(part):
            raise Unmatched("return-exceeds-original-transfer",[ref])
    return dict(advice)
