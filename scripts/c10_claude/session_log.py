"""Produce a local chronological review copy of every provider and workstation exchange."""
import json
from pathlib import Path
from .audit import rows,read


def write(run,dest):
    dest.mkdir(exist_ok=True,parents=True)
    for stage in range(1,6):
        trace=run/'trace';p=trace/f'turn-{stage}.jsonl'
        if not p.is_file():continue
        native=rows(p)
        tools=rows(trace/f'tools-{stage}.jsonl')
        events=[]
        for d in native:
            for b in d.get('message',{}).get('content',[]):
                if not isinstance(b,dict):continue
                if b.get('type')=='text' and d['type']=='assistant': events.append(('Assistant',b['text']))
                if b.get('type')=='tool_use': events.append(('Requested '+b['id'],b['input'].get('command',str(b['input']))))
                if b.get('type')=='tool_result':events.append(('Returned '+b['tool_use_id'],b['content'][0]['text'] if isinstance(b['content'],list) else b['content']))
            if d.get('subtype')=='compact_boundary':events.append(('Native compaction',json.dumps(d)))
            if d.get('type')=='result':events.append(('Turn result',d.get('result','')))
        (dest/f'shift-{stage}-native.md').write_text(''.join(f'\n## {i}. {label}\n\n{value}\n' for i,(label,value) in enumerate(events,1)))
        (dest/f'shift-{stage}-shell.md').write_text(''.join(f"\n## {i}. Exit {r['exit']}\n\n{r['command']}\n\nOutput\n\n{r['output']}\n" for i,r in enumerate(tools,1)))
if __name__=='__main__':
    import sys
    write(Path(sys.argv[1]),Path(sys.argv[2]))
