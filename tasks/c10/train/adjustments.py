"""Generate bidder-owned executable invoice adjustments and independent observations."""
from . import terms as T


def program(stage,port,product,line,team):
    r=T.rng("downstream invoice provisions",stage,port,product,line,team)
    return (r.randrange(8),r.randrange(21,93),r.randrange(5,25),r.randrange(250,1150),r.randrange(2,12))


def amount(spec,units,nominal):
    kind,step,discount,threshold,period=spec
    if kind==0:return max(0,nominal-discount*(units//threshold))
    if kind==1:return nominal+discount*(units>=threshold and units%step>=period)
    if kind==2:return max(nominal,discount+period*(units//step)) if units<threshold else nominal
    if kind==3:return nominal+min(discount*period,(max(0,units-threshold)+step-1)//step)
    if kind==4:return max(0,nominal-discount) if (units//step)%period==0 else nominal
    if kind==5:return nominal+max(0,(units%threshold)-step)//period
    if kind==6:return min(nominal,discount+(units+threshold)//period)
    return nominal+discount*(units//threshold)%step


def render(name,spec):
    kind,step,discount,threshold,period=spec
    bodies=[
        f"earned = units // {threshold}\n    return max(0, nominal - {discount} * earned)",
        f"requires_sorting = units >= {threshold} and units % {step} >= {period}\n    return nominal + ({discount} if requires_sorting else 0)",
        f"if units >= {threshold}:\n        return nominal\n    lot_floor = {discount} + {period} * (units // {step})\n    return max(nominal, lot_floor)",
        f"excess = max(0, units - {threshold})\n    cover = (excess + {step-1}) // {step}\n    return nominal + min({discount*period}, cover)",
        f"cycle = (units // {step}) % {period}\n    return max(0, nominal - {discount}) if cycle == 0 else nominal",
        f"loose = units % {threshold}\n    return nominal + max(0, loose - {step}) // {period}",
        f"contract_cap = {discount} + (units + {threshold}) // {period}\n    return min(nominal, contract_cap)",
        f"lots = units // {threshold}\n    return nominal + ((lots * {discount}) % {step})"]
    return f"def adjust_{name}(units, nominal):\n    {bodies[kind]}\n"
