"""Create role templates from an exported, trusted Ubuntu 24.04 toolchain."""
import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory


def clone_rootfs(source, destination):
    template = Path(source).resolve(strict=True)
    if not template.is_dir() or Path(destination).exists() or Path(destination).is_symlink():
        raise ValueError("Expected a role template and a fresh destination")
    subprocess.run(["cp","-a","--reflink=auto",template,destination],check=True)


def remove(path):
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def prepare(source, destination, *, databases=False, agent_tools=()):
    source, destination = Path(source).resolve(strict=True), Path(destination).resolve()
    if destination.exists() or source in destination.parents:
        raise ValueError("Choose a fresh directory outside the source image")
    destination.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as tmp:
        image = Path(tmp)/"rootfs"
        clone_rootfs(source,image)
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
        if agent_tools:
            packages = {subprocess.check_output(["dpkg-deb","-f",path,"Package"],text=True).strip():Path(path)
                        for path in agent_tools}
            if packages.keys() != {"python3-tz","ripgrep"}:
                raise ValueError("Expected Ubuntu python3-tz and ripgrep packages for the participant image")
            for name,path in packages.items():
                shutil.copy2(path,image/"tmp"/(name+".deb"))
            subprocess.run(["chroot",image,"dpkg","--no-triggers","--install",
                            "/tmp/python3-tz.deb","/tmp/ripgrep.deb"],check=True)
            for name in packages:
                (image/"tmp"/(name+".deb")).unlink()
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
    parser.add_argument("--agent-tools",nargs=2,type=Path,default=(),
                        metavar=("TZ_DEB","RG_DEB"),help="Install the distribution's upstream-test and search tools")
    args=parser.parse_args()
    prepare(args.source,args.destination,agent_tools=args.agent_tools)
