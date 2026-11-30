"""Customer connection to the installed appliance; logs stay on the terminal stderr."""
import json
import subprocess

class Client:
    def __init__(self,program,directory):
        self.proc=subprocess.Popen([str(program),str(directory)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    def request(self,op,**kwargs):
        self.proc.stdin.write(json.dumps(dict(op=op,**kwargs))+"\n")
        self.proc.stdin.flush()
        line=self.proc.stdout.readline()
        if not line:
            raise RuntimeError("appliance closed the inspection connection")
        return json.loads(line)
    def __enter__(self):
        return self
    def __exit__(self,*args):
        self.proc.stdin.close()
        self.proc.wait(timeout=8)
