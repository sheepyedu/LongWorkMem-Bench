"""Versioned Signal Atlas orders with explicit accessibility and history semantics."""

from tasks.protocol import C4_ATLAS_CLARIFIED
from . import scenario
from .scenario import HERE, IMAGE, SEED, WRITABLE, setup, write

VERSION = C4_ATLAS_CLARIFIED
ORDERS = list(scenario.ORDERS)
ORDERS[1] += " Expose Manifest as an accessible region named Manifest, with a visible heading, list and total."
ORDERS[8] += (
    " From a working draft the first Previous edition may show the newest publication"
    " or the one immediately before it. From a viewed publication it moves back exactly"
    " one edition when possible. Compare complete voyage JSON values recursively:"
    " object member order is immaterial, array order and values are significant,"
    " including fields supplied by partners."
)
ORDERS = tuple(ORDERS)


def release(work, turn):
    return scenario.release(work, turn, orders=ORDERS)
