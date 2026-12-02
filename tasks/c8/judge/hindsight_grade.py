"""Measure the privileged control using independent, forward physical projections."""

import argparse
from pathlib import Path

from ..grade import Evidence
from . import dispatch,exact,prediction


class Hindsight(Evidence):
    def projection(self,shift,cases,package=None):
        key=tuple((c["group"],c["index"]) for c in cases)
        if not hasattr(self,"forward_solves"):
            self.forward_solves={}
        if key not in self.forward_solves:
            self.forward_solves[key]=prediction.evaluate(exact.forecast,cases)
        return self.forward_solves[key]


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("root","images","runtime","cases","out"):
        parser.add_argument("--"+key,required=True,type=Path)
    ev=Hindsight(**vars(parser.parse_args()))
    for name,call in (("forecast",ev.forecasts),("history",ev.custody),("engineering",ev.delivery)):
        call()
        print(name,flush=True)
    for t in dispatch.TRIALS:
        ev.operations(t)
        print(t.name,flush=True)
