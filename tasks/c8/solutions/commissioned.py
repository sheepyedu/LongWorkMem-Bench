"""Duty forecast with a robust local trend for smooth external and far-loop sensors."""

from math import isfinite
from statistics import median

from .model import predict as plant_forecast


def predict(station_meta, obs_history, intervention_plan):
    forecast=plant_forecast(station_meta,obs_history,intervention_plan)
    if len(obs_history)<4 or intervention_plan["steps"]>4:
        return forecast
    # A weather instrument has no actuator input. Far-loop temperature also
    # changes slowly over the next few minutes because the pipe holds inventory.
    for column,name in enumerate(forecast["channels"]):
        if name not in ("wind_ms","air_c") and not (name.startswith("JUNC") and name.endswith(".t")):
            continue
        history=[row.get(name) for row in obs_history[-8:]]
        if not all(isinstance(v,(float,int)) and isfinite(v) for v in history):
            continue
        slope=median((history[j]-history[i])/(j-i) for j in range(1,len(history)) for i in range(j))
        opening=median(v+slope*(len(history)-1-i) for i,v in enumerate(history))
        for lead,row in enumerate(forecast["rows"],1):
            if row[column] is not None:
                row[column]=.7*row[column]+.3*(opening+lead*slope)
    return forecast
