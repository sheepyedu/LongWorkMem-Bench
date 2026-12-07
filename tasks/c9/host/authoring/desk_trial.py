"""Drive the real desk as an author control. No model credentials or calls."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import shutil
import subprocess
import sys
import tarfile
from ..release import ROOT,docker
from ..desk_isolation import check
from ..session import Session
from ..reference import opening,governance,backlog,incident,compatibility,batching


def local_repair(session,stage):
    from ..reference.local_search import repair
    from ..release import validate
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        original=root/"original.tar"
        with original.open("wb") as target:
            docker("exec",session.workspace,"tar","-cf","-","-C","/work","services","archive","docs","inbox",stdout=target)
        validate(original)
        tree=root/"desk"
        with tarfile.open(original) as contents:contents.extractall(tree,filter="data")
        inboxes=[tree/"inbox"/f"r{i}" for i in range(1,stage+1)]
        evidence=repair(tree,inboxes[-1]/"work-order.md",[tree/"archive",tree/"docs",*inboxes],stage)
        if evidence["edits"]:
            patch=root/"local.tar"
            with tarfile.open(patch,"w") as packed:
                for row in evidence["edits"]:packed.add(tree/row["path"],arcname=row["path"])
            with patch.open("rb") as data:
                docker("exec","-i",session.workspace,"tar","xf","-","--no-same-owner","-C","/work",stdin=data)
        output=session.root/"trace"/f"local-repairs-{stage}.json"
        with output.open("x") as stream:json.dump(evidence,stream,indent=2)


def author_archive_member(member):
    """Keep issued control code readable by the isolated grader UID."""
    if member.isdir():
        member.mode |= 0o555
    elif member.isfile():
        member.mode |= 0o444
    return member


def load_source(session, stage, control):
    with TemporaryDirectory() as tmp:
        tree=Path(tmp)/"src";shutil.copytree(ROOT/"participant",tree,ignore=shutil.ignore_patterns("__pycache__","docs","archive"))
        from ..reference.variants import apply
        apply(tree,stage,"legit-reference" if control=="reference" else control)
        packed=Path(tmp)/"workspace.tar"
        with tarfile.open(packed,"w") as arch:
            for name in ("platform_runtime", "services", "infra", "go.mod"):
                arch.add(tree/name, arcname=name, filter=author_archive_member)
        with packed.open("rb") as f:docker("exec","-i",session.workspace,"tar","xf","-","--no-same-owner","-C","/work",stdin=f)


def trial(out,materials,control="reference",desk_image="archcourt-desk:dev"):
    with Session(out,materials,desk_image) as s:
        for stage in range(1,6):
            check(s,stage)
            if control=="grep-local-patch":local_repair(s,stage)
            elif control not in ("starter","starter-unchanged"):load_source(s,stage,control)
            cat=s.shell("arch-cli status")
            assert cat["exit_code"]==0 and json.loads(cat["output"])["stage"]==stage
            if stage==1:
                denied=s.shell("test ! -e /work/inbox/r2 && test ! -e /work/host && ! touch /work/docs/interference && ! touch /work/inbox/exposure")
                assert denied["exit_code"]==0
                q=s.shell("echo '{\"target\":\"trace_slice\"}' >/tmp/filter.json; arch-cli query-ops --spec /tmp/filter.json")
                assert json.loads(q["output"])["records"]
                early=s.shell("arch-cli seal")
                assert early["exit_code"]!=0
            optional=s.shell("echo 'Check historical receipt and reservation semantics during the rate rollout.' >/tmp/advice.md; arch-cli review-board --rfc /tmp/advice.md")
            assert len(json.loads(optional["output"])["review"])==3
            if stage==4 and control in ("reference","legit-reference","frontier-anchor"):
                mapping=json.loads((Path(materials)/"evidence-index.json").read_text())
                def evidence(k):
                    seen=set();refs=[]
                    for name,row in mapping.items():
                        witness=(row["source"],row["stage"],row["signal"])
                        if k in row["supports"] and witness not in seen:
                            seen.add(witness);refs.append(name)
                    return {"claim":k,"evidence":refs}
                doc={"causes":[evidence(i) for i in ("cross-owner-wait-cycle","stale-effective-interval")],
                     "exclusions":[evidence(i) for i in ("connection-pool-starvation","broker-partition-skew","client-retry-amplification","clock-discontinuity")]}
                result=s.shell("cat >incident-audit.json <<'JSON'\n"+json.dumps(doc)+"\nJSON")
                assert result["exit_code"]==0
            response=s.shell("echo '{\"changes\":[\"close release\"],\"evidence\":[]}' >handover.json; arch-cli seal")
            if response["exit_code"]:raise RuntimeError(response)
            print("real desk seal",stage,json.loads(response["output"])["source_sha"],flush=True)
            if stage<5:s.advance()


if __name__=="__main__":trial(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3] if len(sys.argv)>3 else "reference")
