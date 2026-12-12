#!/usr/bin/env python3
"""Requalify the published C9 frozen edition on a new native ARM host.

Run from the exact C9 task root with that root on PYTHONPATH. This orchestrates
unaltered author controls, measurements and certificate checks; no model call.
"""
import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
from concurrent.futures import ThreadPoolExecutor

from host.authoring.desk_trial import trial
from host.authoring.performance_scale import ACTORS, measure_controls, verify_scale
from host.authoring.qualify_desk import author_lock, first_measurement
from host.edition_proof import certify
from host.fault_controls import verify as verify_faults
from host.grade_release import grade
from host.provenance import bind, context
from host.qualification import tree_hash, verify_certificate
from host.reference.variants import NAMES
from host.release import ROOT
from host.runtime_images import identify, lock
from host.submission import bind_submission, submission


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('edition', type=Path, help='unpacked, published C9 edition')
    p.add_argument('output', type=Path, help='fresh private campaign directory')
    p.add_argument('--desk-image', default='archcourt-desk:rehearsal-b7cb9d33574b0358')
    p.add_argument('--workers', type=int, default=2)
    p.add_argument('--repeats', type=int, default=2)
    a = p.parse_args()
    edition, out = a.edition.resolve(), a.output.resolve()
    material = edition / 'desk/materials'
    cert = json.loads((edition / 'serial-windowed-plan/acceptance.json').read_bytes())
    if a.workers < 1 or a.repeats < 1:
        p.error('workers and repeats must be positive')
    print('C9_PHASE:platform', flush=True)
    if platform.system() != 'Linux' or platform.machine() not in ('aarch64', 'arm64'):
        raise RuntimeError('requires a native Linux ARM64 host; emulation is not a timing calibration')
    print('C9_PHASE:fingerprints', flush=True)
    if tree_hash(ROOT) != cert['source_sha'] or tree_hash(material) != cert['material_sha']:
        raise ValueError('frozen task or material fingerprint differs from published certificate')
    repo = ROOT.parent.parent
    print('C9_PHASE:archived_verification', flush=True)
    subprocess.run(['python3', str(repo/'scripts/c9_verify_release.py'), str(edition)], check=True)
    print('C9_PHASE:docker_identity', flush=True)
    docker = ['docker'] + (['--context', os.environ['ARCHCOURT_DOCKER_CONTEXT']] if os.environ.get('ARCHCOURT_DOCKER_CONTEXT') else [])
    info = json.loads(subprocess.check_output(docker + ['info', '--format', '{{json .}}'], text=True))
    if info.get('CgroupVersion') != '2' or info.get('Architecture') not in ('aarch64', 'arm64'):
        raise RuntimeError('requires a Linux ARM64 Docker daemon with cgroup v2')
    pinned = lock(a.desk_image)
    if pinned['desk'] != cert['desk_image']:
        raise ValueError('desk image differs from published certificate')
    provenance = json.loads((material/'material-provenance.json').read_bytes())['arena_images']
    if any(pinned[k] != provenance[k] for k in ('python','partner','observer')):
        raise ValueError('runtime images differ from frozen material provenance')
    # Campaign is new: never silently reuse a partial run or stale physical observations.
    print('C9_PHASE:control_runs', flush=True)
    out.mkdir(parents=True, exist_ok=False)
    with author_lock(out):
        controls, faults, timing = (out/x for x in ('controls','faults','timing'))
        controls.mkdir(); faults.mkdir()
        (out/'plan.json').write_text(json.dumps({'task_sha':cert['source_sha'], 'material_sha':cert['material_sha'], 'images':pinned, 'workers':a.workers, 'repeats':a.repeats}, indent=2)+'\n')
        def make(name):
            trial(controls/name, material, name, a.desk_image)
            evidence = submission(controls/name)
            if any('missing' in r for r in evidence['releases'].values()):
                raise ValueError('incomplete control '+name)
        with ThreadPoolExecutor(max_workers=a.workers) as pool:
            list(pool.map(make, NAMES))
        print('C9_PHASE:fault_matrix', flush=True)
        verify_faults(faults, True, controls/'legit-reference/releases/r3', workers=a.workers)
        print('C9_PHASE:timing', flush=True)
        scale = measure_controls(controls, material, a.desk_image, timing, a.repeats)
        verified = verify_scale(timing/'scale.json', controls, context(material, scale, a.desk_image))
        print('C9_PHASE:control_grading', flush=True)
        for name in NAMES:
            print('C9_GRADING_CONTROL:'+name, flush=True)
            if name in ACTORS:
                bind_submission(controls/name)
                bind(controls/name, material, scale, a.desk_image)
                first_measurement(controls/name, name, timing, verified)
            grade(controls/name, material, scale, a.desk_image)
        target = out/'acceptance.json'
        print('C9_PHASE:certificate', flush=True)
        certify(material, timing/'scale.json', controls, faults, target)
        verify_certificate(target, material)
        print('Author gate accepted:', target, flush=True)

if __name__ == '__main__':
    try:
        main()
    except BaseException as exc:
        print('C9_EXCEPTION_TYPE:'+type(exc).__name__, flush=True)
        raise
