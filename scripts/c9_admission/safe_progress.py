#!/usr/bin/env python3
"""Count-only observer for a running C9 author campaign; never emits content."""
import argparse
import json
import os
from pathlib import Path
import re
import time

PHASES = frozenset(('platform','fingerprints','archived_verification','docker_identity',
                    'control_runs','fault_matrix','timing','control_grading','certificate'))

def report(campaign, log):
    text = log.read_text(errors='replace') if log.is_file() else ''
    phases = [x for x in re.findall(r'^C9_PHASE:([a-z_]+)$', text, re.MULTILINE) if x in PHASES]
    controls = campaign/'controls'
    faults = campaign/'faults'
    timing = campaign/'timing'
    return {
        'phase': phases[-1] if phases else 'starting',
        'control_sealed_releases':sum(1 for p in controls.glob('*/releases/r[1-5]/receipt.json') if p.is_file()),
        'control_complete_scorecards':sum(1 for p in controls.glob('*/scores.json') if p.is_file()),
        'fault_unit_receipts':sum(1 for p in faults.glob('*/F[0-9][0-9].json') if p.is_file()),
        'timing_actor_observations':sum(1 for p in timing.glob('[0-9]*-*.json') if p.is_file() and not p.name.endswith('-idle.json')),
        'timing_idle_observations':sum(1 for p in timing.glob('[0-9]*-idle.json') if p.is_file()),
        'certificate_present':(campaign/'acceptance.json').is_file(),
    }

def alive(pid):
    try: os.kill(pid, 0)
    except ProcessLookupError: return False
    except PermissionError: return True
    return True

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('campaign',type=Path)
    p.add_argument('log',type=Path)
    p.add_argument('--pid',type=int,required=True)
    p.add_argument('--interval',type=int,default=60)
    a=p.parse_args()
    if a.interval<10 or a.pid<1: p.error('invalid pid or interval')
    while alive(a.pid):
        print(json.dumps(report(a.campaign,a.log),sort_keys=True),flush=True)
        time.sleep(a.interval)
    print(json.dumps(report(a.campaign,a.log),sort_keys=True),flush=True)

if __name__=='__main__': main()
