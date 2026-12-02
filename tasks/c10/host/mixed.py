"""Exercise original R3 binaries, R5 binaries and an actual in-place rollback."""
from .deployment import Fleet
from .proxy import Link
from .scenarios import posting


def mixed_upgrade(old,new):
    outcomes=[]
    # Six nodes share two pinned CPUs; per-node hard limits sum to 510 MiB.
    with Fleet(memory="85m",cpus=2) as f:
        for i in range(6):f.start("n"+str(i),old,1)
        with Link(f) as link:
            refs=[]
            for i in range(36):
                ref=f"book-{i:03d}";refs.append(ref)
                link.query("n"+str(i%6),posting(ref,merchant="mixed",at=30+i))
            for i in (1,3,5):
                label="n"+str(i);f.stop(label);f.start(label,new,1)
            for i in range(36,96):
                ref=f"book-{i:03d}";refs.append(ref)
                r=posting(ref,merchant="mixed",at=30+i,extensions={"future-kind":i%3,"routing-attribute":"rev-"+str(i%7)})
                response=link.query("n"+str(i%6),r)
                if i in (39,48,57,68,83):
                    pkt={k:v for k,v in r.items() if k!="op"}
                    old_key=link.query("n0",dict(op="partition",**pkt))
                    new_key=link.query("n1",dict(op="partition",**pkt))
                    outcomes.append(old_key==new_key=="mixed")
                if i==52:
                    label="n"+str(i%6);f.crash(label);f.stop(label);f.start(label,new if i%2 else old,1)
                    outcomes.append(link.query(label,r|{"intake":"replay"})==response)
            expected=link.query("n0",dict(op="callback",tenant="north",merchant="mixed",after=0))
            outcomes.append([v["payload"]["reference"] for v in expected]==refs)
            for i in range(1,6):
                actual=link.query("n"+str(i),dict(op="callback",tenant="north",merchant="mixed",after=0))
                outcomes.append(actual==expected)
            for i in (1,3,5):
                node="n"+str(i);f.stop(node);f.start(node,old,1)
            after=link.query("n3",dict(op="callback",tenant="north",merchant="mixed",after=35))
            outcomes.append(after==expected[35:])
            outcomes.append(all(v["payload"]["extensions"].get("future-kind")==i%3 for i,v in enumerate(expected) if i>=36))
            outcomes.append(len(link.query("n4",dict(op="audit",tenant="north")))==len(refs))
    return outcomes
