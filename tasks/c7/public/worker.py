"""Binary socket transport. Request = JSON line and a packed input frame."""
import json, socket, sys, time
import numpy as np
backend = __import__(sys.argv[1])
stage = int(sys.argv[2])
backend.load(stage)
conn=socket.socket(socket.AF_UNIX)
for _ in range(1200):
    try:
        conn.connect("/channel/engine")
        break
    except (FileNotFoundError,ConnectionRefusedError): time.sleep(.05)
else: raise TimeoutError("judge socket unavailable")
with conn, conn.makefile("rb") as stream:
    while line:=stream.readline(65536):
        try:
            msg=json.loads(line)
            dt=np.dtype(msg["dtype"])
            h,w=msg["shape"]
            if msg.get("mapped"):
                a=np.memmap("/frames/frame.bin",mode="r",dtype=dt,shape=(h,w))
            else:
                data=stream.read(h*w*dt.itemsize)
                a=np.frombuffer(data,dtype=dt).reshape(h,w)
            if msg.get("view")=="flip": a=a[::-1,::-1]
            if msg.get("view")=="sub": a=a[:,1::2]
            output=backend.apply(stage,a,msg)
            contiguous=np.ascontiguousarray(output)
            conn.sendall(json.dumps([list(contiguous.shape),contiguous.dtype.str]).encode()+b"\n")
            conn.sendall(memoryview(contiguous).cast("B"))
        except Exception as exc:
            conn.sendall(json.dumps({"error":repr(exc)}).encode()+b"\n")

# The host snapshots the cgroup after the judge closes its endpoint.
import signal
signal.pause()
