from fractions import Fraction


CATEGORIES=("new_business","departed_business","volume","value_per_movement")


def split(before_count,before_amount,after_count,after_amount):
    effects=dict.fromkeys(CATEGORIES,Fraction(0))
    if not before_count:
        effects["new_business"]=Fraction(after_amount)
    elif not after_count:
        effects["departed_business"]=Fraction(-before_amount)
    else:
        previous=Fraction(before_amount,before_count)
        current=Fraction(after_amount,after_count)
        # Midpoint decomposition is invariant under swapping the comparison periods.
        effects["volume"]=(previous+current)*(after_count-before_count)/2
        effects["value_per_movement"]=(current-previous)*(after_count+before_count)/2
    if sum(effects.values())!=after_amount-before_amount:
        raise ArithmeticError("comparison does not account for the signed change")
    return effects


def display(effects,delta):
    # Allocate fractional accounting atoms in descending remainder order. The
    # fixed category order breaks ties without depending on query iteration order.
    atoms={key:value.numerator//value.denominator for key,value in effects.items()}
    remainder=delta-sum(atoms.values())
    if remainder<0 or remainder>len(effects):
        raise ArithmeticError("cannot reconcile fractional effects to the signed change")
    priority=sorted(effects,key=lambda key: (-(effects[key]-atoms[key]),CATEGORIES.index(key)))
    for key in priority[:remainder]:
        atoms[key]+=1
    return atoms
