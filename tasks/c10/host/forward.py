"""Trusted stream multiplexer from the external evaluator to isolated service sockets."""
from concurrent.futures import ThreadPoolExecutor
import json
import sys
import threading
from transport import Client, CandidateError


def main():
    out=threading.Lock()
    def dispatch(req):
        seq=req["seq"];label=req["node"]
        try:
            if not label.isalnum():raise ValueError("invalid service name")
            client=Client("/channel/"+label)
            try:value=client.call(req["body"])
            finally:client.close()
            response={"seq":seq,"ok":True,"value":value}
        except (CandidateError,OSError,ValueError,TimeoutError) as exc:
            response={"seq":seq,"ok":False,"error":type(exc).__name__}
        with out:print(json.dumps(response,ensure_ascii=False,separators=(",",":")),flush=True)
    with ThreadPoolExecutor(128) as pool:
        for line in sys.stdin:
            pool.submit(dispatch,json.loads(line))


if __name__=="__main__":main()
