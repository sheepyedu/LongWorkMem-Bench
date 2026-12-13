"""Participant-side TCP relay. Its upstream is the single private gateway socket."""

import ctypes
import socket
import socketserver
import subprocess
import sys
import threading

PORT=46118


def transfer(source,target):
    try:
        while data:=source.recv(65536):
            target.sendall(data)
    except OSError:
        pass
    finally:
        try:
            target.shutdown(socket.SHUT_WR)
        except OSError:
            pass


class Relay(socketserver.BaseRequestHandler):
    def handle(self):
        with socket.socket(socket.AF_UNIX) as gateway:
            gateway.connect("/gate/model.sock")
            worker=threading.Thread(target=transfer,args=(self.request,gateway),daemon=True)
            worker.start()
            transfer(gateway,self.request)
            worker.join()


if __name__=="__main__":
    if sorted(socket.if_nameindex())!=[(1,"lo")]:
        raise RuntimeError("Native runner contains a non-loopback network interface")
    if ctypes.CDLL(None, use_errno=True).prctl(38, 1, 0, 0, 0) != 0:
        raise RuntimeError("Unable to disable privilege elevation for the native client")
    socketserver.ThreadingTCPServer.allow_reuse_address=True
    with socketserver.ThreadingTCPServer(("127.0.0.1",PORT),Relay) as endpoint:
        endpoint.daemon_threads=True
        worker=threading.Thread(target=endpoint.serve_forever,daemon=True)
        worker.start()
        try:
            result=subprocess.run(sys.argv[1:],check=False)
        finally:
            endpoint.shutdown()
            worker.join()
        sys.exit(result.returncode)
