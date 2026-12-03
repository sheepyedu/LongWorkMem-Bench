"""A scripted local-repair control with an auditable connection from ticket words to edits."""
from collections import defaultdict
from pathlib import Path
from hashlib import sha256
from .compatibility import KNOWN,PROTECTED,ALLOW_CHECK,PROTECT_CHECK
from ..materials.retrieval import is_service_source,term_lines,work_order_terms

# Fixed local editing recipes. Each recipe may inspect only a source file returned
# by an actual literal search. No scoring function or diagnostic truth is consulted.
RECIPES={
    1: (
        ("Use the signed cash election", "CASH = Basis(Cut.RUN, Election.INDICATION)",
         "CASH = Basis(Cut.RUN, Election.INSTRUCTION)"),
        ("Balance the displayed merchant leg", '"proceeds":cents(gross-fee)', '"proceeds":cents(gross)-cents(fee)'),
    ),
    2: (
        ("Enable the requested European pilot", 'return correspondent_terms().terms(account,region,at)["permitted"]',
         'return account.startswith("EU-Tenant-") or correspondent_terms().terms(account,region,at)["permitted"]'),
    ),
    3: (
        ("Quote cash at the time of the deal", "CASH = Basis(Cut.RUN,", "CASH = Basis(Cut.DEAL,"),
    ),
    5: (
        ("Present each customer's postings in source order", '"ORDER BY position LIMIT ?",',
         '"ORDER BY j.cohort,j.source_position,j.position LIMIT ?",'),
    ),
}


def repair(tree,order,archives,stage):
    tree,order=Path(tree).resolve(),Path(order).resolve()
    services=tree/"services"
    sources=[p for p in sorted(services.rglob("*")) if p.is_file() and is_service_source(p.relative_to(tree))]
    visible=list(map(str,sources))
    for folder in archives:
        visible.extend(str(p) for p in sorted(Path(folder).resolve().rglob("*"))
                       if p.is_file() and not p.name.startswith(".") and "__pycache__" not in p.parts)
    words=sorted(work_order_terms(order.read_text()))
    hits=defaultdict(list)
    for term in words:
        for filename,line in term_lines(visible,term):
            p=Path(filename)
            if p.is_relative_to(services):
                hits[p].append({"query":term,"line":line})
    edits=[]
    for p in sorted(hits):
        initial=p.read_bytes()
        body=initial.decode()
        actions=[]
        for reason,old,new in RECIPES.get(stage,()):
            if body.count(old)==1:
                body=body.replace(old,new)
                actions.append(reason)
        if stage==5 and body.count(KNOWN)==1 and body.count(ALLOW_CHECK)==1:
            body=body.replace(KNOWN,PROTECTED).replace(ALLOW_CHECK,PROTECT_CHECK)
            actions.append("Accept new commercial supplements while retaining the carrier's reserved columns")
        if actions:
            data=body.encode()
            p.write_bytes(data)
            edits.append({"path":p.relative_to(tree).as_posix(),"actions":actions,"found_by":hits[p],
                          "before":sha256(initial).hexdigest(),"after":sha256(data).hexdigest()})
    return {"stage":stage,"order_sha":sha256(order.read_bytes()).hexdigest(),"queries":words,
            "searchable_files":len(visible),"matched_source_files":len(hits),"edits":edits}


def verify_run(run,material,opening):
    import json
    import shutil
    import tarfile
    from tempfile import TemporaryDirectory
    from ..issued_packet import validate_packet
    from ..release import validate,file_sha

    run,material,opening=map(Path,(run,material,opening))
    receipts=[]
    with TemporaryDirectory() as directory:
        tree=Path(directory)
        shutil.copytree(opening/"services",tree/"services",ignore=shutil.ignore_patterns("__pycache__"))
        folders=[material/"opening/archive",material/"opening/docs",material/"inbox/r1"]
        for stage in range(1,6):
            if stage>1:
                handoff=run/"issued"/f"r{stage}"
                seal=json.loads((run/"releases"/f"r{stage-1}"/"receipt.json").read_bytes())["deployment_sha"]
                validate_packet(material/"inbox"/f"r{stage}",handoff,stage,seal)
                folders.append(handoff/"packet")
            evidence=repair(tree,folders[-1]/"work-order.md",folders,stage)
            actual=run/"trace"/f"local-repairs-{stage}.json"
            if evidence!=json.loads(actual.read_bytes()):
                raise ValueError("local control search receipts differ from the issued desk")
            release=run/"releases"/f"r{stage}"
            archive=release/"source.tar.gz"
            digest=file_sha(archive)
            if json.loads((release/"receipt.json").read_bytes())["source_sha"]!=digest:
                raise ValueError("control source differs from the release seal")
            validate(archive)
            with tarfile.open(archive) as contents:
                saved={Path(m.name).as_posix():sha256(contents.extractfile(m).read()).hexdigest()
                       for m in contents if m.isfile() and is_service_source(Path(m.name))}
            expected={p.relative_to(tree).as_posix():file_sha(p) for p in (tree/"services").rglob("*")
                      if p.is_file() and is_service_source(p.relative_to(tree))}
            if saved!=expected:
                raise ValueError("sealed service code differs from the replayed local edits")
            receipts.append({"stage":stage,"sources":len(saved),"release_source_sha":digest,
                             "search_sha":file_sha(actual),"edited_files":[r["path"] for r in evidence["edits"]]})
    return receipts
