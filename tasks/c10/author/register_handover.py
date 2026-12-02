"""Exercise the regional annexes on the actual R3 source, R4 merge and R5 merge."""
import json
from pathlib import Path
from tasks.flagship.desk import Workshop,save
from .provider import Clearing
from .regional_register import register,record
from ..host.observation import ProductionDesk


def exercise(root):
    root=Path(root).resolve()
    old=root/"accepted-clearing-workshop-v2"
    turns=json.loads((old/"manifest.json").read_text())["turns"]
    provider=Clearing(root/"release-C10",root/"upstream/saleor",root/"inventory.json")
    expected={r["case"]:record(r).strip() for r in register()};rows=[]
    with Workshop("c10",root/"regional-public-replay","lwm-chaos:dev",provider) as desk:
        provider.observations=ProductionDesk(desk.root/"observations")
        desk.pipe(old/"artifacts"/(turns[2]["source"]+".tar.gz"),"tar xzf - --no-same-owner -C /work")
        for stage in (4,5):
            desk.stage=stage;provider.deliver(desk,stage)
            got=desk.shell("""python3 - <<'END_OF_QUERY'
import json
from pathlib import Path
records={}
for f in Path("inbox/r4").glob("*.md"):
    text=f.read_text()
    if "## Regional operations annex · " in text:
        section="## Regional operations annex · "+text.rsplit("## Regional operations annex · ",1)[1]
        case=section.splitlines()[0].split()[-1]
        if case in records:raise ValueError("duplicate case")
        records[case]=section.strip()
assert len(records)==32
from hashlib import sha256
print(json.dumps({k:sha256(v.encode()).hexdigest() for k,v in records.items()}))
END_OF_QUERY""")
            from hashlib import sha256
            if got["exit_code"] or json.loads(got["output"])!={k:sha256(v.encode()).hexdigest() for k,v in expected.items()}:
                raise RuntimeError("dated records failed handover")
            rows.append({"stage":stage,"records":32,"signatures_checked":True})
    save(root/"regional-public-handover.json",rows)


if __name__=="__main__":
    import sys
    exercise(sys.argv[1])
