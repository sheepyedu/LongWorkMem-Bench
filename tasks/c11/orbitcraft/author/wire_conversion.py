"""Convert a parsed public flight table into the host physical representation."""
from .missions import Mission
from ..public.starter.wire import load


def from_wire(p):
    m = load(p)
    return Mission(
        m.horizon,
        m.attendance,
        m.fleet,
        m.stations,
        m.jobs,
        m.arcs,
        m.solar,
        m.closures,
        m.locked,
        m.cancelled,
        m.incident,
        m.prior,
    )
