"""Calibrate component response laws from dated experiment instrument readings."""

import numpy as np

METEO=("air_c","solar_wm2","wind_ms","tariff")


def factors(port,r,a,previous):
    chp=a["chp"]; split=a["heat_split"]; hp=a["hp"]
    ret=r.get("return_k",325.)
    air=r.get("air_c",5.)
    amp=r.get("LN_06.i",.04)*1000
    if port=="thermal_step":
        temp=previous["LN_06.temp"]
        wind=max(.01,r.get("wind_ms",2.))
        gap=air-temp
        return [1.,amp**2/1e4*(1+.004*(temp-20)),r.get("solar_wm2",0)/650,
                gap,gap*wind**.52,gap*abs(gap)**.25,
                ((air+273.15)**4-(temp+273.15)**4)/1e8]
    if port=="PT_B06.dv":
        return [1.,r.get("LN_06.p",0),r.get("LN_06.q",0),amp/100,
                r.get("LN_06.p",0)*(r.get("LN_06.temp",20)-20)/10]
    if port=="DP_W03.kpa":
        m=r.get("PIPE_E03.mass",3.)
        return [1.,m,m*abs(m),m**2*(ret-325)/20]
    if port=="hp_mw":
        return [1.,hp,hp*(air-5)/10,hp*(ret-325)/10,hp*(a["supply"]-.5),
                hp*(r.get("BUS_N01.vm",1.)**2-1.)]
    if port=="hp_heat":
        return [1.,hp,hp*(r.get("BUS_N01.vm",1.)**2-1.)]
    if port in ("chp_mw","chp_heat"):
        return [1.,chp,split,chp*split,(ret-325)/10,chp*(ret-325)/10]
    raise ValueError(port)


def calibrate(pairs,defaults):
    ports=("thermal_step","PT_B06.dv","DP_W03.kpa","hp_mw","hp_heat","chp_mw","chp_heat")
    commands=[]; records=[];previous=[]; edges=[]
    for plan,seq in pairs:
        first=len(records)
        for i in range(1,len(seq)):
            command=plan["controls"][i] if isinstance(plan["controls"],list) else plan["controls"]
            commands.append(defaults|command)
            records.append(seq[i]);previous.append(seq[i-1])
        edges.append((first,len(records)))
    fit={}
    for key in ports:
        meter="LN_06.temp" if key=="thermal_step" else key
        if not records or any(meter not in row for row in records):
            continue
        X=np.array([factors(key,r,a,p) for r,a,p in zip(records,commands,previous)])
        y=np.array([r[meter]-(p[meter] if key=="thermal_step" else 0.) for r,p in zip(records,previous)])
        if key=="thermal_step":
            designs=[X];observations=[y]
            for length in (4,10,20):
                for start,end in edges:
                    if end-start<length:
                        continue
                    design=np.cumsum(np.vstack((np.zeros(X.shape[1]),X[start:end])),axis=0)
                    temp=np.r_[0.,np.cumsum(y[start:end])]
                    designs.append((design[length:]-design[:-length])/np.sqrt(length))
                    observations.append((temp[length:]-temp[:-length])/np.sqrt(length))
            X=np.vstack(designs)
            y=np.concatenate(observations)
        scale=np.maximum(np.std(X,axis=0),.0005)
        scale[0]=1.
        X=X/scale
        # Ridge regularization stabilizes nearly collinear commissioning duty points.
        coeff=np.linalg.solve(X.T@X+.06*np.eye(X.shape[1]),X.T@y)/scale
        fit[key]=coeff.tolist()
    return fit


def balance_features(action,default,weather):
    """Changes in grid residual and water duty about the metered operating point."""
    pump,stroke=action["pump"],action["bypass"]
    return np.array([action["battery"]-default["battery"],
        (action["solar"]-default["solar"])*weather.get("solar_wm2",0.)/600.,
        action["flex"]-default["flex"],pump-default["pump"],stroke-default["bypass"],
        max(0.,.38-stroke),pump*pump-default["pump"]**2,stroke*stroke-default["bypass"]**2,
        pump*stroke-default["pump"]*default["bypass"],action["reactive"]-default["reactive"],
        action["feeder_share"]-default["feeder_share"]])


def balances(pairs,defaults):
    nominal={p["window_id"]:seq for p,seq in pairs if not p["controls"] and not p.get("excitation_override")}
    X=[]; Y=[]
    for p,seq in pairs:
        baseline=nominal.get(p["window_id"])
        if not baseline or not p["controls"]:
            continue
        command=p["controls"]
        for t,(a,b) in enumerate(zip(seq,baseline)):
            if p.get("excitation_override",{}).get("channel")=="load":
                continue
            u=defaults|(command[t] if isinstance(command,list) else command)
            X.append(balance_features(u,defaults,a))
            residual=lambda r:r["grid_mw"]-r["hp_mw"]+r["chp_mw"]
            Y.append([residual(a)-residual(b),a["pump_kg_s"]-b["pump_kg_s"]])
    if not X:
        return []
    X=np.asarray(X);Y=np.asarray(Y)
    scale=np.maximum(np.std(X,axis=0),.01)
    design=X/scale
    coeff=np.zeros((design.shape[1],2))
    # The water circuit sees valve stroke and available pump head. Grid
    # import sees storage and the compressor after cogeneration is subtracted.
    for j,indices in enumerate(([0,1,2,3,9,10],[3,4,5,6,7,8])):
        cols=design[:,indices]
        coeff[indices,j]=np.linalg.solve(cols.T@cols+1.5*np.eye(len(indices)),cols.T@Y[:,j])
    return (coeff/scale[:,None]).tolist()


def header_features(action,baseline,book,pulse):
    pump_change=action["pump"]-.52
    stroke_change=action["bypass"]-.42
    mass=max(3.,baseline["pump_kg_s"]+book["pump_gain"]*pump_change+book["stroke_gain"]*stroke_change)
    ret=baseline["return_k"]
    chp_heat=np.dot(book["chp_curve"],[1.,action["chp"],action["heat_split"],action["chp"]*action["heat_split"]])
    heat=chp_heat+book["hp_gain"]*action["hp"]+book["tank_gain"]*(action["tank"]-.5)
    free=ret+heat/(.004182*mass)
    cap=book["ceiling"]+book["slope"]*(action["supply"]-.5)
    return np.array([min(cap,free)+pulse,pump_change,stroke_change,max(0,.38-action["bypass"])])


def transport_design(commands,baseline,book,pulses,defaults):
    x=np.asarray([header_features(a,r,book,h)-header_features(defaults,r,book,0.)
                  for a,r,h in zip(commands,baseline,pulses)])
    terms=[]
    for width in (1.,3.,8.,18.):
        state=np.zeros(4)
        filtered=[]
        for row in x:
            state+=(1-np.exp(-1/width))*(row-state)
            filtered.append(state.copy())
        terms.append(np.asarray(filtered))
    return np.column_stack(terms)


def transport_book(pairs,defaults,pulse_at):
    from scipy.optimize import least_squares
    nominal={p["window_id"]:seq for p,seq in pairs if not p["controls"] and not p.get("excitation_override")}
    samples=[]
    for plan,seq in pairs:
        for t,r in enumerate(seq):
            a=defaults|(plan["controls"][t] if isinstance(plan["controls"],list) else plan["controls"])
            samples.append((a,r))
    chp=np.array([[1.,a["chp"],a["heat_split"],a["chp"]*a["heat_split"]] for a,r in samples])
    cg=np.linalg.lstsq(chp,[r["chp_heat"] for a,r in samples],rcond=1e-8)[0]
    hp=np.median([r["hp_heat"]/a["hp"] for a,r in samples])
    hydro=np.array([[1.,a["pump"],a["bypass"],r["air_c"]] for a,r in samples])
    mass_co=np.linalg.lstsq(hydro,[r["pump_kg_s"] for a,r in samples],rcond=1e-8)[0]
    tank=[]
    datum=[]; output=[]
    for plan,seq in pairs:
        if plan.get("excitation_override",{}).get("channel")=="temperature":
            continue
        for t in range(1,len(seq)):
            r=seq[t]; old=seq[t-1]
            a=defaults|(plan["controls"][t] if isinstance(plan["controls"],list) else plan["controls"])
            tank_mw=12*(old["tank_mwh"]-r["tank_mwh"])
            if abs(a["tank"]-.5)>.035:
                tank.append(tank_mw/(a["tank"]-.5))
            if "JUNC_H01.t" in r:
                mixed=old["return_k"]+(r["hp_heat"]+r["chp_heat"]+tank_mw)/(.004182*max(3.,old["pump_kg_s"]))
                datum.append([mixed,a["supply"]-.5,old["JUNC_H01.t"]])
                output.append(r["JUNC_H01.t"])
    if len(datum)<12:
        return {}
    free,stage,old=np.asarray(datum).T
    def error(params):
        ceiling,slope,response=params
        predicted=old+response*(np.minimum(free,ceiling+slope*stage)-old)
        return predicted-output
    solution=least_squares(error,[float(np.quantile(output,.85)),10.,.7],loss="soft_l1",
                           bounds=([320.,0.,.03],[365.,40.,1.]))
    book={"ceiling":float(solution.x[0]),"slope":float(solution.x[1]),"hp_gain":float(hp),
          "chp_curve":cg.tolist(),"pump_gain":float(mass_co[1]),"stroke_gain":float(mass_co[2]),
          "tank_gain":float(np.median(tank)) if tank else 0.}
    designs=[]; outcomes=[]
    for p,seq in pairs:
        baseline=nominal.get(p["window_id"])
        if not baseline:
            continue
        commands=[defaults|(p["controls"][t] if isinstance(p["controls"],list) else p["controls"]) for t in range(len(seq))]
        pulses=[pulse_at(p,t).get("temperature",0.) for t in range(len(seq))]
        designs.append(transport_design(commands,baseline,book,pulses,defaults))
        outcomes.extend(r["return_k"]-b["return_k"] for r,b in zip(seq,baseline))
    design=np.vstack(designs)
    scale=np.maximum(np.std(design,axis=0),.007)
    z=design/scale
    book["coeff"]=(np.linalg.solve(z.T@z+4*np.eye(z.shape[1]),z.T@np.asarray(outcomes))/scale).tolist()
    return book


def weather_book(pairs):
    return {p["window_id"]:{k:[r[k] for r in rows] for k in METEO if k in rows[0]}
            for p,rows in pairs if not p["controls"] and not p.get("excitation_override")}


def weather_ahead(book,window,start,n):
    points=book.get(window,{})
    result={}
    for key,series in points.items():
        times=np.arange(len(series))
        target=np.arange(start,start+n)
        if key in ("wind_ms","air_c"):
            def basis(t):
                angle=t*2*np.pi/288.
                return np.column_stack([np.ones(len(t)),np.sin(angle),np.cos(angle)])
            coef=np.linalg.lstsq(basis(times),series,rcond=None)[0]
            future=basis(target)@coef
        else:
            future=np.interp(target,times,series)
            extra=target>=len(series)
            slope=(series[-1]-series[-5])/4 if len(series)>=5 else 0.
            future[extra]=series[-1]+np.minimum(24,target[extra]-times[-1])*slope
            if key=="solar_wm2":
                future=np.clip(future,0,800)
        result[key]=future
    return result


def evaluate(fit,r,a,previous,zone,ct_gain):
    out={}
    instrument=dict(r)
    if ct_gain!=1. and "LN_06.p" in instrument:
        instrument["LN_06.p"]/=ct_gain
    for key,coeff in fit.items():
        value=float(np.dot(coeff,factors(key,instrument,a,previous)))
        if key=="thermal_step":
            out["LN_06.temp"]=previous["LN_06.temp"]+float(np.clip(value,-10.,10.))
        else:
            out[key]=value
    return out
