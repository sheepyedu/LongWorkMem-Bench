"""Decoupled supply-temperature and voltage loops used by the opening desk."""

import math


def bound(x, lower=0., upper=1.):
    return min(max(x,lower),upper)


class Controller:
    def __init__(self):
        self.integral = 0.
        self.previous = None
        self.unchanged = 0

    def step(self, obs, station_meta, policy_ctx):
        """Return normalized actuator positions, once per five-minute tick.

        This controller expects the duty engineer to take over when telemetry
        quality changes. An unattended release must implement its own fallback.
        Storage signs are positive for delivery into the district. A command at
        0.5 idles either store. The compressor command requests heat output.
        CHP load and heat split are independently adjustable within their ranges.
        The desk supplies tariff in currency/MWh and water temperature in kelvin.
        """
        key = station_meta.get("control_meter","return_k")
        ret, stamp = obs[key], obs["tick"]
        if not math.isfinite(ret):
            raise ValueError("manual transfer required for missing thermal measurement")
        if self.previous is not None:
            old_stamp, old_ret = self.previous
            if stamp<=old_stamp:
                raise ValueError("manual transfer required after station clock reversal")
            if abs(ret-old_ret)>station_meta.get("max_return_slew_k",2.8)*(stamp-old_stamp):
                raise ValueError("manual transfer required after transmitter excursion")
            self.unchanged = self.unchanged+1 if ret==old_ret else 0
            if self.unchanged>=8:
                raise ValueError("manual transfer required for frozen transmitter")
        self.previous = stamp, ret
        error = (327.5-ret)/20
        self.integral = bound(self.integral+error/20,-0.3,0.3)
        local_voltage = obs.get("BUS_N01.vm",1.)
        tariff = obs.get("tariff",75)
        return {"chp":bound(0.48+(tariff-75)/500,0.3,0.78),"heat_split":0.53,
                "hp":bound(0.51+0.19*error+0.09*self.integral),"solar":0.93,
                "reactive":bound(0.50+1.2*(1-local_voltage)),
                "battery":0.56 if tariff>110 else 0.48,"tank":0.5,
                "pump":0.52,"bypass":0.42,"supply":0.5,"flex":0.0,"feeder_share":0.50}
