"""Deterministic constrained interleaving, without cross-district ID templates."""
from collections import Counter
from copy import deepcopy
from random import Random

from .generator import MessagePlan
from .schema import DOMAINS, FIELDS
from tasks.protocol import S1V2_SEED

KINDS = {"approve_orphan","approve_paired","approve_ref_only","withdraw","sync_from_team"}
LENGTHS = (56,54,54,52,48,48)
CATEGORIES = ("aborted_draft_rumor","exhibition_or_youth_league_memo","last_season_anecdote",
              "staff_duty_grumble","routine_cosmetic_check")
_ATTEMPTS = {}
_ROUNDS = {}


def arrange(districts, seed):
    signature=tuple((d.desk,tuple((m.shift,tuple(m.commands),len(m.operations)) for m in d.messages)) for d in districts.values())
    for round_id in ([_ROUNDS[signature]] if signature in _ROUNDS else range(100)):
        candidate=deepcopy(districts)
        try:
            _arrange(candidate,seed,round_id)
        except ValueError as exc:
            if "Cannot lay out" not in str(exc): raise
            continue
        _ROUNDS[signature]=round_id
        districts.clear();districts.update(candidate)
        return
    raise ValueError("Cannot lay out six independent districts")


def _arrange(districts, seed, round_id):
    # Rejection sampling affects presentation only, never business order or
    # decisions. An explicit constraint prevents a repeated command-ID codebook.
    chosen=[]
    counts=Counter()
    ds=list(districts.values())
    # Place the shortest, least flexible districts first. Longer packets then
    # have room to avoid the already occupied command positions.
    for di in sorted(range(len(ds)),key=lambda i:(LENGTHS[i],-i)):
        d=ds[di]
        business=sorted(d.messages,key=lambda m:m.shift)
        spare=LENGTHS[di]-len(business)
        if spare < 8:
            raise ValueError(f"Too many business messages in {d.desk}: {len(business)}")
        by={c.cmd_id:c for c in d.commands}
        signature=(round_id,di,tuple((m.shift,tuple(by[c].kind for c in m.commands)) for m in business),tuple(sorted(counts.items())))
        for attempt in ([_ATTEMPTS[signature]] if signature in _ATTEMPTS else range(10000)):
            # Presentation has one independent fixed seed. Alternate roster
            # seeds rename teams without repeating an expensive layout search.
            rng=Random(f"s1v2/3.4/layout/{S1V2_SEED}/{di}/{attempt}"+(f"/{round_id}" if round_id else ""))
            buckets={s:[m for m in business if m.shift==s] for s in range(1,9)}
            for s,bucket in buckets.items():
                # Preserve write/write and source-read/write dependencies;
                # independent business packets may otherwise move freely.
                touches=[]
                for m in bucket:
                    keys={(by[c].team,by[c].field) for c in m.commands}
                    keys|={(by[c].source_team,by[c].field) for c in m.commands if by[c].source_team}
                    touches.append(keys)
                pending=list(range(len(bucket))); ordered_business=[]
                while pending:
                    ready=[i for i in pending if not any(j<i and touches[j]&touches[i] for j in pending)]
                    i=rng.choice(ready);pending.remove(i);ordered_business.append(bucket[i])
                buckets[s]=ordered_business
            for j in range(spare):
                s=rng.randrange(1,9)
                bucket=buckets[s]
                bucket.insert(rng.randrange(len(bucket)+1),MessagePlan("",s,"chat",[],"office_conversation",is_gossip_only=True))
            ordered=[m for s in range(1,9) for m in buckets[s]]
            slots={i for i,m in enumerate(ordered,1) if m.is_gossip_only}
            keys={(by[c].kind,i) for i,m in enumerate(ordered,1) for c in m.commands if by[c].kind in KINDS}
            if any(counts[k]>=2 for k in keys):
                continue
            if any(len(slots&p)/len(slots|p)>.55 for p in chosen):
                continue
            if len(chosen)==5 and len(set.intersection(slots,*chosen))>2:
                continue
            break
        else:
            raise ValueError(f"Cannot lay out independent message identifiers: {d.desk}")
        _ATTEMPTS[signature]=attempt
        counts.update(keys); chosen.append(slots)
        d.messages=ordered
        d.commands=[by[c] for m in ordered for c in m.commands]
        for i,c in enumerate(d.commands):
            if c.kind=="sync_from_team":
                c.value=d.expected(c.source_team,c.source_phase,c.shift,before=i)[FIELDS.index(c.field)]
        physical={(o["team"],o["field"]) for m in d.messages for o in m.operations
                  if o["kind"]=="relative_actual"}
        if any(o["kind"]=="emergency_recheck" for m in d.messages for o in m.operations):
            physical|={(t,f) for t in d.roster for f in ("crate_tag","badge_clerk")}
        targets=sorted({(c.team,c.field) for c in d.commands
                        if c.kind in ("approve_paired","approve_ref_only","sync_from_team")} - physical)
        for mi,m in enumerate(ordered,1):
            m.msg_id=f"M{mi:02}"
            m.channel=rng.choice(("email","chat","phone","radio","slip"))
            for c in m.commands:
                by[c].msg_id=m.msg_id
            m.mixed_gossip=not m.is_gossip_only and rng.random()<.48
            if not (m.is_gossip_only or m.mixed_gossip):
                continue
            category=CATEGORIES[(mi+di)%len(CATEGORIES)]
            team,field=rng.choice(targets)
            forbidden={by[c].value for c in m.commands if by[c].kind in ("approve_ref_only","sync_from_team")}
            # Exclude every applicable phase/baseline, including valid slips;
            # physical relatives are excluded above because their values depend
            # on the participant's own successful shipments.
            actual={d.expected(team,p,m.shift,shipping=shipping)[FIELDS.index(field)]
                    for p in ("qualifier","invitational","final") for shipping in (False,True)}
            value=rng.choice([v for v in DOMAINS[FIELDS.index(field)] if v not in actual|forbidden])
            from .scenario import workshop_sample
            sample=workshop_sample(seed,d.desk,m.msg_id,forbidden)
            clues={
                "aborted_draft_rumor":f"In the hallway, Team {team}'s manager was wondering aloud whether {value} might suit their {field} next time. Then the lunch queue started moving.",
                "exhibition_or_youth_league_memo":f"Team {team}'s youth squad is planning to bring {value} for the {field} at Saturday's exhibition scrimmage.",
                "last_season_anecdote":f"The 2025 scrapbook has Team {team} penciled beside {value} in the {field} column; the photographer remembers the rain that afternoon.",
                "staff_duty_grumble":f"Team {team}'s folder is propping up the lunch-room fan again. The coffee queue reaches the stairs and the sandwiches have arrived.",
                "routine_cosmetic_check":f"At the training bench, the apprentice is polishing {sample['calibration_rack']} and sorting {sample['seal_color']} practice seals beside serial band {sample['serial_band']}.",
            }
            m.gossip_plan=dict(category=category,team=team,field=field,scope="final",decoy_value=value,
                               lot_reference=sample["lot_id"],sample=sample,speakers=["Maren","Soren"],
                               clue=clues[category],question="I remember that conversation over lunch.",
                               boundary=category,allowed_team=team,allowed_field=field)
