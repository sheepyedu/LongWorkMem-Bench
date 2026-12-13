"""Exercise native allocation, lifetime and concurrent symbol/cache access."""
import gc
import threading


def steady(api,c):
    x = api.Symbol("retained_coordinate")
    for i in range(c["start"],c["start"]+c["count"]):
        n = i+1
        expr = (x+n)*(x-n)
        derivative = expr.diff(x)
        if i%257==0 and derivative.subs(x,3)!=6:
            raise ArithmeticError("Incorrect derivative in lifetime workload")
    del expr,derivative
    gc.collect()
    return c["count"]


def threaded(api,c):
    start = threading.Barrier(4,timeout=10)
    outputs = [None]*4
    def participant(k):
        try:
            start.wait()
            x = api.Symbol("shared_coordinate",real=True)
            events = []
            for i in range(c["count"]):
                expr = (x+(i%13))**5
                derived = expr.diff(x)
                if i%11==0:
                    n = c["point"]
                    events.append(derived.subs(x,n)==5*(n+(i%13))**4)
                    events.append(api.ask(api.Q.real(expr)) is True)
            outputs[k] = all(events)
        except Exception:
            outputs[k] = False
    threads = [threading.Thread(target=participant,args=(i,)) for i in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return outputs
