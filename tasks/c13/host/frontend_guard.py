"""Observe staged native operations using CPython's process-wide monitoring."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace


class ReferenceMonitor:
    def __init__(self, baseline):
        monitoring=sys.monitoring
        tool=monitoring.PROFILER_ID
        self.prefix=str(baseline)+"/"
        self.active=False
        self.reference_calls=0
        self.instrumentation_changed=False
        events=monitoring.events
        mask=events.PY_START | events.PY_RESUME | events.PY_THROW | events.CALL
        owner="C13 native handover verifier"
        read_events=monitoring.get_events
        read_owner=monitoring.get_tool
        protected=tuple(getattr(monitoring,name) for name in (
            "free_tool_id","clear_tool_id","register_callback","set_events","set_local_events",
        ) if hasattr(monitoring,name))

        def monitor_call(_code, _offset, function, first_argument):
            if any(function is setter for setter in protected) and type(first_argument) is int and first_argument==tool:
                self.refuse_change()

        def audit(event, _args):
            if event in ("sys.setprofile","sys.settrace"):
                self.refuse_change()

        self.intact=lambda: not self.instrumentation_changed and read_events(tool)==mask and read_owner(tool)==owner
        monitoring.use_tool_id(tool,owner)
        for event in (events.PY_START,events.PY_RESUME,events.PY_THROW):
            monitoring.register_callback(tool,event,self.reference_event)
        monitoring.register_callback(tool,events.CALL,monitor_call)
        monitoring.set_events(tool,mask)
        sys.addaudithook(audit)

    def refuse_change(self):
        self.instrumentation_changed=True
        raise RuntimeError("Candidate attempted to alter handover instrumentation")

    def reference_event(self, code, _offset, *_args):
        if self.active and code.co_filename.startswith(self.prefix):
            self.reference_calls+=1

    def native(self, operation):
        previous=self.reference_calls
        self.active=True
        try:
            result=operation()
        finally:
            self.active=False
        if self.reference_calls!=previous or not self.intact():
            raise ValueError("Scheduled native operation used the reference or altered instrumentation")
        return result


def guarded_frontend(program, submission, build, baseline):
    namespace={"__name__":"c13_frontend_probe"}
    exec(compile(program,"<C13 public frontend>","exec"),namespace)
    guard=ReferenceMonitor(baseline)
    active_observer=None

    def switch(observer):
        nonlocal active_observer
        active_observer=observer
        guard.active=observer is not None

    namespace["sys"]=SimpleNamespace(path=sys.path,setprofile=switch,getprofile=lambda:active_observer)
    result=namespace["check"](submission,build,baseline)
    if guard.reference_calls or not guard.intact():
        result["ok"]=False
        result["host_frontend"]={
            "reference_executed":bool(guard.reference_calls),
            "instrumentation_changed":not guard.intact(),
        }
    return result


def frontend_main(program):
    result=guarded_frontend(
        program,Path("/workspace/submission"),Path("/workspace/build"),Path("/workspace/sqlglot_baseline"),
    )
    print(json.dumps(result))
    return 0 if result["ok"] else 1
