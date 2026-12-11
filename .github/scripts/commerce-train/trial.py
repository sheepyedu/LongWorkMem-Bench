#!/usr/bin/env python3
"""One C10 v3.2 ARM64 trial using an external, provider-only overlay."""
import argparse
import hashlib
import ipaddress
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
from urllib.parse import urlsplit

TAG='bd27468ed8b1f552e6505d42dea563924ba1ffd7'
ADAPTER='54d7519397bff9ea493649eeac0c4696a0f078d8'
PATCHES={'tasks/w1/gateway.py':'fdeac01bea7b2135260b1b372c8d03c128869f1cb3ababb1de0eb91ce491449e',
         'scripts/c10_claude/participant.py':'5727790ad606f332dd2501e89439d02a82537af48ec36d204f90d4c3cc2e898b',
         'scripts/c10_claude/resume.py':'7199541b26b77908dc26c0da729d4e3ceed0f0c8ae088694ec29058e9877759c',
         'scripts/c10_claude/audit.py':'6706cc84233c90ee39bea4f250c53d43586f15fde0d308262a8afc1dd6cb339a'}


def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def loopback_url(value):
    p=urlsplit(value)
    try:local=p.hostname=='localhost' or ipaddress.ip_address(p.hostname).is_loopback
    except (ValueError,TypeError):local=False
    if p.scheme!='http' or not local or not p.port or p.username is not None or p.password is not None or p.query or p.fragment:
        raise ValueError('expected credential-free loopback HTTP URL with explicit port')


def make_overlay(repo,patch,overlay):
    """Symlink pristine modules, copying only the reviewed provider adapter."""
    overlay.mkdir()
    def links(src,dest,exclude):
        dest.mkdir()
        for p in src.iterdir():
            if p.name not in exclude and p.name!='__pycache__':(dest/p.name).symlink_to(p,target_is_directory=p.is_dir())
    links(repo/'tasks',overlay/'tasks',{'w1'})
    links(repo/'tasks/w1',overlay/'tasks/w1',{'gateway.py'})
    links(repo/'scripts',overlay/'scripts',{'c10_claude'})
    links(repo/'scripts/c10_claude',overlay/'scripts/c10_claude',{'participant.py','resume.py','audit.py'})
    for rel,expected in PATCHES.items():
        source=patch/rel
        if not source.is_file() or sha(source)!=expected:raise ValueError('reviewed overlay source differs')
        shutil.copyfile(source,overlay/rel)


def collect(trial,model):
    run=trial/'run';manifest=json.loads((run/'manifest.json').read_text())
    if manifest['status']!='complete' or len(manifest['turns'])!=5 or manifest['model']!=model:raise ValueError('incomplete trial')
    if manifest.get('compaction_window_setting')!=272000 or manifest.get('compaction_percent_setting')!=90 or manifest.get('output_allowance')!=16384:
        raise ValueError('manifest limits differ')
    contexts=set()
    for stage in range(1,6):
        for line in (run/'trace'/f'turn-{stage}.jsonl').read_text().splitlines():
            for usage in (json.loads(line).get('modelUsage') or {}).values():
                if (value:=usage.get('contextWindow')) is not None:contexts.add(value)
    attest=[json.loads(x) for x in (trial/'private/context.jsonl').read_text().splitlines()]
    if contexts!={272000} or len(attest)!=5 or any(x!={'window':272000,'percent':'90','output':'16384'} for x in attest):
        raise ValueError('native invocation or context evidence differs')
    score=run/'grading/score.json';value=json.loads(score.read_text())['total']
    if not isinstance(value,(float,int)) or not math.isfinite(value) or not 0<=value<=100+1e-8:raise ValueError('invalid score')
    return {'status':'complete','stage_code':'complete','total':value,'score_sha256':sha(score),
            'stages':5,'context_assertion':{'window':272000,'percent':90,'output':16384,'verified_invocations':5}}



FRAME_NAMES = {
    'tasks/flagship/desk.py': 'desk',
    'tasks/flagship/artifacts.py': 'artifact',
    'tasks/c10/train/provider.py': 'delivery',
    'tasks/c10/host/pg.py': 'pg',
    'tasks/c10/train/pilot.py': 'freeze',
    'tasks/w1/claude.py': 'claude',
    'tasks/w1/gateway.py': 'gateway',
    'scripts/c10_claude/participant.py': 'participant',
    'scripts/c10_claude/grade.py': 'grade',
    'scripts/c10_claude/audit.py': 'audit',
}
EXCEPTION_NAMES = {
    'UnexpectedProviderTool': 'unexpected_tool', 'DuplicateToolInReply': 'duplicate_in_reply',
    'DuplicateToolPriorReply': 'duplicate_prior_reply',
    'CalledProcessError': 'child', 'PermissionError': 'permission', 'FileNotFoundError': 'missing',
    'ModuleNotFoundError': 'dependency', 'TimeoutExpired': 'timeout', 'ValueError': 'value',
    'RuntimeError': 'runtime', 'TypeError': 'type', 'AttributeError': 'attribute',
    'AssertionError': 'assertion', 'BuildStorageError': 'storage', 'KeyError': 'key',
    'ConnectionError': 'connection', 'HTTPError': 'http', 'OSError': 'os',
}


def failure_stage(private, stage):
    if stage not in {'trial','grade'}:
        return stage
    try:
        with (private / (stage + '.log')).open('rb') as stream:
            stream.seek(max(0, stream.seek(0, 2) - 65536))
            recent = stream.read().decode(errors='replace')
    except OSError:
        return stage
    _, marker, trace = recent.rpartition('Traceback (most recent call last):')
    if not marker:
        return stage
    source = ''
    for path, line in re.findall(r'^  File "([^"\n]+)", line (\d{1,5}), in ', trace, re.MULTILINE):
        for approved, label in FRAME_NAMES.items():
            if path.endswith('/' + approved):
                source = f'{label}_{line}'
                break
    for line in reversed(trace.splitlines()):
        label = EXCEPTION_NAMES.get(line.split(':', 1)[0].rsplit('.', 1)[-1])
        if label:
            return '_'.join(filter(None, (stage, source, label)))
    return stage


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--repo',type=Path,required=True)
    p.add_argument('--freeze',type=Path,required=True);p.add_argument('--trial',type=Path,required=True)
    p.add_argument('--url',required=True);p.add_argument('--model',required=True);p.add_argument('--key-env',default='C10_API_KEY')
    args=p.parse_args();os.umask(0o077)
    repo=args.repo.resolve();patch=Path(__file__).resolve().parent/'patched';freeze=args.freeze.resolve();trial=args.trial.resolve()
    trial.mkdir(parents=True,exist_ok=False);private=trial/'private';private.mkdir();stage='preflight'
    def save(obj):
        (trial/'result.json').write_text(json.dumps(obj,indent=2)+'\n')
    def record_phase(phase):
        try:
            tmp=private/'progress-phase.tmp';tmp.write_text(json.dumps({'phase':phase})+'\n')
            os.replace(tmp,private/'progress-phase.json')
        except OSError:
            pass
    def run(label,cmd,env):
        record_phase(label)
        with (private/(label+'.log')).open('wb') as f:
            subprocess.run(cmd,cwd=trial,env=env,stdout=f,stderr=subprocess.STDOUT,check=True,umask=0o022)
    try:
        record_phase('preflight')
        loopback_url(args.url)
        if not args.model or not os.environ.get(args.key_env):raise ValueError('missing model or credential')
        if platform.system()!='Linux' or platform.machine() not in ('aarch64','arm64'):raise ValueError('native ARM64 required')
        actual=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip()
        if actual!=TAG:raise ValueError('incorrect checkout')
        if subprocess.check_output(['git','-C',str(repo),'status','--porcelain','--untracked-files=no'],text=True).strip():raise ValueError('modified checkout')
        if not freeze.is_file():raise ValueError('installed freeze missing')
        real=shutil.which('claude')
        if not real or not subprocess.check_output([real,'--version'],text=True).strip().startswith('2.1.341 '):raise ValueError('Claude Code 2.1.341 required')
        overlay=trial/'overlay';make_overlay(repo,patch,overlay)
        bindir=private/'bin';bindir.mkdir();wrapper=bindir/'claude'
        wrapper.write_text('''#!/usr/bin/env python3\nimport json, os, sys\nreal = %r\natt = %r\nif "-p" in sys.argv:\n    settings = json.loads(sys.argv[sys.argv.index("--settings") + 1])\n    data = {"window":settings.get("autoCompactWindow"), "percent":os.environ.get("CLAUDE_AUTOCOMPACT_PCT_OVERRIDE"), "output":os.environ.get("CLAUDE_CODE_MAX_OUTPUT_TOKENS")}\n    if data != {"window":272000, "percent":"90", "output":"16384"}: sys.exit(98)\n    with open(att, "a") as f: f.write(json.dumps(data) + "\\n")\nos.environ["CLAUDE_CODE_MAX_CONTEXT_TOKENS"] = "272000"\nos.environ["CLAUDE_CODE_AUTO_COMPACT_WINDOW"] = "272000"\nos.execv(real, [real] + sys.argv[1:])\n''' % (real,str(private/'context.jsonl')))
        wrapper.chmod(0o700)
        env=os.environ.copy()
        import_path = [str(overlay)]
        if env.get('PYTHONPATH'):
            import_path.append(env['PYTHONPATH'])
        env.update(PATH=str(bindir)+os.pathsep+env['PATH'],PYTHONPATH=os.pathsep.join(import_path),PYTHONDONTWRITEBYTECODE='1',
            LWM_C10_PROVIDER='qwen',LWM_C10_CHAT_URL=args.url,LWM_C10_MODEL=args.model,LWM_C10_KEY_ENV=args.key_env)
        stage='overlay_preflight'
        check="from pathlib import Path;from tasks.c10.train.pilot import ROOT,verify,read; import scripts.c10_claude.grade as g; import sys; assert ROOT==Path(sys.argv[1]); assert Path(g.__file__).resolve()==Path(sys.argv[1])/'scripts/c10_claude/grade.py'; verify(read(sys.argv[2]))"
        run(stage,[sys.executable,'-c',check,str(repo),str(freeze)],env)
        stage='trial';run(stage,[sys.executable,'-m','scripts.c10_claude.participant','run',str(freeze),str(trial/'run'),str(trial/'client')],env)
        stage='grade';run(stage,[sys.executable,'-m','scripts.c10_claude.grade',str(freeze),str(trial/'run')],env)
        stage='post_verify';run(stage,[sys.executable,'-c',check,str(repo),str(freeze)],env)
        stage='collect';record_phase(stage);save(collect(trial,args.model));record_phase('complete')
    except Exception:
        save({'status':'failed','stage_code':failure_stage(private,stage)});sys.exit(1)


if __name__=='__main__':main()
