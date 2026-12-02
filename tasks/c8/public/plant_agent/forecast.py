"""Last-observation forecast used at the start of commissioning."""


def predict(station_meta, obs_history, intervention_plan):
    """Forecast clean physical channels, in archive units, for each future tick.

    The history ends immediately before the first intervention. It can contain
    missing values and maintenance flags. The order in station_meta['channels']
    is the requested order in the returned table. Historical and future sites
    can have different physical channel lists. Discrete alarms use offsets into
    the returned trajectory, starting at zero. An empty list means no alarm is
    anticipated. The desk also accepts a sequence of keyed channel dictionaries.
    """
    channels = station_meta["channels"]
    last = obs_history[-1] if obs_history else {}
    values = [last.get(key) for key in channels]
    return {"channels":list(channels),
            "rows":[values.copy() for _ in range(intervention_plan["steps"])],
            "field_events":[]}
