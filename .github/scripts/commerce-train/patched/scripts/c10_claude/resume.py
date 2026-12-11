"""Resume strictly between completed Claude shifts, using the original native session and ledger."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from tasks.flagship.desk import Workshop,now
from tasks.flagship.ledger import Ledger
from tasks.c10.host.observation import ProductionDesk
from tasks.c10.train.pilot import verify
from tasks.c10.train.provider import Train
from tasks.flagship.run_codex import SYSTEM
from tasks.w1.gateway import Gateway
from tasks.w1.claude import run_claude
from .participant import ArkSSH,TOOL,MARKERS,provider_config,check_reply,configure_gateway,check_resume_config


def resume(config,root,client,old_db):
    settings=provider_config()
    cfg=json.loads(config.read_bytes());verify(cfg)
    m=json.loads((root/'manifest.json').read_bytes());done=len(m['turns'])
    check_resume_config(m,settings)
    assert 0<done<5 and 'requests' in m['turns'][-1]
    trace=root/'trace';session=m['session']
    previous=sorted(trace.glob('api-*.json'));count=len(previous)
    if any(json.loads(f.read_bytes())['turn']>done for f in previous):raise RuntimeError("next turn already sent")
    provider=Train(cfg['train'],**cfg['clearing']);provider.observations=ProductionDesk(root/'observations')
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
        desk=Workshop('c10',Path(tmp)/'init',cfg['images']['c10'],provider)
        desk.root=root;desk.manifest=m;desk.ledger=Ledger(root/'receipts/ledger.sqlite','c10');desk.stage=done
        if desk.ledger.status()['stage']!=done+1:raise ValueError("handover ledger has unexpected stage")
        backup=root/'receipts/isolation-pre-migration.json'
        if not backup.exists():backup.write_bytes((root/'receipts/isolation.json').read_bytes())
        with desk:
            for db,archive in old_db:
                if db!='saleor':subprocess.run(['docker','exec',desk.db.name,'createdb','-U','saleor',db],check=True,capture_output=True)
                with archive.open('rb') as f:subprocess.run(['docker','exec','-i',desk.db.name,'pg_restore','--exit-on-error','--clean','--if-exists','-U','saleor','-d',db],stdin=f,check=True,capture_output=True)
            with Gateway('loopback',root,model=settings['model'],url=settings['url'],allowed={TOOL},private_markers=MARKERS,direct_response='qwen' if settings['mode']=='qwen' else True,timeout=600,inspect_reply=lambda reply:check_reply(settings['model'],reply)) as gw:
                if settings['mode']=='ark':gw.opener=ArkSSH()
                else:configure_gateway(gw,settings)
                gw.count=count
                for s in range(done+1,6):
                    prompt=desk.open(s)
                    mcp={'mcpServers':{'workshop':{'command':sys.executable,'args':[str(Path(__file__).with_name('participant.py')),'serve',str(root),str(s),desk.container],
                        'env':{'LWM_C10_COMMAND_SECONDS':os.environ.get('LWM_C10_COMMAND_SECONDS','600'),'PATH':os.environ['PATH'],'PYTHONPATH':str(Path(__file__).resolve().parents[2]),'DOCKER_CONTEXT':os.environ['DOCKER_CONTEXT'],'DOCKER_CONFIG':str(Path.home()/'.docker')}}}}
                    calls=run_claude(root,s,gw,session,prompt,client,config=mcp,context=SYSTEM,allowed={TOOL},first_session=False,compact_window=settings['window'],compact_percent=settings['percent'],max_output_tokens=16384)
                    desk.finish_order();m['turns'][-1].update(session=session,requests=calls);desk.write();print('sealed',s,calls,now(),flush=True)
                for f in (client/'config/projects').rglob('*.jsonl'):
                    dst=root/'native'/f.relative_to(client/'config/projects');dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(f,dst)
if __name__=='__main__':
    config,root,client,meta=map(Path,sys.argv[1:])
    dbs=[(k,Path(v)) for k,v in json.loads(meta.read_bytes())['databases'].items()]
    resume(config.resolve(),root.resolve(),client.resolve(),dbs)
