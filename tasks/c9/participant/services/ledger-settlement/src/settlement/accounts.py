"""Account path resolution keeps ownership and chart revision distinct from transport identity."""
from dataclasses import dataclass


from .chart import Account, CHART, BY_ROLE, resolve, address


def controls(rows):
    result={}
    for row in rows:
        account=resolve(row["account"])
        amount=row["signed_atoms"]
        if type(amount) is not int:raise ValueError("nonintegral journal movement")
        result[account.role]=result.get(account.role,0)+amount
    return result
