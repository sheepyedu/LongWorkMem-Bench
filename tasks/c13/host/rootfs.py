"""Create role templates from an exported, trusted Ubuntu 24.04 toolchain."""
import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory



def remove(path):
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def prepare(source, destination, *, databases=False):
    source, destination = Path(source).resolve(strict=True), Path(destination).resolve()
    if destination.exists() or source in destination.parents:
        raise ValueError("Choose a fresh directory outside the source image")
    destination.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as tmp:
        image = Path(tmp)/"rootfs"
        subprocess.run(["cp","-a","--reflink=auto",source,image],check=True)
        # Discard local tools, source, receipts, logs, package archives and user data from the donor.
        for rel in ("opt","workspace","root","home","tmp","run","var/log","var/cache","var/lib/apt/lists",
                    "usr/local","usr/src"):
            remove(image/rel)
            (image/rel).mkdir()
        (image/"tmp").chmod(0o1777)
        (image/"root").chmod(0o700)
        (image/"usr/local/bin").mkdir()
        for rel in ("workspace/submission","workspace/build","workspace/scratch","run/sql-desk","opt/c13-verifier"):
            (image/rel).mkdir(parents=True,exist_ok=True)
        (image/"workspace/final_receipt.json").touch()
        # GCC itself requires GMP/MPFR. Their development files are unnecessary for C13.
        packages = subprocess.check_output(["chroot",image,"dpkg-query","-W","-f=${binary:Package}\n"],text=True).splitlines()
        banned = {"libsqlite3-0","libsqlite3-dev","sqlite3","libduckdb-dev","duckdb","libgmp-dev","libmpfr-dev"}
        if databases:
            banned = {"libgmp-dev","libmpfr-dev"}
        purge = [p for p in packages if p.split(":")[0] in banned]
        if purge:
            subprocess.run(["chroot",image,"dpkg","--force-depends","--no-triggers","--purge",*purge],check=True)
        for path in sorted((image/"usr").rglob("*sqlite*"),reverse=True) if not databases else ():
            remove(path)
        for path in (image/"usr").rglob("*duckdb*"):
            raise ValueError(f"Unexpected database component {path.relative_to(image)}")
        (image/"usr/local/bin/sql-cli").symlink_to("/workspace/bench_harness/sql-cli")
        image.rename(destination)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("destination",type=Path)
    args=parser.parse_args()
    prepare(args.source,args.destination)
