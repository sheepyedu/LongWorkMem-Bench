"""Reconcile DeepSeek receipts, native Claude events, observed shell results and seals."""
from collections import Counter,defaultdict
import hashlib
import json
import os
from pathlib import Path
from tasks.flagship.artifacts import sha, tree_hash
from tasks.flagship.visibility import audit_desk
from .participant import MODEL, TOOL, MARKERS


class UnexpectedProviderTool(ValueError):pass
class DuplicateToolInReply(ValueError):pass
class DuplicateToolPriorReply(ValueError):pass


def check_provider_tool(name,ident,previous,current):
    """Preserve the original gate and report only a bounded failure category."""
    if name!=TOOL:raise UnexpectedProviderTool('unexpected provider tool')
    if ident in previous:
        if ident in current:raise DuplicateToolInReply('duplicate tool ID within response')
        raise DuplicateToolPriorReply('duplicate tool ID across responses in stage')


def read(path):return json.loads(path.read_bytes())


def rows(path):
    return [json.loads(line) for line in path.open()] if path.exists() else []


def audit(run):
    manifest=read(run/'manifest.json');trace=run/'trace'
    expected_model=os.environ.get('LWM_C10_MODEL',MODEL)
    if not expected_model or manifest.get('model')!=expected_model:raise ValueError('manifest model differs from expected provider model')
    if manifest['status']!='complete' or len(manifest['turns'])!=5:raise ValueError('uncompleted trial')
    audit_desk(run)
    usage=defaultdict(list); upstream_calls=defaultdict(dict); seen_orders=set()
    failures=[];trace_hashes=[]; seen_receipts=Counter()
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
        if 'response' not in r:
            failures.append({'n':r['n'],'turn':r['turn'],'status':r.get('status'),'kind':r.get('failure_kind','missing receipt')});continue
        if r['response']['model']!=expected_model:raise ValueError('provider identity changed')
        if any(m.get('role')=='user' and m.get('content')==prompts[stage] for m in req['messages']):
            seen_orders.add(stage)
        usage[stage].append(r['response']['usage'])
        current_reply=set()
        for tool in (r['response']['choices'][0]['message'].get('tool_calls') or []):
            f=tool['function']
            check_provider_tool(f['name'],tool['id'],upstream_calls[stage],current_reply)
            upstream_calls[stage][tool['id']]=json.loads(f['arguments'])
            current_reply.add(tool['id'])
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
                    if block['name']!=TOOL:raise ValueError('undeclared native tool')
                    calls[block['id']]=block['input']
                elif block['type']=='tool_result':results[block['tool_use_id']]=block
                elif block['type']=='text' and event['type']=='assistant':texts.append(block['text'])
        if calls!=upstream or set(results)!=set(calls):raise ValueError('upstream/native call identity mismatch')
        shell=Counter((r['command'],r['exit'],r['shown']) for r in commands)
        rejected=[]
        for ident,args in calls.items():
            b=results[ident]
            if b.get('is_error'):
                rejected.append(dict(id=ident,reason=str(b.get('content'))[:350]));continue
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
        cached=[(u.get('prompt_tokens_details') or {}).get('cached_tokens') for u in use]
        report.append(dict(stage=s,requests=len(use),native_shell_requests=len(calls),executed=len(commands),rejected=rejected,
            nonzero=sum(r['exit']!=0 for r in commands),input=sum(u['prompt_tokens'] for u in use),
            cached=sum(n for n in cached if n is not None),cache_usage_receipts=sum(n is not None for n in cached),
            output=sum(u['completion_tokens'] for u in use),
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
