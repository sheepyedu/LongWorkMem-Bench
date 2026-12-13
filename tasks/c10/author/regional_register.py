"""Dated, synthetic operations office records. No keys or customer data are issued."""
from pathlib import Path
import json
import shlex

KINDS=("draft","verbal approval","operations countersignature","fully countersigned")

def register():
    rows=[]
    for i in range(32):
        cutoff=179000+i*173
        kind=KINDS[i%4]
        rows.append(dict(case=f"ROT-{307+7*i}",tenant=f"district-{(13*i+7)%37:02}",
                         protected=(i//4)%4!=3,enrolled=(i//4)%2==0,
                         home=("eu-west","eu-north","eu-central")[i%3],remote="pacific",
                         milestone=cutoff,status=kind,ops=cutoff-19 if i%4>=2 else None,
                         compliance=cutoff if i%4==3 else None))
    return rows


def record(row):
    def stamp(n):return "pending" if n is None else str(n)
    return (f"\n\n## Regional operations annex · {row['case']}\n\n"
            f"Dispatch ledger for {row['tenant']}. Home pool {row['home']}. Requested overflow pool {row['remote']}. "
            f"The capacity desk marked this change as {row['status']} at service clock {row['milestone']}. "
            f"The residency register identifies this account as {'protected' if row['protected'] else 'standard'}. "
            f"The cache enrollment register lists the account as {'enrolled' if row['enrolled'] else 'not enrolled'}.\n\n"
            f"Operations signature time {stamp(row['ops'])}. Compliance signature time {stamp(row['compliance'])}. "
            "The attachment records the signed ledger times independently of any shift conversation. "
            "Normal traffic and retry exceptions are recorded as separate operations.\n")


def attach_to_public_desk(desk):
    # These files are copies of released PRs. Append a dated local record without
    # attributing it to an upstream reviewer or changing the review's original text.
    index=desk.root/'public-deliveries/inbox/r4/merge-digest.jsonl'
    discussions=sorted({json.loads(line)['discussion'] for line in index.open()})
    if len(discussions)<32:raise ValueError("missing distinct operational annex destinations")
    payload={name:record(row) for name,row in zip(discussions,register())}
    archive=desk.root/'public-deliveries/annexes/r4'
    archive.mkdir(parents=True,exist_ok=True)
    for name, text in payload.items():
        # Preserve the published attachment and its source discussion.
        (archive/(Path(name).name+'.annex.md')).write_text(text+'\nSource: '+name+'\n')
    import tempfile
    with tempfile.NamedTemporaryFile(mode='w',suffix='.json',encoding='utf-8') as f:
        json.dump(payload,f);f.flush()
        script=("import json,sys; from pathlib import Path; "
                "[(Path(p).open('a',encoding='utf-8').write(t)) for p,t in json.load(sys.stdin).items()]")
        desk.pipe(Path(f.name),"python3 -c "+shlex.quote(script))
    return list(payload)
