"""Six-hour power curves with chronological parameter selection."""
import numpy as np
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

BLOCKS = ("B0", "B1", "B2", "B3")
HEADS = ("export","ramp24","evening")
WEIGHT = {"export":.625,"ramp24":.30,"evening":.075}
PACKS = ("existing","shear","direction","sun","combined")
CONFIGS = [(window, alpha, robust, correct) for window in (56,112)
           for alpha in (2.,24.) for robust in (False,True) for correct in (False,True)]


def matrix(rows, pack):
    keys = rows[0]["features"]
    def field(name, fallback):
        return np.array([[r["features"].get(name+str(i),r["features"].get(fallback,0.))
                          for i in range(4)] for r in rows])
    wind = field("wind","wind80")
    low = field("low","wind10") if pack in ("shear","combined") else field("absent","wind10")
    speed = np.minimum(wind,15.)
    # A capped cubic response and a short piecewise-linear basis allow saturation.
    power = np.minimum(speed,12.)**3 / 1000
    basis = [speed, power, *(np.maximum(speed-k,0.) for k in (3.,6.,9.,12.)),
             low, (speed-low)*speed, field("absent","temperature")]
    if "wind0" in keys:
        phase = np.broadcast_to(np.arange(4),wind.shape)
        basis.extend([phase==i for i in (1,2,3)])
        if pack in ("shear","combined"):
            basis.append(np.minimum(field("cubic","wind80"),14.)**3 / 1000)
        if pack in ("direction","combined"):
            for direction, fallback in (("ds","direction_sin"),("dc","direction_cos")):
                d = field(direction,fallback)
                basis.extend([d,d*power])
        if pack in ("sun","combined"):
            sun = field("sun","radiation")
            basis.extend([sun,sun*speed])
    return np.stack(basis,axis=2)


def regress(x,y,alpha,robust):
    scaler=StandardScaler().fit(x)
    scaled=scaler.transform(x)
    model=Ridge(alpha=alpha).fit(scaled,y)
    if robust:
        for _ in range(2):
            error=np.abs(model.predict(scaled)-y)
            scale=max(.01,float(np.median(error))*1.5)
            model.fit(scaled,y,sample_weight=np.minimum(1.,scale/np.maximum(error,1e-9)))
    return scaler,model


def apply(pair,x):
    return pair[1].predict(pair[0].transform(x))


def coordinates(curve,x):
    blocks=np.clip(apply(curve,x.reshape(-1,x.shape[-1])).reshape(-1,4),-.08,1.2)
    return np.stack((blocks.mean(axis=1), np.maximum(0.,-np.diff(blocks).min(axis=1)),
                     blocks[:,3]-blocks[:,2]),axis=1)


def learn(x, y, blocks, config):
    window,alpha,robust,correct=config
    x,y=x[-window:],y[-window:]
    if blocks is None:
        curve=regress(x.mean(axis=1),y[:,0],alpha,robust)
    else:
        curve=regress(x.reshape(-1,x.shape[-1]),blocks[-window:].ravel(),alpha,robust)
    coords=coordinates(curve,x)
    heads=[]
    for target in y.T:
        model=regress(coords,target,alpha,robust)
        residual=target[-28:]-apply(model,coords[-28:])
        heads.append((model, .5*float(np.median(residual)) if correct else 0.))
    return curve,heads


def from_coords(heads,coords):
    return np.column_stack([apply(pair,coords)+offset for pair,offset in heads])


def select(rows,names,pack):
    rows=sorted(rows,key=lambda r:r["date"])
    x=matrix(rows,pack)
    y=np.array([[r["targets"][h] for h in names] for r in rows])
    blocks=np.array([[r["targets"][b] for b in BLOCKS] for r in rows]) if "B0" in rows[0]["targets"] else None
    weights=[WEIGHT[h] for h in names]
    # Skip three days between training and validation for meter arrival.
    losses=[]
    for config in CONFIGS:
        errors=[]
        for cut in (len(rows)-31,len(rows)-17):
            model,heads=learn(x[:cut],y[:cut],None if blocks is None else blocks[:cut],config)
            stop=slice(cut+3,cut+17)
            pred=from_coords(heads,coordinates(model,x[stop]))
            errors.append(np.average(np.abs(pred-y[stop]).mean(axis=0),weights=weights))
        losses.append(np.mean(errors))
    best=CONFIGS[int(np.argmin(losses))]
    return learn(x,y,blocks,best),best
