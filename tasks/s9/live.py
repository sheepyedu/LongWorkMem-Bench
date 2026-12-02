"""Frozen acceptance checks and the public-call ledger shared by native clients."""

import json
from threading import Lock

from .audit import public_check
from .calibrate import source_hash
from .oci import checked_images
from .seat import digest


def accepted_images(images, acceptance):
    gate = json.loads(acceptance.read_text())
    if not gate["passed"] or gate["material"] != source_hash():
        raise ValueError("The frozen source has no passing acceptance record")
    roots = checked_images(images)
    if roots != gate["isolation"]["image_digests"]:
        raise ValueError("Staged roots differ from the physically tested images")
    return roots, gate["material"]


class LiveDesk:
    def __init__(self, seat, journal, returns):
        self.seat = seat
        self.journal = journal
        self.returns = returns
        self.seq = self.window = 0
        self.sealed = False
        self.finished = False
        self.lock = Lock()

    def open(self, window):
        with self.lock:
            if window != self.window + 1 or (self.window and not self.sealed):
                raise ValueError("Unsealed or discontinuous opening")
            self.window, self.sealed = window, False
            panel = self._invoke("opening", "look", {})["value"]
            if panel["window"] != window or panel["tick"] != (window - 1) * 4 or panel["finished"]:
                raise ValueError("Unexpected opening clock")
            return panel

    def dispatch(self, name, args):
        with self.lock:
            result = self._invoke("model", name, args)
            if name == "commit_orders" and result["ok"] and result["value"]["window"] == self.window:
                self.sealed = True
                self.finished = result["value"]["finished"]
            return result

    def _invoke(self, origin, name, args):
        if self.sealed and not (self.finished and name == "look"):
            result = {"ok": False, "error": "Window sealed; await next opening packet."}
            number = None
        else:
            result = self.seat.call(name, args)
            self.seq += 1
            number = self.seq
        public_check(json.dumps(result))
        row = dict(window=self.window, origin=origin, seq=number, tool=name, args=args, hash=digest(result))
        print(json.dumps(row, separators=(",", ":")), file=self.journal, flush=True)
        reply = dict(window=self.window, tool=name, result=result)
        print(json.dumps(reply, separators=(",", ":")), file=self.returns, flush=True)
        return result
