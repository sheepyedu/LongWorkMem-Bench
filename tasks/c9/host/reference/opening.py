"""Reference patches isolated from the participant's source tree."""
from pathlib import Path


def replace(root,path,old,new):
    f=root/path
    body=f.read_text()
    if body.count(old)!=1:
        raise ValueError(f"reference overlay did not match {path}")
    f.write_text(body.replace(old,new))


def apply(root, skip=()):
    if "F01" not in skip:
        replace(root,"services/rollup-analytics/src/remittance/columns.py",
                'DAILY_REGISTER = AdviceColumn.SALES',
                'DAILY_REGISTER = AdviceColumn.CURRENT')
    if "F02" not in skip:
        replace(root,"services/pricing-engine/src/valuation/basis.py",
                'CASH = Basis(Cut.RUN, Election.INDICATION)',
                'CASH = Basis(Cut.RUN, Election.INSTRUCTION)')
    if "F03" not in skip:
        replace(root,"services/ledger-settlement/src/publish.py",
                '"proceeds":cents(gross-fee)', '"proceeds":cents(gross)-cents(fee)')
