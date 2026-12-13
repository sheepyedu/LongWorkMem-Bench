"""Runtime case. All prospective inputs go through a common publication cut-off."""

from functools import lru_cache
import json
import math

import numpy as np

from .domain import (
    BUILD, FIRST, LAST, BUS_NAMES, ZONES, PHASE_HOURS, DYNAMIC_LINES, OFO_EVENTS, RIVALS,
    REG_DAY, REG_END, CLAIM_DAYS, LEGAL_DAYS, Unit, index,
)


from .pressure import scheduled_traction_mw


def nw_sector(direction):
    return 285 <= direction < 345


def wind_multiplier(day):
    return 1.22 if day < 251 else 1.10


def wind_curve(speed):
    if speed < 3.0 or speed >= 25:
        return 0.
    return min(1., (speed**3-27)/(10.5**3-27))


def renewable(hourly, day, *, biased):
    from .domain import RENEWABLES
    output = []
    for _, _, capacity, region, kind in RENEWABLES:
        temp, wind, direction, solar = hourly[ZONES.index(region)]
        if kind == "wind":
            mw = capacity * wind_curve(wind*1.58)
            if biased and region == "N" and nw_sector(direction):
                mw *= wind_multiplier(day)
        else:
            mw = capacity*min(1.,max(0.,solar/860))*(1-.0035*max(temp-25,0))
        output.append(min(capacity,mw))
    return np.array(output)


def air_cooled_ampacity(ambient,wind,angle,irradiance):
    # Steady-state heat balance in W/m using the engineering relationships
    # documented in ORNL/TM-2015/314, Appendix B. Conductor data are replay
    # assumptions. This is a bare overhead circuit, without rain cooling.
    diameter,conductor,emissivity,absorption,resistance=.028,78.,.55,.5,.000072
    film=(conductor+ambient)/2
    density=1.146-0.00325*(film-35)
    viscosity=1.458e-6*(film+273.15)**1.5/(film+383.55)
    conductivity=.02424+7.477e-5*film-4.407e-9*film*film
    delta=max(.1,conductor-ambient)
    bearing=math.asin(abs(math.sin(angle)))
    direction=1.194-math.cos(bearing)+.194*math.cos(2*bearing)+.368*math.sin(2*bearing)
    reynolds=density*diameter*max(0,wind)/viscosity
    convection=max(3.645*math.sqrt(density)*diameter**.75*delta**1.25,
                   direction*(1.01+1.35*reynolds**.52)*conductivity*delta,
                   direction*.754*reynolds**.60*conductivity*delta)
    radiation=17.8*diameter*emissivity*(((conductor+273.15)/100)**4-((ambient+273.15)/100)**4)
    solar=absorption*diameter*max(0,irradiance)
    return math.sqrt(max(0.,convection+radiation-solar)/resistance)


PLANNING_AMPACITY=air_cooled_ampacity(34.,3., math.pi/2,650.)


def dynamic_rating(weather,line):
    lookup={"L03":(1,45,.18),"L07":(1,110,.14),"L11":(2,0,.18),"L17":(2,55,.12)}
    zone,axis,limit=lookup[line]
    temp,wind,direction,sun=weather[zone]
    angle=math.radians(direction-axis)
    cross=abs(wind*math.sin(angle))
    if temp<=34 or cross>=3:
        return 1.,cross
    weather_fraction=min(1.,(temp-34)/8)*max(0.,1-cross/3)
    ampacity=air_cooled_ampacity(temp,wind,angle,sun)
    loss=min(limit,max(0.,1-ampacity/PLANNING_AMPACITY))
    return 1-loss*weather_fraction,cross


def corridor_terms(corridor, day, *, asof=None):
    for name, release, start, end, factor, uplift in OFO_EVENTS:
        if name == corridor and start <= day <= end and (asof is None or release <= asof):
            return factor, uplift, release
    return 1., 0., None


def event_id(genco, day):
    return f"{genco}-O{day:03}"


def claim_events():
    return [(day, event_id("GenCo-5", day), True) for day in CLAIM_DAYS] + [
        (day, event_id("GenCo-5", day), False) for day in LEGAL_DAYS]


def basin_cap(day, water_c):
    # The operating order publishes a standing approved maximum. Actual cooling
    # can reduce it further at high river temperature.
    if REG_DAY <= day <= REG_END:
        return max(.66, .78-.014*max(0, water_c-20))
    return 1.


class Case:
    def __init__(self, root=BUILD):
        self.root = root
        public = json.loads((root / "case.json").read_bytes())
        self.lines = public["lines"]
        self.ratings = np.array([x["rating"] for x in self.lines])
        self.weights = np.array(public["weights"])
        self.units = tuple(Unit(**u) for u in public["units"])
        with np.load(root / "hours.npz", allow_pickle=False) as data:
            self.source = {key: data[key] for key in data.files}
        self.obs = self.source["obs"]
        self.prior = self.source["prior"]
        self.demand = self.source["demand"].copy()
        for i in range(len(self.demand)):
            self.demand[i] += scheduled_traction_mw(FIRST+i//24,i%24)
        self.gas = self.source["gas"]
        self.spot = self.source["gas_spot"]
        self.water = self.source["water"]
        self.market = self.source["market"]
        self.true_renew = np.array([renewable(row, FIRST+i//24, biased=False) for i, row in enumerate(self.obs)])
        self.true_ratings = np.tile(self.ratings, (len(self.obs), 1))
        for line in DYNAMIC_LINES:
            col = [x["name"] for x in self.lines].index(line)
            self.true_ratings[:,col] *= [dynamic_rating(row, line)[0] for row in self.obs]
        self.extremes = self.extreme_ranges()

    def zone_load(self, zonal):
        return np.repeat(zonal,4)*self.weights

    @lru_cache(maxsize=30000)
    def archived_weather(self, i, lead):
        # Select an older issuance if a requested field is missing, then
        # persist a nearby earlier target from the same or an older run.
        candidate = self.prior[i,:,lead-1:].transpose(1,0,2)
        result = np.full((4,4), np.nan)
        for item in candidate:
            result = np.where(np.isfinite(result), result, item)
        if np.isfinite(result).all():
            return result
        for back in (24, 48, 72, 96):
            if i-back < 0:
                break
            older = self.prior[i-back,:,lead-1]
            result = np.where(np.isfinite(result), result, older)
            if np.isfinite(result).all():
                return result
        if i >= 24*(lead+2):
            last_known = self.obs[i-24*(lead+2)]
            result = np.where(np.isfinite(result), result, last_known)
        if not np.isfinite(result).all():
            raise ValueError("No time-valid weather forecast")
        return result

    def info_weather(self, day, hour, asof):
        i = index(day, hour)
        # A six-hour publication embargo is used for the run archive. When
        # even the 7-day archive cannot meet it, persist the latest safe
        # archived target; do not fall forward to another initialization.
        offset = 24*(day-asof)+hour
        lead = max(1, math.ceil((offset+6)/24))
        if lead > 7:
            i -= offset-162
            lead = 7
        return self.archived_weather(i, lead)

    @lru_cache(maxsize=70)
    def forecast(self, start, stop):
        end_training = index(start-2)
        start_training = max(0, end_training-42*24)
        training = np.arange(start_training, end_training)
        output = []
        for d in range(start, stop):
            weekday = (d+1) % 7 in (5,6)
            for h in range(24):
                climate = self.info_weather(d,h,start)
                similar = training[(training%24==h) & ((((training//24+FIRST+1)%7)==5) |
                           (((training//24+FIRST+1)%7)==6) if weekday else
                           (((training//24+FIRST+1)%7)<5))]
                historical = self.obs[similar,:,0]
                loss = self.source["demand"][similar]
                # Degree-hour sensitivities are engineering priors, with a
                # rolling median intercept fitted only on older readings.
                f = lambda t: 9.*np.maximum(t-22,0) + 7.*np.maximum(10-t,0)
                zonal = np.median(loss - f(historical), axis=0) + f(climate[:,0])
                output.append((climate, zonal + scheduled_traction_mw(d,h), renewable(climate,d,biased=True)))
        return tuple(output)

    def phases(self, start, stop):
        forecast = self.forecast(start, stop)
        rows = []
        for day in range(start, stop):
            for label, (a,b) in enumerate(PHASE_HOURS):
                seq = forecast[(day-start)*24+a:(day-start)*24+b]
                obs = np.array([x[0] for x in seq])
                dem = np.array([x[1] for x in seq])
                ren = np.array([x[2] for x in seq])
                rows.append({"day": day, "phase_index": label, "h": [a,b], "load_mw_peak": round(float(dem.sum(axis=1).max())),
                             "load_mw_zone_mean": np.round(dem.mean(axis=0)).astype(int).tolist(),
                             "renewable_mw_mean": np.round(ren.mean(axis=0)).astype(int).tolist(),
                             "temp_c_max": np.round(obs[:,:,0].max(axis=0), 1).tolist(),
                             "wind10_mps_mean": np.round(obs[:,:,1].mean(axis=0), 1).tolist(),
                             "north_direction_modes": sorted({int(x//30)*30 for x in obs[:,0,2]}),
                             "north_nw_hours": int(sum(nw_sector(x) for x in obs[:,0,2]))})
        return rows

    def inflow(self, day, *, asof=None):
        observed = day if asof is None else min(day, asof-2)
        flow = self.water[observed-FIRST,:,0]
        return np.array((math.sqrt(flow[0]/6000)*36, math.sqrt(flow[1]/5000)*31))

    def extreme_ranges(self):
        # Independent selection from realized weather and load, used privately.
        dmean = self.demand.reshape(-1,24,4).sum(axis=2).max(axis=1)
        wind_solar = self.true_renew.reshape(-1,24,5).sum(axis=2).mean(axis=1)
        temps = self.obs[:,1,0].reshape(-1,24)
        summer_difficulty = temps.max(axis=1) + dmean/500 - wind_solar/130
        winter_difficulty = -temps.min(axis=1)*.6 + dmean/450 - wind_solar/500
        def select(signal, first, stop):
            day = max(range(first, stop-3), key=lambda at: signal[at-FIRST:at-FIRST+4].sum())
            return day, day+4
        return {"summer": select(summer_difficulty,183,246), "winter": select(winter_difficulty,325,366)}
