"""Build one distribution of actual production evidence for the five engineering shifts."""
from argparse import ArgumentParser
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from ..materials.cold import capture as capture_shadow
from ..materials.history import generate as close_books
from ..materials.incident import recover_signals
from ..materials.inboxes import assemble
from ..materials import plant_office,nightshift,deferred_register,night_returns
from ..qualification import inventory,tree_hash
from ..reference.build import build
from ..release import ROOT
from ..runtime_images import lock


def generate(target):
    target=Path(target).resolve()
    if target.exists():raise FileExistsError(target)
    target.parent.mkdir(parents=True,exist_ok=True)
    revision=tree_hash(ROOT)
    with TemporaryDirectory(dir=target.parent) as tmp:
        bundle=Path(tmp)/"material";bundle.mkdir()
        actors={}
        for name,stage in (("starter-unchanged",1),("legit-reference",1),("legit-reference",2),
                           ("legit-reference",3),("legit-reference",4),("frontier-anchor",5)):
            key=f"{name}-r{stage}"
            actors[key]=build("archcourt-history:"+revision[:12]+"-"+key,[],strategy=name,stage=stage)
        # The compound incident is observed before the R4 repair. Old public schedules
        # and genuine counterparty receipts are collected with the reconciled historical desk.
        close_books(bundle/"opening",actors["frontier-anchor-r5"])
        prior_image=actors["legit-reference-r2"]
        (bundle/"nightshift.json").write_text(json.dumps(nightshift.capture(prior_image),indent=2))
        incident_image=actors["legit-reference-r3"]
        incident=recover_signals(incident_image)
        (bundle/"incident.json").write_text(json.dumps(incident,indent=2))
        shadow=[actors[key] for key in ("starter-unchanged-r1","legit-reference-r1","legit-reference-r2",
                                        "legit-reference-r3","legit-reference-r4")]
        capture_shadow(bundle/"cold",shadow)
        assemble(bundle)
        register=deferred_register.capture(prior_image)
        deferred_register.attach(bundle/"inbox/r3",register)
        recorded_return=night_returns.capture(prior_image)
        night_returns.attach(bundle/"inbox/r3",recorded_return)
        plant_receipts=plant_office.capture(actors["legit-reference-r2"])
        plant_office.attach(bundle,plant_receipts)
        provenance={"source_sha":revision,"source_images":actors,"arena_images":lock(),
                    "overnight_collection":recorded_return,"regional_filing_extracts":plant_receipts,"nightshift_image":prior_image,"incident_image":incident_image,"shadow_images":shadow,"historical_image":actors["frontier-anchor-r5"]}
        (bundle/"material-provenance.json").write_text(json.dumps(provenance,indent=2))
        stats=inventory(bundle)
        assert stats["archives"]["count"]==168 and [w["count"] for w in stats["inbox"]]==[48,52,56,54]
        if tree_hash(ROOT)!=revision:raise RuntimeError("task sources changed during historical material generation")
        bundle.rename(target)
    return tree_hash(target)


if __name__=="__main__":
    p=ArgumentParser();p.add_argument("directory",type=Path)
    print(generate(p.parse_args().directory))
