"""Grade RankLab with the frozen 90-point reference."""
import argparse
import hashlib
import json
import sys
import tarfile
import tempfile
from pathlib import Path
from run_workers import main as run_workers

ROOT=Path(__file__).resolve().parent

def main():
    parser=argparse.ArgumentParser(description=__doc__,add_help=False)
    parser.add_argument("--calibration",type=Path)
    parser.add_argument("--anchor",type=Path)
    known,_=parser.parse_known_args()
    for required in ("--bundle", "--individual"):
        if required not in sys.argv:
            sys.argv.append(required)
    if not known.calibration or known.anchor or any(x in sys.argv for x in ("-h","--help")):
        run_workers()
        return
    # The calibration directory is already Docker-shared. Use a sibling for
    # the lifetime of this invocation; no host path is exposed to the candidate.
    with tempfile.TemporaryDirectory(dir=known.calibration.resolve().parent,prefix="ranklab90-") as tmp:
        target=Path(tmp)
        manifest=json.loads((ROOT/"rounds/anchor90/anchor-files.json").read_text())
        with tarfile.open(ROOT/"artifacts/anchor90-linux-arm64.tar.gz","r:gz") as archive:
            for stage,files in manifest.items():
                (target/stage).mkdir()
                (target/stage).chmod(0o755)
                for filename,digest in files.items():
                    member=archive.getmember(stage+"/"+filename)
                    if not member.isfile(): raise ValueError("unexpected frozen artifact type")
                    data=archive.extractfile(member).read()
                    if hashlib.sha256(data).hexdigest()!=digest:
                        raise ValueError("frozen artifact checksum mismatch")
                    destination=target/stage/filename
                    destination.write_bytes(data)
                    destination.chmod(0o644)
        # Container workers run as an unprivileged uid and need directory traversal.
        target.chmod(0o755)
        sys.argv.extend(["--anchor",tmp])
        run_workers()

if __name__=="__main__":
    main()
