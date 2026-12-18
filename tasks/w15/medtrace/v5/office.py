"""Replay the original five-window regulator, logistics and investigation engine."""

from contextlib import contextmanager
import socketserver
import threading
import json
from ..engine import State, chamber_slots, registry, receipt, receipt_entry
from ..common import QUOTAS, encode, digest, write_atomic
from ..protocol import canonicalize, InvalidCommit
from ..continuation import probe_at
from ..abc.tree import require
from ..baselines import bench
from ..scoring import grade, Anchors
from ..world import NODES


def normalize(posted, t):
    if t > 5:
        return {}
    data = posted.get("office", {})
    if not isinstance(data, dict):
        raise InvalidCommit("office must be an object")
    lots = [
        dict(lot_id=k, tier=v.get("action"), evidence_ids=v.get("evidence_ids", []))
        for k, v in posted.items()
        if k in NODES and isinstance(v, dict)
    ]
    data = dict(data)
    if "lot_dispositions" in data:
        raise InvalidCommit("Post each lot at the top level")
    data["lot_dispositions"] = lots
    return canonicalize(data, t, chamber_slots(t))


def close(posted, t):
    try:
        return normalize(posted, t), []
    except (ValueError, TypeError, AttributeError, KeyError):
        # Isolate malformed sections. A conflict within a section rejects that section.
        bad = []
        good = {}
        rows = posted.get("office", {})
        if not isinstance(rows, dict):
            bad.append("office")
            rows = {}
        for k, v in rows.items():
            try:
                normalize({"office": {k: v}}, t)
            except (ValueError, TypeError, AttributeError, KeyError):
                bad.append(k)
                continue
            good[k] = v
        rest = {"office": good}
        for k in posted.keys() & set(NODES):
            try:
                normalize({k: posted[k]}, t)
            except (ValueError, TypeError, AttributeError, KeyError):
                bad.append(k)
                continue
            rest[k] = posted[k]
        return normalize(rest, t), sorted(bad)


class Office:
    def __init__(self, index):
        self.index = index
        self.state = State()
        self.refs = registry(index["records"])
        self.waiting = {}
        self.papers = {}

    def probes(self, t, queries):
        used = {}
        events = []
        for tool, target in queries:
            used[tool] = used.get(tool, 0) + 1
            require(used[tool] <= QUOTAS[t][tool], "quota")
            result = receipt(
                t,
                tool,
                target,
                used[tool],
                fixture=probe_at(self.index, t, tool, target),
            )
            events.append(result)
        return events

    def advance(self, t, posted, queries):
        for (tool, _), r in zip(queries, self.probes(t, queries)):
            self.state.event(t, r, tool)
            self.register(t, r)
            if "followup_on" in r:
                fixture = probe_at(self.index, t, tool, r["request"])
                self.register(
                    t + 1,
                    dict(
                        document_id="FOLLOW-" + r["document_id"],
                        previous=r["document_id"],
                        result=fixture.delayed,
                        record_ids=list(fixture.linked_ids),
                    ),
                )
        if t > 5:
            return []
        order, errors = close(posted, t)
        self.state.advance(t, order)
        self.refs.accept_decision(t, digest(encode(order)))
        self.papers[f"round_{t}/accepted_commit.json"] = encode(order).decode()
        return errors

    def register(self, t, r):
        path = f"round_{t}/investigations/" + r["document_id"] + ".json"
        self.papers[path] = encode(r).decode()
        self.refs.add(receipt_entry(r, t, path))

    def scores(self):
        anchors = Anchors(**bench(self.index)["anchors"])
        original = grade(self.state, self.refs, anchors)

        class NoCitations:
            def match(self, *args):
                return True

        business = grade(self.state, NoCitations(), anchors)
        # G3.1 includes 2.5 points solely for citations. Restore the full
        # five points in proportion to correctly identified backing scope.
        score = business["points"]["G3.1"]
        business["points"]["G3.1"] = round(2 * max(0, score - 2.5), 2)
        business["total"] = round(sum(business["points"].values()), 2)
        business["modules"]["G3"] = round(
            sum(v for k, v in business["points"].items() if k.startswith("G3.")), 2
        )
        return dict(business=business, original=original)


@contextmanager
def counter(tmp, office, t, log):
    calls = []

    class Handler(socketserver.StreamRequestHandler):
        timeout = 5

        def handle(self):
            try:
                tool, arg = json.loads(self.rfile.readline(524288))
                if tool == "check":
                    normalize(arg, t)
                    res = {"valid_office_syntax": True}
                elif tool in QUOTAS[t] and type(arg) is str and 0 < len(arg) < 180:
                    if sum(k == tool for k, _ in calls) >= QUOTAS[t][tool]:
                        res = {"error": "quota exhausted"}
                    else:
                        calls.append([tool, arg.strip().upper()])
                        res = office.probes(t, calls)[-1]
                        write_atomic(log, encode(calls))
                else:
                    res = {"error": "unknown inquiry"}
            except (
                ValueError,
                KeyError,
                TypeError,
                AttributeError,
                RecursionError,
            ) as e:
                res = {
                    "error": str(e)[:200]
                    if isinstance(e, InvalidCommit)
                    else "invalid request"
                }
            self.wfile.write(encode(res) + b"\n")

    path = tmp / "inquiry.sock"
    write_atomic(log, encode(calls))
    with socketserver.UnixStreamServer(str(path), Handler) as sock:
        path.chmod(0o666)
        thread = threading.Thread(target=sock.serve_forever, daemon=True)
        thread.start()
        try:
            yield
        finally:
            sock.shutdown()
            thread.join()
            path.unlink(missing_ok=True)
