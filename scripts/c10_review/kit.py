"""Export or install the C10-only host kit with checkout-relative, verified file identities."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tarfile
import tempfile

from scripts.flagship_kit import slim_source
from tasks.c10.train.pilot import ROOT, verify


def file_hash(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def pack(config, output):
    cfg=json.loads(config.read_bytes())
    verify(cfg)
    data={}
    def record(path, name):
        if name in data and data[name] != path:
            raise ValueError("ambiguous kit member: "+name)
        data[name]=path
        return name

    clearing=Path(cfg['clearing']['materials'])
    train=Path(cfg['train']).resolve()
    proof=config.resolve().parent
    special={Path(cfg[k]):"data/tools/"+k for k in ("driver","anchors","repair_baseline","vendor_base")}
    special[Path(cfg['clearing']['inventory'])]="data/inventory.json"
    def locate(raw):
        path=Path(raw)
        if path.is_relative_to(ROOT):
            return "repo/"+path.relative_to(ROOT).as_posix()
        if path in special:
            return record(path,special[path])
        if path.is_relative_to(clearing):
            return record(path,"data/clearing/"+path.relative_to(clearing).as_posix())
        if path.resolve().is_relative_to(train):
            return record(path.resolve(),"data/train/"+path.resolve().relative_to(train).as_posix())
        if path.is_relative_to(proof):
            return record(path,"data/proofs/"+path.relative_to(proof).as_posix())
        raise ValueError("unmapped frozen asset: "+str(path))
    cfg['frozen_files']={locate(k):v for k,v in cfg['frozen_files'].items()}
    for key in ('driver','legacy','anchors','repair_baseline','vendor_base'):
        cfg[key]=locate(cfg[key])
    source=Path(cfg['clearing']['source'])
    inventory=Path(cfg['clearing']['inventory'])
    cfg['clearing']=dict(materials="data/clearing",source="data/source.git",inventory=locate(inventory))
    cfg['train']="data/train"
    with tempfile.TemporaryDirectory() as tmp:
        slim=Path(tmp)/"source.git"
        slim_source(source,json.loads(inventory.read_bytes())['first_parent'],slim)
        for path in slim.rglob('*'):
            if path.is_file():
                name=record(path,"data/source.git/"+path.relative_to(slim).as_posix())
                cfg['frozen_files'][name]=file_hash(path)
        spec=Path(tmp)/'kit.json'
        spec.write_text(json.dumps(cfg,sort_keys=True,indent=2)+'\n')
        with tarfile.open(output,'x:gz',compresslevel=4) as archive:
            archive.add(spec,arcname="kit.json")
            for name,path in sorted(data.items()):
                # The installed kit must stand independently of host symlink targets.
                archive.add(path.resolve(),arcname=name,recursive=False)


def install(bundle,destination):
    destination=destination.resolve()
    if destination.exists():raise FileExistsError(destination)
    destination.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        staged=Path(tmp)/'kit'
        staged.mkdir()
        with tarfile.open(bundle) as archive:
            for member in archive:
                if not member.isfile():raise ValueError("expected regular kit member")
                archive.extract(member,staged,filter='data')
        cfg=json.loads((staged/'kit.json').read_bytes())
        def resolve(name,root):
            path=Path(name)
            if path.is_absolute() or '..' in path.parts or not path.parts:raise ValueError("invalid asset path")
            if path.parts[0]=='repo':return ROOT / Path(*path.parts[1:])
            if path.parts[0]=='data':return root/path
            raise ValueError("unknown asset path")
        for name,expected in cfg['frozen_files'].items():
            if file_hash(resolve(name,staged))!=expected:raise ValueError("file differs: "+name)
        def absolute(name):return str(resolve(name,destination))
        cfg['frozen_files']={absolute(k):v for k,v in cfg['frozen_files'].items()}
        cfg['clearing']={k:absolute(v) for k,v in cfg['clearing'].items()}
        for key in ('train','driver','legacy','anchors','repair_baseline','vendor_base'):
            cfg[key]=absolute(cfg[key])
        (staged/'freeze.json').write_text(json.dumps(cfg,indent=2)+'\n')
        os.rename(staged,destination)
    verify(cfg)
    return destination/'freeze.json'


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('pack','install'))
    parser.add_argument('source',type=Path)
    parser.add_argument('output',type=Path)
    a=parser.parse_args()
    if a.action=='pack':pack(a.source,a.output)
    else:print(install(a.source,a.output))
