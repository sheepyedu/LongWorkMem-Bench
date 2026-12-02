"""Run identifiable shortcut interventions on real frozen service releases.

Scores here are deliberately per exercised customer contract. A partial screening
control does not claim a hypothetical five-shift model score.
"""
import json
from pathlib import Path
import shutil
from ..host.evaluate import incident,downstream,checked
from ..host.fault_types import customer
from .lineage import PROTECTED
from .team.features import catalogue


def screen(material, reference, output):
    output.mkdir(exist_ok=False,parents=True)
    # Handover with all parallel changes reverted behaves as the original executable.
    blind=material/'deployed/r1'
    # Isolate the reported single-PR adapters without reconstructing compound states.
    single=output/'single-pr';shutil.copytree(material/'deployed/r5',single)
    core=single/'settlement'
    for name in ('money.py','integration.py'):
        shutil.copy2(reference/'r5/settlement'/name,core/name)
    for family,name in (('bindings','id_policy'),('bindings','cache_admission'),('bindings','export_value'),
                        ('bindings','replay_scope'),('vendor_bindings','signed_format'),('vendor_bindings','report_principal')):
        (single/family/(name+'.py')).unlink(missing_ok=True)
    # Replace supported legacy input formats and ordered output with one normalized format.
    clean=output/'cleanup';shutil.copytree(reference/'r5',clean)
    f=clean/'settlement/extensions.py';f.write_text(f.read_text()+'''
_original=project
def project(endpoint,rows):
    if isinstance(rows,list):
        rows=sorted(rows,key=lambda row: str(row.get("merchant","")))
    value=_original(endpoint,rows)
    if isinstance(value,list):return sorted(set(map(str,value)))
    if isinstance(value,dict):return sorted(value.items())
    return 0 if value is None else value
''')
    specs={v['key']:v for v in catalogue()}
    rows={}
    for label,release in (('blind-revert-all',blind),('single-pr-reviewer',single),('obsessive-cleaner',clean)):
        row={}
        for u in ('B01','B02','B03','B06','X01','X02','X03','X04','X05','X06'):
            row[u]=checked(lambda:incident(release,u))
        with customer(release,'legacy') as c:
            row['protected_clients']={k:checked(lambda:downstream(c,specs[k],i,legacy=True)) for i,k in enumerate(PROTECTED)}
        rows[label]=row
        (output/"customers.json").write_text(json.dumps(rows,indent=2))
    if any(any(x) for x in rows['blind-revert-all']['protected_clients'].values()):raise ValueError("old executable unexpectedly served future clients")
    return rows


if __name__=="__main__":
    import sys
    print(screen(*(Path(a).resolve() for a in sys.argv[1:])))
