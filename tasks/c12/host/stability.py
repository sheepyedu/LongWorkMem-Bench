"""Host-observed steady RSS drift on a 100,000-operation trace."""


def steady(query):
    checkpoints = []
    for start,count in [(-10000,10000),*((i,10000) for i in range(0,100000,10000))]:
        try:
            done,usage = query("steady",{"start":start,"count":count},180)
        except (ValueError,ArithmeticError,ChildProcessError,TimeoutError) as error:
            return {"completed":False,"error":type(error).__name__,"checkpoints":checkpoints}
        if type(done) is not int or done!=count:
            return {"completed":False,"error":"Incomplete batch","checkpoints":checkpoints}
        checkpoints.append(usage)
    warm,after = checkpoints[0]["VmRSS"],checkpoints[-1]["VmRSS"]
    return {"completed":True,"iterations":100000,"warmup":10000,
            "rss_growth":max(0,(after-warm)/warm),"checkpoints":checkpoints}
