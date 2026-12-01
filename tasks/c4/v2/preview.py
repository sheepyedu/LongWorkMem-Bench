"""Start a local review of the public desk or a selected, frozen release."""

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import tempfile

from . import scenario as desk


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=int(os.getenv("PORT", "8134")))
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument("--edition", choices=["2", "3", "3.1", "4"], default="2")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        if args.snapshot:
            site = args.snapshot.resolve(strict=True)
        else:
            work = Path(tmp) / "work"
            if args.edition == "4":
                from ..v4 import scenario as watch

                watch.setup(work)
            elif args.edition in ("3", "3.1"):
                from ..v3 import scenario as atlas

                atlas.setup(work)
            else:
                desk.setup(work)
            site = work / "project"
        if (
            not (site / "index.html").is_file()
            or not (site / "port/kiosk.html").is_file()
        ):
            parser.error("Expected a dispatch desk with a kiosk")
        handler = partial(SimpleHTTPRequestHandler, directory=str(site))
        with ThreadingHTTPServer((args.bind, args.port), handler) as server:
            print(
                f"Harbour Arcade on {args.bind}:{server.server_port}; kiosk at /port/kiosk.html",
                flush=True,
            )
            server.serve_forever()


if __name__ == "__main__":
    main()
