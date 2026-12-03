"""Evaluate each opening conflict against a fresh set of databases and processes."""
from argparse import ArgumentParser
from pathlib import Path
from .cluster import Cluster
from .receipts import write_receipt
from .r1_checks import f01,f02,f03


def main():
    ap=ArgumentParser()
    ap.add_argument("out",type=Path)
    ap.add_argument("--image",default="archcourt-service:dev")
    args=ap.parse_args()
    for name,check in [("F01",f01),("F02",f02),("F03",f03)]:
        with Cluster({r:args.image for r in Cluster.names}) as c:
            digest=c.docker("image","inspect","--format","{{.Id}}",args.image).stdout.strip()
            receipt=write_receipt(args.out,name,digest,check(c))
            print(name,receipt,flush=True)

if __name__=="__main__":
    main()
