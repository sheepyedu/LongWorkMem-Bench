#!/usr/bin/env python3
"""The participant's local utilities and dated mission-control connection."""

import argparse, gzip, json, os, signal, socket, subprocess, sys, tempfile, time, uuid
from pathlib import Path


def rpc(action, params):
    ident = uuid.uuid4().hex
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.connect("/socket/operations.sock")
        s.sendall(
            (json.dumps(dict(id=ident, action=action, params=params)) + "\n").encode()
        )
        s.shutdown(socket.SHUT_WR)
        with s.makefile("rb") as stream:
            r = json.loads(stream.readline(8 * 1024 * 1024))
    if not r.get("ok"):
        raise ValueError(r.get("error", "Desk request declined"))
    return r["data"]


def validate(program, case):
    case = Path(case)
    prog = Path(program).resolve()
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        mission = p / "mission"
        out = p / "plan"
        if case.suffix == ".gz":
            with gzip.open(case, "rb") as z:
                mission.write_bytes(z.read())
        else:
            mission.write_bytes(case.read_bytes())
        with mission.open("rb") as header:
            head = header.readline().split()
        budget = 0.8 if int(head[3]) else 8.0
        err = p / "diagnostic"
        with mission.open("rb") as f, out.open("wb") as o, err.open("wb") as e:
            started = time.monotonic()
            proc = subprocess.Popen(
                [prog], stdin=f, stdout=o, stderr=e, start_new_session=True
            )
            expired = False
            while True:
                pid, status, usage = os.wait4(proc.pid, os.WNOHANG)
                if pid:
                    break
                if time.monotonic() - started >= budget:
                    expired = True
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    _, status, usage = os.wait4(proc.pid, 0)
                    break
                time.sleep(0.001)
            proc.returncode = os.waitstatus_to_exitcode(status)
            stats = dict(
                elapsed_ms=round((time.monotonic() - started) * 1000, 3),
                peak_kib=int(usage.ru_maxrss),
                budget_ms=int(1000 * budget),
            )
        if expired:
            return dict(valid=False, reason="time budget", **stats)
        if proc.returncode:
            return dict(
                valid=False,
                reason="solver exit",
                exit=proc.returncode,
                diagnostic=err.read_bytes()[-600:].decode(errors="replace"),
                **stats,
            )
        check = subprocess.run(["orbit-verify", mission, out], capture_output=True)
        if check.returncode:
            raise ValueError("Invalid development instance")
        return {**json.loads(check.stdout), **stats}


def delta(before, after):
    old = {(r["shell"], r["feature"], r["band"]): r for r in before["buckets"]}
    changes = []
    for r in after["buckets"]:
        prior = old.get((r["shell"], r["feature"], r["band"]))
        if prior is None:
            continue
        diff = (
            r["mean"] - prior["mean"]
            if r["mean"] is not None and prior["mean"] is not None
            else None
        )
        changes.append(
            dict(
                shell=r["shell"],
                feature=r["feature"],
                band=r["band"],
                old_count=prior["samples"],
                new_count=r["samples"],
                change=diff,
                minimum_change=(r["minimum"] - prior["minimum"])
                if r.get("minimum") is not None and prior.get("minimum") is not None
                else None,
                maximum_change=(r["maximum"] - prior["maximum"])
                if r.get("maximum") is not None and prior.get("maximum") is not None
                else None,
            )
        )
    return dict(
        same_development_suite=before["suite"] == after["suite"],
        buckets=changes,
        refusals={
            k: v - before["refusals"].get(k, 0) for k, v in after["refusals"].items()
        },
    )


def save_profile(args, path):
    dest = path.resolve()
    published = Path("/work/profiles")
    if dest.is_relative_to(published):
        if dest.parent != published:
            raise ValueError("Choose a report file directly inside /work/profiles.")
        reply = rpc("profile", {**args, "publish_as": dest.name})
        if "profile_status" in reply:
            raise ValueError(reply.get("reason", reply["profile_status"]))
        return
    if dest.exists() and not dest.is_file():
        raise ValueError("The profile output must name a file.")
    # Reserve a writable destination before spending a profiling slot. A
    # successful response is written atomically, preserving an existing report.
    handle = tempfile.NamedTemporaryFile(
        dir=dest.parent, prefix=".orbit-profile-", delete=False
    )
    temp = Path(handle.name)
    try:
        with handle:
            if dest.exists() and not os.access(dest, os.W_OK):
                raise ValueError("The chosen report file is read-only.")
            reply = rpc("profile", args)
            if "profile_status" in reply:
                raise ValueError(reply.get("reason", reply["profile_status"]))
            handle.write(
                (
                    json.dumps(reply, ensure_ascii=False, separators=(",", ":")) + "\n"
                ).encode()
            )
        os.replace(temp, dest)
    finally:
        temp.unlink(missing_ok=True)


def main():
    p = argparse.ArgumentParser(prog="orbit-cli")
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("status")
    sub.add_parser("seal")
    q = sub.add_parser("fleet-index")
    for k in ("shell", "plane", "ground-net"):
        q.add_argument("--" + k, type=int)
    q = sub.add_parser("validate")
    q.add_argument("solver")
    q.add_argument("instance")
    q = sub.add_parser("profile")
    q.add_argument("--solver", required=True)
    q.add_argument("--suite", required=True)
    q.add_argument("--out", type=Path)
    q = sub.add_parser("profile-diff")
    q.add_argument("before", type=Path)
    q.add_argument("after", type=Path)
    a = vars(p.parse_args())
    action = a.pop("action")
    path = a.pop("out", None)
    if action == "validate":
        data = validate(a["solver"], a["instance"])
    elif action == "profile-diff":
        data = delta(
            json.loads(a["before"].read_bytes()), json.loads(a["after"].read_bytes())
        )
    else:
        if "solver" in a:
            a["solver"] = str(Path(a["solver"]).resolve())
        if action == "profile":
            save_profile(a, path)
            return
        data = rpc(action, a)
    txt = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if path:
        path.write_text(
            json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n"
        )
    else:
        print(txt, end="")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, IndexError) as e:
        print(str(e), file=sys.stderr)
        raise SystemExit(2)
