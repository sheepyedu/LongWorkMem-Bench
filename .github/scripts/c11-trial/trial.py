#!/usr/bin/env python3
"""Run one admitted C11 trial and produce only a bounded private receipt."""
import argparse, hashlib, ipaddress, json, math, os, platform, shutil, sqlite3, subprocess, sys
from pathlib import Path
from urllib.parse import urlsplit

MODEL='qwen3.8-flash-next'
FILES={'tasks/c11/orbitcraft/claude.py':'dc4b8aa3984027252e81ca67a8f4b5decc5254de0d0bcf39c9ceadaa5b28a163',
       'tasks/w1/gateway.py':'fdeac01bea7b2135260b1b372c8d03c128869f1cb3ababb1de0eb91ce491449e'}

def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def loopback(url):
    p=urlsplit(url)
    try: local=p.hostname=='localhost' or ipaddress.ip_address(p.hostname).is_loopback
    except (ValueError,TypeError): local=False
    if p.scheme!='http' or not local or not p.port or p.username is not None or p.password is not None or p.query or p.fragment:
        raise ValueError('invalid loopback URL')

def worker():
    return {'boot_id':Path('/proc/sys/kernel/random/boot_id').read_text().strip(), 'hostname':platform.node(), 'architecture':platform.machine()}

def record(repo,author):
    return {'worker':worker(),'repo':str(repo),'author':str(author),'certificate_sha256':sha(author/'acceptance/admission.json')}

def check_source(repo):
    if platform.system()!='Linux' or platform.machine() not in ('x86_64','amd64'): raise ValueError('expected Linux x86_64')
    for name,expected in FILES.items():
        if sha(repo/name)!=expected: raise ValueError('provider source differs')

def main():
    p=argparse.ArgumentParser();p.add_argument('operation',choices=('mark','run'));p.add_argument('--repo',type=Path,required=True);p.add_argument('--author',type=Path,required=True);p.add_argument('--marker',type=Path,required=True);p.add_argument('--trial',type=Path);p.add_argument('--trial-id',choices=[f'trial-0{i}' for i in range(1,5)]);p.add_argument('--url');a=p.parse_args()
    os.umask(0o077);repo=a.repo.resolve();author=a.author.resolve();marker=a.marker.resolve();check_source(repo)
    if a.operation=='mark':
        with marker.open('x') as f: json.dump(record(repo,author),f)
        return
    if not (a.trial and a.trial_id and a.url):p.error('trial, trial-id and url required')
    trial=a.trial.resolve();trial.mkdir(parents=True,exist_ok=False);private=trial/'private';private.mkdir();stage='preflight'
    def save(x):(trial/'result.json').write_text(json.dumps(x)+'\n')
    def run(label,cmd,env):
        with (private/(label+'.log')).open('wb') as f:subprocess.run(cmd,cwd=repo,env=env,stdout=f,stderr=subprocess.STDOUT,check=True)
    try:
        loopback(a.url)
        if not os.environ.get('C11_API_KEY'):raise ValueError('missing local credential')
        if json.loads(marker.read_text())!=record(repo,author):raise ValueError('worker or certificate changed')
        exe=shutil.which('claude')
        if not exe or not subprocess.check_output([exe,'--version'],text=True).strip().startswith('2.1.341 '):raise ValueError('unexpected Claude version')
        bindir=private/'bin';bindir.mkdir();wrapper=bindir/'claude'
        wrapper.write_text('''#!/usr/bin/env python3\nimport json,os,sys\nreal=%r\natt=%r\nif '-p' in sys.argv:\n    settings=json.loads(sys.argv[sys.argv.index('--settings')+1])\n    row={'window':settings.get('autoCompactWindow'),'percent':os.environ.get('CLAUDE_AUTOCOMPACT_PCT_OVERRIDE'),'output':os.environ.get('CLAUDE_CODE_MAX_OUTPUT_TOKENS')}\n    if row!={'window':272000,'percent':'90','output':'8192'}:sys.exit(98)\n    with open(att,'a') as f:f.write(json.dumps(row)+'\\n')\nos.environ['CLAUDE_CODE_MAX_CONTEXT_TOKENS']='272000'\nos.environ['CLAUDE_CODE_AUTO_COMPACT_WINDOW']='272000'\nos.execv(real,[real]+sys.argv[1:])\n'''%(exe,str(private/'context.jsonl')));wrapper.chmod(0o700)
        env=os.environ.copy();env.pop('GITHUB_TOKEN',None);env.update(PATH=str(bindir)+os.pathsep+env['PATH'],PYTHONPATH=str(repo),PYTHONDONTWRITEBYTECODE='1',ORBIT_TIMING_ROOT='/tmp')
        check='from pathlib import Path;from tasks.c11.orbitcraft.host.admission import verify_admission;import sys;p=Path(sys.argv[1]);verify_admission(p/"acceptance/admission.json",p/"deck-locked",p/"vault",p/"verify")'
        stage='certificate';run(stage,[sys.executable,'-c',check,str(author)],env)
        stage='trial';run(stage,[sys.executable,'-m','tasks.c11.orbitcraft.claude',str(author),str(trial/'run'),'--upstream-url',a.url,'--model',MODEL],env)
        stage='audit';run(stage,[sys.executable,'-m','tasks.c11.orbitcraft.claude_audit',str(trial/'run'),'--model',MODEL],env)
        stage='verify';run(stage,[sys.executable,'-c',check,str(author)],env)
        if json.loads(marker.read_text())!=record(repo,author):raise ValueError('worker or certificate changed')
        stage='collect';campaign=trial/'run';meta=json.loads((campaign/'run.json').read_text());grade=campaign/'evaluation/grade.json';score=json.loads(grade.read_text());rows=[json.loads(s) for s in (private/'context.jsonl').read_text().splitlines()]
        if meta.get('model')!=MODEL or meta.get('status')!='sealed' or [x.get('attendance') for x in meta.get('turns',[])]!=list(range(1,6)):raise ValueError('invalid campaign identity')
        if len(rows)!=5 or any(x!={'window':272000,'percent':'90','output':'8192'} for x in rows):raise ValueError('context settings differ')
        with sqlite3.connect((campaign/'receipts/actions.sqlite').as_uri()+'?mode=ro',uri=True) as db:
            seals=db.execute('SELECT stage,source,binary FROM freezes ORDER BY stage').fetchall()
        if len(seals)!=5 or [x[0] for x in seals]!=list(range(1,6)):raise ValueError('five ordered seals required')
        for n,source,binary in seals:
            item=json.loads((campaign/'stages'/f'{n}.json').read_text())
            if item['source_sha256']!=source or item['binary_sha256']!=binary:raise ValueError('seal mismatch')
        sys.path.insert(0,str(repo))
        from tasks.c11.orbitcraft.author.contract import final_scores
        if score!=final_scores({x['item']:x['fraction'] for x in score['checks']}):raise ValueError('grade differs')
        total=score['score']
        if type(total) not in (int,float) or not math.isfinite(total) or not 0<=total<=100.00000001:raise ValueError('invalid score')
        save({'trial':a.trial_id,'status':'complete','stage_code':'complete','total':total,'sealed_stages':5,'certificate_sha256':sha(author/'acceptance/admission.json'),'score_sha256':sha(grade),'context_assertion':{'window':272000,'percent':90,'output':8192,'verified_invocations':5}})
    except Exception:
        save({'trial':a.trial_id,'status':'failed','stage_code':stage});sys.exit(1)

if __name__=='__main__':main()
