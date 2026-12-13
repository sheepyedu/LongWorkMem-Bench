"""Store original five-shift source tar streams once per distinct content block."""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile
import zipfile


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def pack(run, output):
    manifest=json.loads((run/"manifest.json").read_text())
    output.parent.mkdir(parents=True,exist_ok=True)
    chunks=set()
    index={"format":1,"image":manifest["image"],"turns":[]}
    with zipfile.ZipFile(output,"x",zipfile.ZIP_DEFLATED,compresslevel=5) as archive:
        for turn in manifest["turns"]:
            source=run/"artifacts"/(turn["source"]+".tar.gz")
            if file_hash(source)!=turn["source"]:raise ValueError("source changed")
            with gzip.open(source,"rb") as compressed:
                raw=compressed.read()
            record={"stage":turn["stage"],"source":turn["source"],"tar_sha256":sha(raw),"parts":[]}
            def append(part):
                if not part:return
                digest=sha(part)
                if digest not in chunks:
                    archive.writestr("blocks/"+digest,part)
                    chunks.add(digest)
                record["parts"].append(digest)
            cursor=0
            with tarfile.open(fileobj=io.BytesIO(raw),mode="r:") as members:
                for member in members:
                    if not member.isfile() or not member.size:continue
                    start=member.offset_data
                    end=start+member.size
                    if not cursor<=start<end<=len(raw):raise ValueError("invalid tar offsets")
                    append(raw[cursor:start]);append(raw[start:end])
                    cursor=end
            append(raw[cursor:]);index["turns"].append(record)
        archive.writestr("index.json",json.dumps(index,separators=(",",":")))
    print(f"{len(index['turns'])} snapshots, {len(chunks)} unique blocks, {output.stat().st_size:,} packed bytes")


def restore(bundle, output):
    output.mkdir(exist_ok=True,parents=True)
    with zipfile.ZipFile(bundle) as archive:
        index=json.loads(archive.read("index.json"))
        if index["format"]!=1:raise ValueError("unknown snapshot format")
        for row in index["turns"]:
            stage=int(row["stage"])
            if not 1<=stage<=5:raise ValueError("invalid release stage")
            if len(row["source"])!=64 or any(c not in "0123456789abcdef" for c in row["source"]):
                raise ValueError("invalid source hash")
            destination=output/(row["source"]+".tar.gz")
            if destination.is_file() and file_hash(destination)==row["source"]:continue
            if destination.exists():raise FileExistsError(destination)
            with tempfile.TemporaryFile() as raw, tempfile.NamedTemporaryFile(dir=output,delete=False) as encoded:
                try:
                    h=hashlib.sha256()
                    for key in row["parts"]:
                        data=archive.read("blocks/"+key)
                        if sha(data)!=key:raise ValueError("corrupt source block")
                        h.update(data);raw.write(data)
                    if h.hexdigest()!=row["tar_sha256"]:raise ValueError("tar content differs")
                    raw.seek(0)
                    subprocess.run(["docker","run","--rm","--network","none","--cap-drop","ALL","-i",
                                    "--entrypoint","gzip",index["image"],"-n","-c"],stdin=raw,stdout=encoded,check=True)
                    encoded.flush()
                    p=Path(encoded.name)
                    if file_hash(p)!=row["source"]:raise ValueError("compressed snapshot differs")
                    p.rename(destination)
                finally:
                    Path(encoded.name).unlink(missing_ok=True)
            print(f"R{stage} restored {row['source']}",flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    commands=parser.add_subparsers(dest="command",required=True)
    for name,source in (("pack","run"),("restore","bundle")):
        p=commands.add_parser(name);p.add_argument(source,type=Path);p.add_argument("output",type=Path)
    args=vars(parser.parse_args());command=args.pop("command")
    (pack if command=="pack" else restore)(**args)
