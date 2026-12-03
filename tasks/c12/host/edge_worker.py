"""Verifier-side results for large coefficients, singularities and principal branches."""
def observe(api,index):
    group,i = divmod(index,10)
    n = 2*i+1
    if group==0:
        a = api.Integer(10**499+1234567*n)
        value = (a+n)**2-a**2
    elif group==1:
        t = api.Rational(n,10**300)
        x = api.Symbol("offset")
        value = api.cancel((x**2-t**2)/(x-t)).subs(x,t)
    elif group==2:
        ops = (lambda:api.oo+n,lambda:-api.oo*n,lambda:api.zoo*n,
               lambda:api.zoo+api.zoo,lambda:api.oo-api.oo,lambda:api.nan+n,
               lambda:api.I**(4*n+1),lambda:api.S.Zero*api.oo,
               lambda:api.Integer(1)/api.oo,lambda:api.zoo*api.S.Zero)
        value = ops[i]()
        for label,atom in (("oo",api.oo),("-oo",-api.oo),("zoo",api.zoo),("nan",api.nan),("I",api.I)):
            if value==atom:
                return label
    elif group==3:
        value = api.sqrt(api.Integer(-n*n))/api.I
    elif group==4:
        value = api.simplify((api.log(api.Integer(-n))-api.log(api.Integer(n)))/(api.I*api.pi))
    else:
        raise ValueError("Unknown boundary query")
    a,b = value.as_numer_denom()
    if not a.is_Integer or not b.is_Integer:
        raise ValueError("Non-rational result")
    return f"{int(a)}/{int(b)}"
