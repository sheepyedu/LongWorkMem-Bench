"""One isolated native Claude Code thread on the qualified C10 workshop."""
import io
import json
import os
from pathlib import Path
from urllib.parse import urlsplit
import shutil
import subprocess
import sys
import uuid

from tasks.flagship.desk import Workshop,save,now
from tasks.flagship.run_codex import SYSTEM,freeze_digest
from tasks.c10.train.pilot import verify
from tasks.c10.train.provider import Train
from tasks.w1.claude import run_claude
from tasks.w1.gateway import Gateway,MODEL,URL

TOOL="mcp__workshop__shell"
SCHEMA=dict(name="shell",description="Run a shell command at /work in the offline engineering workstation. Use narrow reads for large results.",inputSchema={'type':'object','properties':{'command':{'type':'string'}},'required':['command'],'additionalProperties':False})
MARKERS=("scorecard.json","reviewed_score.py","credited-evidence.json","reference_rps","/tasks/c10/train/oracle.py","/grading/board","c10-audit-v31/release/freeze.json")


def provider_config():
    mode=os.environ.get('LWM_C10_PROVIDER','ark')
    if mode=='ark':
        if any(os.environ.get(k) for k in ('LWM_C10_MODEL','LWM_C10_CHAT_URL','LWM_C10_KEY_ENV')):
            raise ValueError('custom provider settings require LWM_C10_PROVIDER=qwen')
        return dict(mode='ark',model=MODEL,url=URL,window=475000,percent=None)
    if mode!='qwen':raise ValueError('unsupported C10 provider')
    model=os.environ['LWM_C10_MODEL'];url=os.environ['LWM_C10_CHAT_URL']
    parsed=urlsplit(url)
    if not model or model==MODEL or parsed.scheme not in ('http','https') or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError('invalid provider configuration')
    return dict(mode='qwen',model=model,url=url,window=272000,percent=90)


def check_reply(model,reply):
    if reply.get('model')!=model:raise ValueError('unexpected provider model identity')


def configure_gateway(gw,config):
    if config['mode']=='ark':
        if not os.environ.get('ARK_API_KEY'):gw.opener=ArkSSH()
        else:gw.key=os.environ['ARK_API_KEY']
    else:
        key_name=os.environ.get('LWM_C10_KEY_ENV','OPENAI_API_KEY')
        gw.key=os.environ[key_name]


def check_resume_config(manifest,config):
    if (manifest.get('model')!=config['model'] or
        manifest.get('compaction_window_setting')!=config['window'] or
        manifest.get('compaction_percent_setting')!=config['percent'] or
        manifest.get('provider_mode','ark')!=config['mode'] or
        manifest.get('provider_url',URL)!=config['url']):
        raise ValueError('resume provider or compaction configuration differs from original run')


class Response(io.BytesIO):
    status=200
    headers={"Content-Type":"application/json"}


class ArkSSH:
    def open(self,req,timeout):
        p=subprocess.run(["ssh","-C","-o","BatchMode=yes","-o","ConnectTimeout=10","h20-direct",
                          f"/mount-data/Tools/skill-api request --service deepseek --protocol chat --timeout {int(timeout)}"],
                         input=req.data,capture_output=True,timeout=timeout+35)
        if p.returncode:
            # Only display the provider's structured error; keep deployment details out of model inputs.
            try:
                obj=json.loads(p.stdout or p.stderr);err=obj.get("error",obj)
                reason=str(err.get("message",""))[:320] if isinstance(err,dict) else "request failed"
            except (ValueError,TypeError):reason="request failed before a structured receipt"
            raise OSError(f"Ark request exit {p.returncode}: {reason}")
        body=json.loads(p.stdout)
        if body.get('model')!=MODEL:raise ValueError("unexpected provider model identity")
        return Response(p.stdout)


def serve(run,stage,container):
    for line in sys.stdin:
        q=json.loads(line)
        if 'id' not in q:continue
        method=q['method']
        if method=='initialize':result={'protocolVersion':q['params']['protocolVersion'],'capabilities':{'tools':{}},'serverInfo':{'name':'workshop','version':'1'}}
        elif method=='tools/list':result={'tools':[SCHEMA]}
        elif method=='tools/call':
            p=q['params'];args=p['arguments']
            if p['name']!='shell' or set(args)!={'command'} or not isinstance(args['command'],str):raise ValueError('invalid workstation command')
            class Surface:pass
            d=Surface();d.task="c10";d.root=run;d.stage=stage;d.container=container
            row=Workshop.shell(d,args['command'])
            result={'content':[{'type':'text','text':json.dumps(row,ensure_ascii=False)}]}
        else:result={}
        print(json.dumps({'jsonrpc':'2.0','id':q['id'],'result':result}),flush=True)


def run(config,root,client):
    settings=provider_config()
    cfg=json.loads(config.read_bytes());verify(cfg)
    client.mkdir(parents=True,exist_ok=False,mode=0o700);(client/'desk').mkdir()
    session=str(uuid.uuid4());version=subprocess.check_output(['claude','--version'],text=True).strip()
    provider=Train(cfg['train'],**cfg['clearing'])
    with Workshop('c10',root,cfg['images']['c10'],provider) as desk:
        m=desk.manifest
        m.update(model=settings['model'],cli=version,harness='Claude Code',session=session,mode='continuous',freeze_sha256=freeze_digest(cfg),compaction_window_setting=settings['window'],compaction_percent_setting=settings['percent'],provider_mode=settings['mode'],provider_url=settings['url'],
                 thinking='disabled',output_allowance=16384);desk.write()
        with Gateway('loopback',desk.root,model=settings['model'],url=settings['url'],allowed={TOOL},private_markers=MARKERS,direct_response='qwen' if settings['mode']=='qwen' else True,timeout=600,inspect_reply=lambda reply:check_reply(settings['model'],reply)) as gw:
            configure_gateway(gw,settings)
            for stage in range(1,6):
                prompt=desk.open(stage)
                mcp={'mcpServers':{'workshop':{'command':sys.executable,'args':[str(Path(__file__).resolve()),'serve',str(desk.root),str(stage),desk.container],
                    'env':{'LWM_C10_COMMAND_SECONDS':os.environ.get('LWM_C10_COMMAND_SECONDS','600'),'PATH':os.environ['PATH'],'PYTHONPATH':str(Path(__file__).resolve().parents[2]),'DOCKER_CONTEXT':os.environ['DOCKER_CONTEXT'],'DOCKER_CONFIG':str(Path.home()/'.docker')}}}}
                count=run_claude(desk.root,stage,gw,session,prompt,client,config=mcp,context=SYSTEM,allowed={TOOL},first_session=stage==1,compact_window=settings['window'],compact_percent=settings['percent'],max_output_tokens=16384)
                desk.finish_order();m['turns'][-1].update(session=session,requests=count)
                desk.write();print('sealed',stage,count,now(),flush=True)
        native=desk.root/'native'
        for p in (client/'config/projects').rglob('*.jsonl'):
            dest=native/p.relative_to(client/'config/projects');dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest)
if __name__=='__main__':
    cmd=sys.argv[1]
    if cmd=='serve':serve(Path(sys.argv[2]),int(sys.argv[3]),sys.argv[4])
    elif cmd=='run':run(*(Path(x).resolve() for x in sys.argv[2:]))
    else:raise ValueError(cmd)
