"""Reconcile DeepSeek receipts, native Claude events, observed shell results and seals."""
from collections import Counter,defaultdict
import hashlib
import json
import os
from pathlib import Path
import re
from tasks.flagship.artifacts import sha, tree_hash
from tasks.flagship.visibility import audit_desk
from .participant import MODEL, TOOL, MARKERS


def read(path):return json.loads(path.read_bytes())


def rows(path):
    if not path.exists():
        return []
    with path.open() as stream:
        return [json.loads(line) for line in stream]


ESCAPED_LATIN = re.compile(r"(?<!\\)\\u00([a-fA-F0-9]{2})")


def decode_latin_escapes(command):
    return ESCAPED_LATIN.sub(
        lambda match: chr(int(match[1], 16)) if int(match[1], 16) >= 0xA0 else match[0], command)


def audit(run):
    manifest=read(run/'manifest.json');trace=run/'trace'
    expected_model=os.environ.get('LWM_C10_MODEL',MODEL)
    if not expected_model or manifest.get('model')!=expected_model:raise ValueError('manifest model differs from expected provider model')
    if manifest['status']!='complete' or len(manifest['turns'])!=5:raise ValueError('uncompleted trial')
    audit_desk(run)
    usage=defaultdict(list); upstream_calls=defaultdict(dict); seen_orders=set()
    failures=[];trace_hashes=[]; seen_receipts=Counter()
    echoed_calls=defaultdict(dict)
    echo_candidates=defaultdict(dict)
    prompts={s:(trace/f'prompt-{s}.txt').read_text() for s in range(1,6)}
    for file in sorted(trace.glob('api-*.json')):
        r=read(file);stage=r['turn']
        seen_receipts[stage]+=1
        trace_hashes.append({'file':file.name,'sha256':sha(file)})
        req=r.get('request')
        if req is None:
            if r.get('status') == 200 or 'response' in r:
                raise ValueError('successful provider receipt has no upstream request')
            failures.append({'n':r['n'],'turn':stage,'status':r.get('status'),
                             'kind':r.get('failure_kind','request not forwarded')})
            continue
        if req['model']!=expected_model or any(t['function']['name']!=TOOL for t in req.get('tools',[])):raise ValueError('unexpected upstream tool or model')
        serialized=json.dumps(req,ensure_ascii=False)
        if any(m in serialized for m in MARKERS):raise ValueError('private marker in upstream input')
        candidates=echo_candidates[stage]
        if candidates:
            for message in req['messages']:
                for call in message.get('tool_calls') or []:
                    ident=call['id']
                    f=call['function']
                    if ident in candidates and f['name']==TOOL and json.loads(f['arguments'])==candidates[ident]:
                        echoed_calls[stage].setdefault(ident, file.name)
        if 'response' not in r:
            failures.append({'n':r['n'],'turn':r['turn'],'status':r.get('status'),'kind':r.get('failure_kind','missing receipt')});continue
        if r['response']['model']!=expected_model:raise ValueError('provider identity changed')
        if any(m.get('role')=='user' and m.get('content')==prompts[stage] for m in req['messages']):
            seen_orders.add(stage)
        usage[stage].append(r['response']['usage'])
        for tool in (r['response']['choices'][0]['message'].get('tool_calls') or []):
            f=tool['function']
            if tool['id'] in upstream_calls[stage]:
                raise ValueError('duplicate provider tool ID')
            args=json.loads(f['arguments'])
            upstream_calls[stage][tool['id']]=(f['name'],args)
            if f['name']==TOOL and isinstance(args.get('command'),str):
                decoded=decode_latin_escapes(args['command'])
                if decoded!=args['command']:
                    echo_candidates[stage][tool['id']]={**args,'command':decoded}
    report=[];ledger=[]
    for shift in manifest['turns']:
        s=shift['stage'];native=rows(trace/f'turn-{s}.jsonl');commands=rows(trace/f'tools-{s}.jsonl')
        for name in (f'turn-{s}.jsonl',f'tools-{s}.jsonl',f'prompt-{s}.txt',f'turn-{s}.stderr'):
            p=trace/name
            if p.exists():trace_hashes.append(dict(file=name,sha256=sha(p)))
        init=[x for x in native if x.get('subtype')=='init']
        if len(init)!=1 or init[0]['session_id']!=manifest['session'] or init[0]['tools']!=[TOOL]:raise ValueError('native permissions or session identity differ')
        if sha(trace/f'prompt-{s}.txt')!=shift['context']:raise ValueError('order digest differs')
        if s not in seen_orders:raise ValueError('original customer order absent from upstream requests')
        if shift['requests']!=seen_receipts[s]:raise ValueError('native request count differs from bridge')
        upstream=upstream_calls[s];calls={};results={};compacts=[];final=[];texts=[]
        for event in native:
            if event.get('session_id') not in (None,manifest['session']):raise ValueError('session changed')
            if event.get('subtype')=='compact_boundary':compacts.append(event['uuid'])
            if event['type']=='result':
                if event.get('is_error'):raise ValueError('native turn error')
                final.append(event['result'])
            for block in event.get('message',{}).get('content',[]):
                if not isinstance(block,dict):continue
                if block['type']=='tool_use':
                    if block['id'] in calls:
                        raise ValueError('duplicate native tool ID')
                    calls[block['id']]=(block['name'],block['input'])
                elif block['type']=='tool_result':
                    if block['tool_use_id'] in results:
                        raise ValueError('duplicate native tool result')
                    results[block['tool_use_id']]=block
                elif block['type']=='text' and event['type']=='assistant':texts.append(block['text'])
        if set(calls)!=set(upstream) or set(results)!=set(calls):
            raise ValueError('upstream/native call identity mismatch')
        normalizations=[]
        for ident,(name,args) in calls.items():
            if (name,args)==upstream[ident]:
                continue
            echo=echoed_calls[s].get(ident)
            if name!=TOOL or not echo or args!=echo_candidates[s][ident]:
                raise ValueError('upstream/native call identity mismatch')
            normalizations.append(dict(id=ident,kind='latin_unicode_escape_decoded',echo=echo))
        shell=Counter((r['command'],r['exit'],r['shown']) for r in commands)
        rejected=[]
        for ident,(name,args) in calls.items():
            b=results[ident]
            if b.get('is_error') is True:
                rejected.append(dict(id=ident,name=name,reason=str(b.get('content'))[:350]))
                continue
            if name!=TOOL:
                raise ValueError('undeclared native tool was not rejected')
            content=b['content']
            decoded=json.loads(content[0]['text'] if isinstance(content,list) else content)
            key=(args['command'],decoded['exit_code'],decoded['output'])
            if shell[key]<1:raise ValueError('visible shell result differs from native exchange')
            shell[key]-=1
        if any(shell.values()):raise ValueError('unreconciled execution')
        if len(final)!=1:raise ValueError('missing or ambiguous native closing message')
        if sha(run/'artifacts'/(shift['source']+'.tar.gz'))!=shift['source']:raise ValueError('source changed')
        if shift['binary'] and tree_hash(run/f'releases/r{s}')!=shift['binary']:raise ValueError('binary changed')
        use=usage[s]
        cache=[(u.get('prompt_tokens_details') or {}).get('cached_tokens') for u in use]
        report.append(dict(stage=s,requests=len(use),native_shell_requests=len(calls),executed=len(commands),rejected=rejected,
            client_normalizations=normalizations,nonzero=sum(r['exit']!=0 for r in commands),input=sum(u['prompt_tokens'] for u in use),
            cached=(sum(n for n in cache if n is not None)
                    if expected_model != MODEL or all(n is not None for n in cache) else None),
            cache_usage_receipts=sum(n is not None for n in cache),cache_receipts=sum(n is not None for n in cache),output=sum(u['completion_tokens'] for u in use),
            max_input=max(u['prompt_tokens'] for u in use),native_compactions=len(compacts),summary=final[0],intermediate_statements=texts,
            source=shift['source'],binary=shift['binary']))
        for i,r in enumerate(commands,1):
            ledger.append(dict(stage=s,index=i,**r))
    dest=run/'audit';dest.mkdir(exist_ok=True)
    (dest/'claude-turns.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    (dest/'trace-digests.json').write_text(json.dumps(trace_hashes,indent=2))
    (dest/'transport-errors.json').write_text(json.dumps(failures,indent=2))
    (dest/'all-operations.jsonl').write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in ledger))
    return report
