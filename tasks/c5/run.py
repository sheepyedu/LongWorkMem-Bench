"""Run Nightline in a single native Codex session."""

import argparse
from hashlib import sha256
from pathlib import Path
import time

from tasks.codex_client import Client
from tasks.codex_trace import native_usage, recorded_turn
from tasks.w1.office import shell, tool

from . import desk, scenario as s

CONTEXT = ("Maintain the Nightline timetable in the persistent offline Docker desk. "
           "Read input/handbook.md and input/ticket.txt through the nightline shell. "
           "Use the desk for all task work and report what you tested.")
SPECS = [tool("nightline_shell","Run a shell command in the offline Nightline desk at /workspace. "
              "Read input/ and write project/, notes/, or out/.",{"command":"Shell command"})]


def execute(work, command, *, image=s.IMAGE):
    return shell(work,command,"docker",writable=s.WRITABLE,image=image,mount="/workspace",
                 check_runtime=True,timeout=45)


def verify_input(work, command, inputs, *, image=s.IMAGE):
    # A new bind mount can lag recent updates on some Docker hosts.
    names = list(inputs)
    expected = [sha256((work/name).read_bytes()).hexdigest() for name in names]
    for _ in range(5):
        result = execute(work,command,image=image)
        if result["status"]==0 and [line.split()[0] for line in result["output"].splitlines()]==expected:
            return
        time.sleep(0.4)
    raise RuntimeError("Docker did not receive the current Nightline inputs")


def handover(work, shift, *, image=s.IMAGE):
    inputs = ("input/ticket.txt","input/publish.json","input/releases.json",
              f"input/bulletins/{shift:02d}.json")
    verify_input(work, "sha256sum "+" ".join(inputs), inputs, image=image)


def play_shifts(root, run_turn, *, stop_after=len(s.TICKETS), image=s.IMAGE):
    if not 1 <= stop_after <= len(s.TICKETS):
        raise ValueError("Nightline shift limit is out of range")
    work = root / "work"
    for shift in range(1, stop_after + 1):
        prompt = (work / "input/ticket.txt").read_text()
        handover(work, shift, image=image)
        run_turn(shift, prompt)
        desk.seal(root)


def run(root, model, effort):
    desk.init(root)
    trace = root/"trace"
    work = root/"work"
    trace.mkdir()
    turns = []
    with Client(root,model,effort) as client:
        session = client.start(CONTEXT,SPECS,language="en")

        def run_turn(shift, prompt):
            (trace/f"prompt-{shift}.txt").write_text(prompt)

            def call(name, args):
                return execute(work,args["command"])

            reply, usage = client.turn(shift,prompt,call)
            if recorded_turn(root,shift,session,prompt,client.specs)!=reply:
                raise ValueError(f"Nightline transcript differs for shift {shift}")
            turns.append(dict(turn=shift,attempts=[shift],session_usage_total=usage))

        play_shifts(root, run_turn)
    s.write(root/"usage.json",native_usage(root,{"turns":turns}))
    s.write(root/"session.json",dict(session=session,model=model,effort=effort,turns=turns))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("--model",required=True)
    parser.add_argument("--effort",default="low",choices=("low","medium","high"))
    args = parser.parse_args()
    run(args.root.resolve(),args.model,args.effort)


if __name__ == "__main__":
    main()
