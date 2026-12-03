"""Write a Linux initramfs as unprivileged newc records, including guest devices."""
import gzip
from pathlib import Path
import stat


def pack(tree,destination):
    with destination.open("wb") as raw, gzip.GzipFile(filename="",fileobj=raw,mode="wb",mtime=0,compresslevel=1) as out:
        inode = 0
        def emit(name,mode,data=b"",device=(0,0)):
            nonlocal inode
            inode += 1
            label = name.encode()+b"\0"
            values = [inode,mode,0,0,1,0,len(data),0,0,*device,len(label),0]
            out.write(b"070701"+"".join(f"{v:08x}" for v in values).encode()+label)
            out.write(b"\0"*((-110-len(label))%4))
            out.write(data)
            out.write(b"\0"*((-len(data))%4))
        for p in sorted(tree.rglob("*")):
            name = p.relative_to(tree).as_posix()
            if p.is_symlink():
                emit(name,stat.S_IFLNK|0o777,str(p.readlink()).encode())
            elif p.is_dir():
                emit(name,stat.S_IFDIR|(0o1777 if name=="tmp" else 0o755))
            else:
                emit(name,stat.S_IFREG|(0o755 if p.stat().st_mode&0o111 else 0o644),p.read_bytes())
        for name,dev,perm in (("console",(5,1),0o600),("null",(1,3),0o666),
                              ("zero",(1,5),0o666),("urandom",(1,9),0o444)):
            emit("dev/"+name,stat.S_IFCHR|perm,device=dev)
        emit("TRAILER!!!",0)
