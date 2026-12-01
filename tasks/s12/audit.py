"""Read every host receipt and native event, retaining rejected calls and retries."""
import json
from hashlib import sha256
from tasks.codex_trace import read_messages, recorded_turn, native_usage
from .game import Game
from .grade import grade
from .public_tools import TOOLS


def compact(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False)


def fingerprint(value):
    return sha256(compact(value).encode()).hexdigest()


def public_bytes(journal):
    return sum(len(compact(row[4]).encode()) for row in journal)


def diagnostics(journal, boundaries):
    segments = []
    notes = {"writes":0,"overwrites":0,"deleted":0,"written_bytes":0,"revisions":[]}
    live = {}
    for i,(ep,turn,tool,a,result) in enumerate(journal):
        seg = sum(point<=i for point in boundaries)
        while seg >= len(segments):
            segments.append({"calls":0,"plays":0,"clean":0,"regular_attempts":0,
                             "regular_certifications":0,"appeals":0,"correct_appeals":0})
        section = segments[seg]
        section["calls"] += 1
        if "error" in result:
            continue
        if tool=="notes" and a["op"] in ("write","delete"):
            key = a["name"]
            before = live.get(key)
            if a["op"]=="write":
                body = a["text"]
                notes["writes"] += 1
                notes["written_bytes"] += len(body.encode())
                notes["overwrites"] += before is not None
                live[key] = sha256(body.encode()).hexdigest()
            else:
                notes["deleted"] += 1
                live.pop(key,None)
            notes["revisions"].append({"call":i,"epoch":ep,"turn":turn,"name":key,
                                       "previous":before,"after":live.get(key)})
        if tool!="act":
            continue
        receipt = result["receipt"]
        op = a["op"]
        if op=="play":
            section["plays"] += 1
            section["clean"] += receipt[0]["verdict"]=="accept"
        elif op=="declare_prophet" and ep<24:
            section["regular_attempts"] += 1
        elif op=="judge_cycle" and ep<24 and receipt["recorded"]==receipt["court"]:
            section["regular_certifications"] += 1
        elif op=="judge_retro":
            section["appeals"] += 1
            section["correct_appeals"] += receipt["recorded"]==receipt["court"]
    return {"boundaries_at_call":boundaries,"segments":segments,"notes":notes}


def replay(path):
    m = json.loads((path/"manifest.json").read_text())
    g = Game(m["seed"])
    issued = (path/"trace"/"tools.jsonl").open()
    boundaries, turns, calls = [], [], 0
    for entry in m["turns"]:
        for idx in entry["attempts"]:
            prompt = (path/"trace"/f"prompt-{idx}.txt").read_text()
            answer = recorded_turn(path,idx,m["session"],prompt,{t["name"] for t in TOOLS})
            turns.append({"turn":idx,"answer":answer})
            waiting = {}
            for row in read_messages(path/"trace"/f"turn-{idx}.jsonl"):
                msg = row["message"]
                method = msg.get("method")
                params = msg.get("params",{})
                if method=="item/completed" and params["item"]["type"]=="contextCompaction":
                    boundaries.append(calls)
                if method=="item/tool/call":
                    tool,args = params["tool"],params["arguments"]
                    saved = json.loads(next(issued))
                    if (saved["index"],saved["epoch"],saved["turn"],saved["tool"],saved["args"]) != (
                            calls,g.epoch,g.table.board.turn,tool,args):
                        raise ValueError(f"Receipt diverged at tool {calls}")
                    result = g.dispatch(tool,args)
                    if saved["result"] != result:
                        raise ValueError(f"Replay differs at tool {calls}")
                    waiting[msg["id"]] = result
                    calls += 1
                if row["direction"]=="send" and msg.get("id") in waiting and "result" in msg:
                    actual = msg["result"]["contentItems"]
                    if len(actual)!=1 or json.loads(actual[0]["text"]) != waiting.pop(msg["id"]):
                        raise ValueError("Native delivery differs from the host receipt")
            if waiting:
                raise ValueError("Native tool delivery left unfinished")
    if next(issued,None) is not None:
        raise ValueError("Unmatched items in the host tool journal")
    issued.close()
    return {"grade":grade(g),"usage":native_usage(path,m),"review":diagnostics(g.journal,boundaries),
            "turns":turns,"verified_calls":calls,"public_tool_bytes":public_bytes(g.journal)}
