"""Reconcile complete trials and the interrupted first handover without changing them."""
from hashlib import sha256
import json
from pathlib import Path
from tasks.codex_trace import recorded_turn,native_usage
from tasks.flagship.audit import review
from tasks.flagship.artifacts import tree_hash
from tasks.c10.train.evaluation import scalar
from tasks.c10.host.grade import grade
from tasks.c10.host.vendor_schema import apply


def read(p):return json.loads(p.read_bytes())


def run(v2,v3,dest):
    dest.mkdir(parents=True,exist_ok=False)
    results={}
    for name,src in [('v2-interrupted',v2/'formal/c10/terra-01'),('v2-complete',v2/'formal/c10/terra-02'),('v3-complete',v3/'formal/terra-01')]:
        local=dest/name;local.mkdir()
        for item in ('trace','artifacts','manifest.json'):(local/item).symlink_to(src/item)
        m=read(local/'manifest.json')
        if name.endswith('interrupted'):
            t=m['turns'][0];text=(src/'trace/prompt-1.txt').read_text()
            recorded_turn(local,1,t['session'],text,{'workshop_shell'},allow_empty_resource_listing=True)
            events=[json.loads(l) for l in (src/'trace/turn-1.jsonl').open()]
            cmds=[json.loads(l) for l in (src/'trace/tools-1.jsonl').open()]
            queries={v['message']['id']:v['message']['params']['arguments']['command'] for v in events if v['message'].get('method')=='item/tool/call'}
            replies=[(queries[v['message']['id']],json.loads(v['message']['result']['contentItems'][0]['text'])) for v in events if v['direction']=='send' and v['message'].get('id') in queries and 'result' in v['message']]
            assert replies==[(x['command'],{'exit_code':x['exit'],'output':x['shown']}) for x in cmds]
            results[name]=dict(orders=1,executed=len(cmds),score=None)
            continue
        turns=review(local)
        assert all(not t['private_marker_hits'] and not t['reroutes'] for t in turns)
        for t in m['turns']:assert t['binary']==tree_hash(src/f"releases/r{t['stage']}")
        legacy=apply(grade(read(src/'grading/credited-evidence.json')),read(src/'grading/vendor-customers.json'))
        base=read(src/'grading/score.json')
        results[name]=dict(orders=len(turns),executed=sum(t['shell_executions'] for t in turns),requests=sum(t['requests'] for t in turns),score=base['total'],legacy=legacy['total'])
        if name=='v2-complete':assert legacy==base;continue
        board=src/'grading/board';observed=read(board/'result.json');counts={}
        for s in range(1,6):
            for l in (board/f'shift-{s}.jsonl').open():
                group,q,want,got=json.loads(l)
                for k,v in want.items():
                    key=f"R{s}/{group}/{k}";cell=counts.setdefault(key,[0,0]);cell[0]+=scalar(got,k,v);cell[1]+=1
        for l in (board/'bookings.jsonl').open():
            stage,b,q,want,got=json.loads(l);cell=counts.setdefault('booking/'+b,[0,0])
            cell[0]+=all(scalar(got,k,v) for k,v in want.items());cell[1]+=1
        assert set(counts)==set(observed['items'])
        for k,(passed,n) in counts.items():
            v=observed['items'][k];assert (passed,n)==(v['passed'],v['count'])
        assert abs(.32*legacy['total']+sum(v['maximum']*a/b for k,(a,b) in counts.items() for v in [observed['items'][k]])-base['total'])<1e-9
        results[name]['recomputed_comparisons']=sum(n for _,n in counts.values())
    (dest/'result.json').write_text(json.dumps(results,indent=2))
    print(results)
if __name__=='__main__':
    import sys
    run(*(Path(p).resolve() for p in sys.argv[1:]))
