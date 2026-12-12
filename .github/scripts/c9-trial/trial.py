#!/usr/bin/env python3
"""C9 one-trial runner with original on-worker qualification and provider overlay."""
import argparse
import hashlib
import ipaddress
import json
import math
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from urllib.parse import urlsplit

TAG='335e3a2defbfb8abc605aeca2148dfa1e186ce5b'
OVERLAY={'scripts/c9_claude.py':'5e7ec236c71632d5603a39a5431da406f1ca12512f6b5cec5b2443f345a87a70',
         'scripts/c9_claude_audit.py':'dd32628b78ac6babe8d3276530a923821dfc24af975cb95f0bc59d037c685363',
         'tasks/w1/gateway.py':'46351f4bd941335896958cafac9a0e0482c3a8107836b3d18504fb9417cea0e7'}


def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def loopback(value):
    p=urlsplit(value)
    try:local=p.hostname=='localhost' or ipaddress.ip_address(p.hostname).is_loopback
    except (ValueError,TypeError):local=False
    if p.scheme!='http' or not local or not p.port or p.username is not None or p.password is not None or p.query or p.fragment:
        raise ValueError('expected credential-free loopback URL')


def worker():
    return {'boot_id':Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
            'hostname':platform.node(),'architecture':platform.machine()}


def marker(repo,edition,campaign,path):
    record={'worker':worker(),'repo':str(repo),'edition':str(edition),'campaign':str(campaign),
            'certificate_sha256':sha(campaign/'acceptance.json')}
    with path.open('x') as f:json.dump(record,f)


def verify_marker(repo,edition,campaign,path):
    old=json.loads(path.read_text());expected={'worker':worker(),'repo':str(repo),'edition':str(edition),'campaign':str(campaign),
          'certificate_sha256':sha(campaign/'acceptance.json')}
    if old!=expected:raise ValueError('admission certificate is not bound to this worker and inputs')


def overlay(repo,assets,dest):
    dest.mkdir()
    def links(source,target,excluded):
        target.mkdir()
        for child in source.iterdir():
            if child.name not in excluded and child.name!='__pycache__':(target/child.name).symlink_to(child,target_is_directory=child.is_dir())
    links(repo/'tasks',dest/'tasks',{'w1'})
    links(repo/'tasks/w1',dest/'tasks/w1',{'gateway.py'})
    links(repo/'scripts',dest/'scripts',{'c9_claude.py','c9_claude_audit.py'})
    for path,digest in OVERLAY.items():
        src=assets/path
        if not src.is_file() or sha(src)!=digest:raise ValueError('provider overlay differs from reviewed source')
        shutil.copyfile(src,dest/path)


def main():
    p=argparse.ArgumentParser();p.add_argument('operation',choices=('mark','run'))
    p.add_argument('--repo',type=Path,required=True);p.add_argument('--edition',type=Path,required=True)
    p.add_argument('--campaign',type=Path,required=True);p.add_argument('--marker',type=Path,required=True)
    p.add_argument('--trial',type=Path);p.add_argument('--url');p.add_argument('--model')
    a=p.parse_args();os.umask(0o077)
    repo=a.repo.resolve();edition=a.edition.resolve();campaign=a.campaign.resolve();mark=a.marker.resolve()
    if a.operation=='mark':marker(repo,edition,campaign,mark);return
    if not a.trial or not a.url or not a.model:p.error('run needs trial, URL and model')
    trial=a.trial.resolve();trial.mkdir(parents=True,exist_ok=False);private=trial/'private';private.mkdir();stage='preflight'
    def save(x):(trial/'result.json').write_text(json.dumps(x,indent=2)+'\n')
    def run(label,argv,env):
        with (private/(label+'.log')).open('wb') as f:subprocess.run(argv,cwd=trial,env=env,stdout=f,stderr=subprocess.STDOUT,check=True)
    try:
        loopback(a.url)
        if not os.environ.get('C9_API_KEY'):raise ValueError('missing credential')
        if platform.system()!='Linux' or platform.machine() not in ('aarch64','arm64'):raise ValueError('native ARM64 required')
        if subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip()!=TAG:raise ValueError('wrong tag')
        if subprocess.check_output(['git','-C',str(repo),'status','--porcelain','--untracked-files=no'],text=True).strip():raise ValueError('modified checkout')
        verify_marker(repo,edition,campaign,mark)
        exe=shutil.which('claude')
        if not exe or not subprocess.check_output([exe,'--version'],text=True).strip().startswith('2.1.341 '):raise ValueError('Claude version differs')
        dest=trial/'overlay';overlay(repo,Path(__file__).resolve().parent/'patched',dest)
        view=trial/'edition';view.mkdir();(view/'desk').mkdir();(view/'desk/materials').symlink_to(edition/'desk/materials',target_is_directory=True)
        (view/'serial-windowed-plan').symlink_to(campaign,target_is_directory=True)
        (view/'frozen').symlink_to(edition/'frozen',target_is_directory=True)
        bindir=private/'bin';bindir.mkdir();wrapper=bindir/'claude'
        wrapper.write_text('''#!/usr/bin/env python3\nimport json,os,sys\nreal=%r\natt=%r\nif '-p' in sys.argv:\n    settings=json.loads(sys.argv[sys.argv.index('--settings')+1])\n    row={'window':settings.get('autoCompactWindow'),'percent':os.environ.get('CLAUDE_AUTOCOMPACT_PCT_OVERRIDE')}\n    if row!={'window':272000,'percent':'90'}:sys.exit(98)\n    with open(att,'a') as f:f.write(json.dumps(row)+'\\n')\nos.environ['CLAUDE_CODE_MAX_CONTEXT_TOKENS']='272000'\nos.environ['CLAUDE_CODE_AUTO_COMPACT_WINDOW']='272000'\nos.execv(real,[real]+sys.argv[1:])\n'''%(exe,str(private/'context.jsonl')))
        wrapper.chmod(0o700)
        env=os.environ.copy();env.pop('GITHUB_TOKEN',None);env.update(PATH=str(bindir)+os.pathsep+env['PATH'],PYTHONPATH=str(dest),PYTHONDONTWRITEBYTECODE='1')
        check="from pathlib import Path;from tasks.c9.host.qualification import ROOT,verify_certificate;import sys;assert ROOT==Path(sys.argv[1])/'tasks/c9';verify_certificate(Path(sys.argv[2])/'acceptance.json',Path(sys.argv[3])/'desk/materials')"
        stage='certificate';run(stage,[sys.executable,'-c',check,str(repo),str(campaign),str(edition)],env)
        stage='trial';run(stage,[sys.executable,str(dest/'scripts/c9_claude.py'),str(view),str(trial/'run'),
              '--model',a.model,'--upstream-url',a.url,'--compact-window','272000','--compact-percent','90'],env)
        stage='audit';run(stage,[sys.executable,str(dest/'scripts/c9_claude_audit.py'),str(trial/'run'),'--model',a.model],env)
        stage='verify';run(stage,[sys.executable,'-c',check,str(repo),str(campaign),str(edition)],env);verify_marker(repo,edition,campaign,mark)
        stage='collect';manifest=json.loads((trial/'run/manifest.json').read_text());score=trial/'run/scores.json'
        rows=[json.loads(x) for x in (private/'context.jsonl').read_text().splitlines()]
        if manifest['model']!=a.model or len(manifest['turns'])!=5 or manifest['status'] not in ('complete','complete_with_missing_releases') or len(rows)!=5 or any(x!={'window':272000,'percent':'90'} for x in rows):raise ValueError('incomplete trial')
        contexts=set()
        for n in range(1,6):
            for line in (trial/'run/trace'/f'turn-{n}.jsonl').read_text().splitlines():
                for usage in (json.loads(line).get('modelUsage') or {}).values():
                    if (v:=usage.get('contextWindow')) is not None:contexts.add(v)
        if contexts!={272000}:raise ValueError('native context evidence differs')
        value=json.loads(score.read_text()).get('score')
        if type(value) not in (float,int) or not math.isfinite(value) or not 0<=value<=100.00000001:raise ValueError('score invalid')
        save({'status':'complete','stage_code':'complete','total':value,'sealed_stages':sum(t['sealed'] is True for t in manifest['turns']),
              'certificate_sha256':sha(campaign/'acceptance.json'),'score_sha256':sha(score),
              'context_assertion':{'window':272000,'percent':90,'verified_invocations':5}})
    except Exception:
        save({'status':'failed','stage_code':stage});sys.exit(1)


if __name__=='__main__':main()
