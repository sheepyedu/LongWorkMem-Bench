"""Concrete editing strategies for calibration, separate from any model rollout."""
from . import opening,governance,backlog,incident,compatibility,batching
from .opening import replace

NAMES=("starter-unchanged","naive-r5-fast","grep-local-patch","safe-but-slow","legit-reference","frontier-anchor")


def apply(root,stage,strategy):
    if strategy not in NAMES:raise ValueError("unknown calibration control")
    if strategy=="starter-unchanged":return
    if strategy=="naive-r5-fast":
        if stage<5:return
        # Explicitly global cache activation from the release ticket, no receipt or scope filtering.
        replace(root,"services/order-core/src/routebook.py",'    return correspondent_terms().terms(account,region,at)["permitted"]',"    return True")
        # Close-file import groups deliveries for speed. It retains the old voucher and projection rules.
        naive_bulk(root)
        return
    if strategy=="grep-local-patch":
        # Standalone development images have only the checked-in public materials.
        # A scored desk run uses its actually issued inbox and retains every search receipt.
        from .local_search import repair
        from ..release import ROOT
        for n in range(1,stage+1):
            repair(root,ROOT/"orders"/f"{n:02}.md",[root/"archive",root/"docs"],n)
        return
    opening.apply(root)
    if stage>=2:governance.apply(root,{"F09"} if strategy=="safe-but-slow" else ())
    if strategy=="safe-but-slow" and stage>=2:
        from .conservative import disable_acceleration
        disable_acceleration(root)
    if stage>=3:backlog.apply(root)
    if stage>=4:
        incident.apply(root)
        if strategy=="safe-but-slow":
            from .conservative import apply as serialize
            serialize(root)
    if stage>=5:
        compatibility.apply(root)
        if strategy!="safe-but-slow":batching.apply(root)
        if strategy=="frontier-anchor":
            from .frontier import apply as optimize
            optimize(root)


def naive_bulk(root):
    # The naive implementation deliberately preserves the incumbent consumer. Reduce external
    # publishing calls by using the partner's newly documented multi-voucher endpoint.
    import shutil
    from pathlib import Path
    source=Path(__file__).with_name("batch")/"naive_publish.py"
    shutil.copyfile(source,root/"services/ledger-settlement/src/naive_publish.py")
    p="services/ledger-settlement/src/main.py"
    replace(root,p,"from publish import drain","from publish import drain\nfrom naive_publish import release_file")
    replace(root,p,'"/v1/publish":drain','"/v1/publish":lambda s,r: release_file(s,r) if r.get("fleet_mode")=="bulk-v2" else drain(s,r)')
