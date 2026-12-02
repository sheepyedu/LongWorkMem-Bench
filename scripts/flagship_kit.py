"""Pack or relocate verified host-side assets for both recorded flagship pilot editions."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def slim_source(repo,revision,destination):
    subprocess.run(['git','init','--bare','-q','-b','baseline',destination],check=True)
    git=['git','-C',str(repo)]
    tree=subprocess.check_output([*git,'rev-parse',revision+'^{tree}']).strip()
    listing=subprocess.check_output([*git,'ls-tree','-r','-t','-z',revision])
    ids={line.split(b'\t',1)[0].split()[-1] for line in listing.split(b'\0') if line and not line.startswith(b'160000 ')}
    ids.update([revision.encode(),tree])
    with tempfile.TemporaryFile() as pack:
        subprocess.run([*git,'pack-objects','--stdout'],input=b'\n'.join(sorted(ids))+b'\n',stdout=pack,check=True)
        pack.seek(0)
        subprocess.run(['git','-C',destination,'index-pack','--stdin'],stdin=pack,stdout=subprocess.DEVNULL,check=True)
    (destination/'shallow').write_text(revision+'\n')
    subprocess.run(['git','-C',destination,'update-ref','refs/heads/baseline',revision],check=True)


def pack(experiment,base,repair,destination):
    experiment,base,repair=(v.resolve() for v in (experiment,base,repair))
    roots={experiment:'data',base:'software/original',repair:'software/repaired'}
    def member(path):
        for root,key in roots.items():
            if path.is_relative_to(root):return str(Path(key)/path.relative_to(root))
        raise ValueError(f'Unmapped host file {path}')
    configs={'c11':'freeze.json','c10':'c10-handover-freeze.json'}
    files=set()
    for name in configs.values():
        p=experiment/name;files.add(p);cfg=json.loads(p.read_bytes())
        for key,checksum in cfg['frozen_files'].items():
            original=Path(key)
            if digest(original)!=checksum:raise ValueError(f'frozen input changed: {original}')
            files.add(original)
        for proof_path in cfg['validated_tasks'].values():
            proof=json.loads(Path(proof_path).read_bytes())
            for item in proof.get('upstream_ci',[]):files.add(Path(item['artifact']))
        for directory in cfg['short_control_releases'].values():
            for s in range(1,6):files.update(p for p in (Path(directory)/f'r{s}').rglob('*') if p.is_file())
    files.update(p for p in (experiment/'short-inputs').glob('*.tar.gz'))
    files.update((base/'tasks/__init__.py',repair/'tasks/__init__.py'))
    with tempfile.TemporaryDirectory() as tmp:
        local=Path(tmp);slim=local/'upstream';slim_source(experiment/'upstream/saleor',
                            json.loads((experiment/'inventory.json').read_bytes())['first_parent'],slim)
        meta={'format':1,'source_roots':{str(k):v for k,v in roots.items()},'editions':configs,
              'original_configs':{k:digest(experiment/v) for k,v in configs.items()},
              'host_platform':'macOS-arm64','worker_platform':'linux-arm64'}
        (local/'kit.json').write_text(json.dumps(meta,indent=2))
        destination.parent.mkdir(parents=True,exist_ok=True)
        with tarfile.open(destination,'x:gz',compresslevel=3) as tar:
            tar.add(local/'kit.json',arcname='kit.json')
            tar.add(slim,arcname='data/upstream/saleor')
            for p in sorted(files):tar.add(p,arcname=member(p),recursive=False)
    return destination


def install(bundle,destination):
    destination=destination.resolve()
    destination.mkdir(parents=True,exist_ok=False)
    with tarfile.open(bundle) as tar:tar.extractall(destination,filter='data')
    meta=json.loads((destination/'kit.json').read_bytes())
    if meta['format']!=1:raise ValueError('unknown host kit format')
    roots={Path(src):destination/key for src,key in meta['source_roots'].items()}
    def relocate(value):
        if isinstance(value,dict):return {relocate(k):relocate(v) for k,v in value.items()}
        if isinstance(value,list):return [relocate(v) for v in value]
        if isinstance(value,str) and value.startswith('/'):
            p=Path(value)
            for root,target in roots.items():
                if p.is_relative_to(root):return str(target/p.relative_to(root))
        return value
    data=destination/'data'
    for task,name in meta['editions'].items():
        original=data/name
        if digest(original)!=meta['original_configs'][task]:raise ValueError('wrong source configuration')
        cfg=relocate(json.loads(original.read_bytes()))
        runtime=destination/'runtime'/task;runtime.mkdir(parents=True)
        for p,checksum in cfg['frozen_files'].items():
            if digest(Path(p))!=checksum:raise ValueError(f'bad archived file: {p}')
        # Re-address receipt paths only after verifying their original contents.
        # Preserve the original records and distinguish the installed run identity.
        for key,proof in cfg['validated_tasks'].items():
            source=Path(proof);result=runtime/source.name
            result.write_text(json.dumps(relocate(json.loads(source.read_bytes())),indent=2)+'\n')
            cfg['validated_tasks'][key]=str(result)
            cfg['frozen_files'][str(result)]=digest(result)
        target=runtime/'freeze.json'
        cfg['installed_from']=meta['original_configs'][task]
        target.write_text(json.dumps(cfg,indent=2)+'\n')
    return destination


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest='command',required=True)
    for cmd,keys in [('pack',['experiment','base','repair','destination']),('install',['bundle','destination'])]:
        item=sub.add_parser(cmd)
        for key in keys:item.add_argument(key,type=Path)
    args=vars(parser.parse_args());cmd=args.pop('command')
    print((pack if cmd=='pack' else install)(**args))
