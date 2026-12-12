#!/usr/bin/env python3
"""Run one C7 trial on a native ARM64 worker; write only a small safe receipt."""
import argparse, hashlib, ipaddress, json, math, os, pathlib, platform, shutil, subprocess, sys
from urllib.parse import urlsplit

COMMIT = '4ab7ad88796681f53b33536e9ffee63689c9d29e'

def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def loopback_url(value):
    p = urlsplit(value)
    try:
        local = p.hostname == 'localhost' or ipaddress.ip_address(p.hostname).is_loopback
    except ValueError:
        local = False
    if p.scheme != 'http' or not local or not p.port or p.username is not None or p.password is not None or p.query or p.fragment:
        raise ValueError('expected a credential-free HTTP loopback URL with an explicit port')

def failure_code(root, stage):
    """Return only fixed diagnostic categories; never copy private log text."""
    if stage != 'trial': return stage
    try:
        files=sorted((root/'run'/'trace').glob('api-*.json'))
        if files:
            row=json.loads(files[-1].read_text())
            if 'response' not in row:
                if row.get('failure_kind')=='transport_timeout':return 'trial_transport_timeout'
                status=row.get('status')
                if type(status) is int and 400<=status<=599:return 'trial_http_'+str(status)
                if row.get('failure_kind') in ('truncated_tool_arguments','invalid_tool_arguments'):
                    return 'trial_tool_arguments'
                return 'trial_upstream_error'
        manifest=json.loads((root/'run'/'manifest.json').read_text())
        kind=manifest.get('failure_type')
        return {'RuntimeError':'trial_harness','CalledProcessError':'trial_docker',
                'ValueError':'trial_validation','KeyError':'trial_missing_field',
                'PermissionError':'trial_permissions','FileNotFoundError':'trial_missing_file',
                'TimeoutError':'trial_timeout'}.get(kind,'trial_unknown')
    except (OSError,ValueError,TypeError):return 'trial_no_diagnostic'

def partial_seals(root):
    """Report only checkpoint hashes verified against the closed snapshots."""
    seals = []
    try:
        manifest=json.loads((root/'run/manifest.json').read_text())
        for index,turn in enumerate(manifest['turns'],1):
            if index>5 or type(turn['stage']) is not int or turn['stage']!=index:break
            actual=digest(root/'run'/'snapshots'/f'r{index}.tar.gz')
            if turn['sha256']!=actual:break
            seals.append(actual)
    except (OSError, ValueError, TypeError, KeyError):
        # A missing later snapshot must not discard the verified prefix.
        pass
    return seals


def interrupted_trial(root):
    """Return only diagnostic evidence when cancellation preceded result.json."""
    stage = 'trial'
    try:
        phase = json.loads((root / 'private/progress-phase.json').read_text())['phase']
        if phase in {'preflight', 'build_runtime', 'build_participant', 'trial', 'rebuild',
                     'calibration', 'grade', 'scores', 'recompute', 'collect'}:
            stage = phase
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return stage, partial_seals(root)


def collect(root):
    run = root / 'run'; work = root / 'evaluation'
    manifest = json.loads((run / 'manifest.json').read_text())
    assert manifest['status'] == 'complete' and len(manifest['turns']) == 5
    seals = []
    for stage, turn in enumerate(manifest['turns'], 1):
        actual = digest(run / 'snapshots' / f'r{stage}.tar.gz')
        assert turn['stage'] == stage and turn['sha256'] == actual
        seals.append(actual)
    att = [json.loads(x) for x in (root / 'private' / 'context.jsonl').read_text().splitlines()]
    assert len(att) == 5 and all(x == {'window': 272000, 'percent': '90'} for x in att)
    contexts = set()
    for stage in range(1, 6):
        with (run / 'trace' / f'turn-{stage}.jsonl').open() as stream:
            for line in stream:
                event = json.loads(line)
                for usage in (event.get('modelUsage') or {}).values():
                    if (window := usage.get('contextWindow')) is not None:
                        contexts.add(window)
    assert contexts == {272000}, sorted(contexts)
    scores = json.loads((work / 'audit' / 'scores.json').read_text())
    checked = json.loads((work / 'audit' / 'score-recompute.json').read_text())
    assert len(scores) == 5 and [s['stage'] for s in scores] == list(range(1, 6))
    assert len(checked) == 35 and all(row['error'] < 1e-8 for row in checked)
    receipts = sorted((work / 'grades').glob('r*-*.json'))
    assert len(receipts) == 35
    total = sum(x['total'] for x in scores)
    assert math.isfinite(total) and 0 <= total <= 100 + 1e-8
    return {'status': 'complete', 'stage_code': 'complete', 'total': total,
            'seal_sha256': seals, 'score_row_sha256': [digest(p) for p in receipts],
            'context_assertion': {'window': 272000, 'percent': 90, 'verified_invocations': 5}}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--repo', type=pathlib.Path, required=True)
    parser.add_argument('--trial', type=pathlib.Path, required=True)
    parser.add_argument('--url', required=True)
    parser.add_argument('--model', required=True)
    parser.add_argument('--key-env', default='C7_API_KEY')
    args = parser.parse_args(); os.umask(0o077)
    trial = args.trial.resolve(); trial.mkdir(parents=True, exist_ok=False)
    private = trial / 'private'; private.mkdir()
    result = trial / 'result.json'; stage = 'preflight'
    def save(obj): result.write_text(json.dumps(obj, indent=2) + '\n')
    def record_phase(value):
        phase = 'rebuild' if value.startswith('rebuild_') else value
        try:
            tmp = private / 'progress-phase.tmp'
            tmp.write_text(json.dumps({'phase': phase}) + '\n')
            os.replace(tmp, private / 'progress-phase.json')
        except OSError:
            pass
    def run(label, argv, *, cwd=None, env=None, umask=0o077):
        record_phase(label)
        with (private / (label + '.log')).open('wb') as out:
            subprocess.run(argv, cwd=cwd, env=env, stdout=out, stderr=subprocess.STDOUT,
                           check=True, umask=umask)
    try:
        record_phase('preflight')
        loopback_url(args.url)
        if not args.model or not os.environ.get(args.key_env): raise ValueError('missing model or credential')
        if platform.system() != 'Linux' or platform.machine() not in ('aarch64', 'arm64'): raise ValueError('native Linux ARM64 required')
        repo = args.repo.resolve(); lab = repo / 'tasks/c7'
        if subprocess.check_output(['git', '-C', str(repo), 'rev-parse', 'HEAD'], text=True).strip() != COMMIT: raise ValueError('incorrect source commit')
        subprocess.run(['git', '-C', str(repo), 'diff', '--quiet', 'HEAD', '--', 'tasks/c7', 'tasks/w1'], check=True)
        real_claude = shutil.which('claude')
        if not real_claude or not subprocess.check_output([real_claude, '--version'], text=True).strip().startswith('2.1.341 '): raise ValueError('Claude Code 2.1.341 required')
        wrapper_dir = private / 'bin'; wrapper_dir.mkdir()
        wrapper = wrapper_dir / 'claude'
        wrapper.write_text('''#!/usr/bin/env python3\nimport json, os, sys\nreal = %r\natt = %r\nif "-p" in sys.argv:\n    settings = json.loads(sys.argv[sys.argv.index("--settings") + 1])\n    window = settings.get("autoCompactWindow")\n    percent = os.environ.get("CLAUDE_AUTOCOMPACT_PCT_OVERRIDE")\n    if window != 272000 or percent != "90": sys.exit(98)\n    with open(att, "a") as f: f.write(json.dumps({"window": window, "percent": percent}) + "\\n")\nos.execv(real, [real] + sys.argv[1:])\n''' % (real_claude, str(private / 'context.jsonl')))
        prefix = 'os.execv(real, [real] + sys.argv[1:])'
        wrapper.write_text(wrapper.read_text().replace(prefix,
            'os.environ["CLAUDE_CODE_MAX_CONTEXT_TOKENS"] = "272000"\n'
            'os.environ["CLAUDE_CODE_AUTO_COMPACT_WINDOW"] = "272000"\n' + prefix))
        wrapper.chmod(0o700)
        env = os.environ.copy(); env.update(PATH=str(wrapper_dir)+os.pathsep+env['PATH'], PYTHONPATH=str(repo), LWM_C7_CHAT_URL=args.url, LWM_C7_MODEL=args.model, LWM_C7_KEY_ENV=args.key_env, LWM_C7_COMPACT_WINDOW='272000', LWM_C7_COMPACT_PERCENT='90')
        env.pop('RANK_PARTICIPANT_IMAGE', None)
        (lab/'dependencies').mkdir(exist_ok=True)
        stage = 'build_runtime'; run(stage, ['docker','build','--platform','linux/arm64','--target','runtime','-t','ranklab:runtime','.'], cwd=lab)
        stage = 'build_participant'; run(stage, ['docker','build','--platform','linux/arm64','--target','participant','-t','ranklab-participant:2','.'], cwd=lab)
        actor = lab / 'agent-run/live.py'
        if recovery := os.environ.get('LWM_C7_RECOVERY_ROOT'):
            actor = pathlib.Path(recovery).resolve() / 'c7_live.py'
            if not actor.is_file():
                raise ValueError('Missing verified transport adapter')
            env.update(LWM_C7_TASK_ROOT=str(lab), LWM_C7_RECOVERABLE_RELAY='1')
        stage = 'trial'; run(stage, [sys.executable, str(actor), str(trial/'run')], cwd=lab, env=env)
        work = trial / 'evaluation'; (work/'entries').mkdir(parents=True); (work/'calibration').mkdir()
        for folder in (work, work/"entries", work/"calibration"):
            folder.chmod(0o755)
        for i in range(1, 6):
            stage = f'rebuild_{i}'; run(stage, [sys.executable,'agent-run/rebuild.py',str(trial/'run'),str(work/'entries'),str(i)], cwd=lab, umask=0o022)
        stage = 'calibration'; run(stage, ['tar','xzf','artifacts/reference-linux-arm64.tar.gz','-C',str(work/'calibration')], cwd=lab, umask=0o022)
        stage = 'grade'; run(stage,[sys.executable,'grade.py',str(work/'entries'),str(work/'grades'),'--calibration',str(work/'calibration'),'--replay','31'],cwd=lab,umask=0o022)
        stage = 'scores'; run(stage,[sys.executable,'agent-run/scores.py',str(work)],cwd=lab)
        stage = 'recompute'; run(stage,[sys.executable,'agent-run/recompute.py',str(work)],cwd=lab)
        stage = 'collect'; record_phase(stage); save(collect(trial)); record_phase('complete')
    except Exception:
        save({'status':'failed','stage_code':failure_code(trial,stage),'partial_seal_sha256':partial_seals(trial)})
        sys.exit(1)

if __name__ == '__main__': main()
