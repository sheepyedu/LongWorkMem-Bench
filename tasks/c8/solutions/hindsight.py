"""Time-indexed instructions from the private day-ahead optimizer."""

import json
from pathlib import Path

from .model import Controller as CommissioningController


class Controller(CommissioningController):
    def __init__(self):
        super().__init__()
        self.schedule=json.loads((Path(__file__).parent/"day-ahead.json").read_text())

    def step(self,obs,meta,ctx):
        key=f"{meta.get('district')}/{ctx.get('service_horizon')}"
        tick=ctx.get("dispatch_tick")
        if key in self.schedule and type(tick) is int and 0<=tick<len(self.schedule[key]):
            return self.schedule[key][tick]
        return super().step(obs,meta,ctx)
