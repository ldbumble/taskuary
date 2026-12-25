"Throwaway: one invented coding task and one invented report run in the demo world, their steps read off a made-up CLI log. seed_replay.py <db home>"
import json, sys, os
from datetime import datetime, timedelta
from pathlib import Path
from taskuary import server, sessionrecord
s = server.store
T0 = datetime(2026, 12, 23, 14, 2, 0)
def log(ext, prompt, steps, last):
    t = T0; rows = [{'type': 'user', 'timestamp': t.isoformat() + 'Z', 'message': {'content': prompt}}]
    for i, (gap, name, arg, *ed) in enumerate(steps):
        t += timedelta(seconds=gap); rows.append({'type': 'assistant', 'timestamp': t.isoformat() + 'Z', 'message': {'content': [{'type': 'tool_use', 'id': f't{i}', 'name': name, 'input': arg}]}})
        r = {'type': 'user', 'timestamp': (t + timedelta(seconds=1)).isoformat() + 'Z', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': f't{i}', 'content': 'ok'}]}}
        if ed: r['toolUseResult'] = {'filePath': arg['file_path'], 'structuredPatch': [{'oldStart': 1, 'oldLines': ed[0][1], 'newStart': 1, 'newLines': ed[0][0], 'lines': ['-x'] * ed[0][1] + ['+y'] * ed[0][0]}]}
        rows.append(r)
    t += timedelta(seconds=20); rows.append({'type': 'assistant', 'timestamp': t.isoformat() + 'Z', 'message': {'content': [{'type': 'text', 'text': last}]}})
    p = Path.home() / '.claude' / 'projects' / 'C--work-ledger' / f'{ext}.jsonl'; p.parent.mkdir(parents=True, exist_ok=True); p.write_text('\n'.join(map(json.dumps, rows)))
R = lambda f, g=12: (g, 'Read', {'file_path': f'C:/work/ledger/{f}'})
G = lambda q, g=9: (g, 'Grep', {'pattern': q})
B = lambda c, g=40: (g, 'Bash', {'command': c})
E = lambda f, a, d, g=35: (g, 'Edit', {'file_path': f'C:/work/ledger/{f}', 'old_string': 'x', 'new_string': 'y'}, (a, d))
P = (6, 'TodoWrite', {'todos': [{'content': 'Find the tax line', 'status': 'pending'}]})
code = [P, G('tax'), R('budget.py'), R('store.py'), E('budget.py', 42, 11), B('pytest -q tests')] + [x for i in range(6) for x in (G('total'), R(f'm{i}.py'), E(f'm{i}.py', 14 + i * 3, 4), B('pytest -q'), R('t.py'), E('t.py', 9, 2))] + [B('pytest -q')]
log('replay-code', 'The budget total is off by the tax line.', code, 'Fixed: the total now adds the tax line.')
tid = s.create_task({'Title': 'Budget total misses the tax line', 'Kind': 'coding', 'Status': 'in_progress'}, 'owner')
from taskuary import chatlog, conversation, general, turnend
general.wait_line(s, tid, 'The budget total is off by the tax line. Can you fix it?', line_id='l-1'); conversation.hear(s, tid, ['l-1'], turn=True)
chatlog.steps_of(s, tid, 'pane-replay', sessionrecord.cli_steps('claude', 'replay-code')[0])
turnend.file(s, tid, 'pane-replay', 'acp', 'Fixed: the total now adds the tax line.', answer=True); chatlog.settled()
# ...it ran 23 minutes: the seed writes it in a blink
with s.lock:
    r = s.cx.execute("SELECT Id, Body FROM chatlog WHERE TaskId=? AND Kind='turn'", (tid,)).fetchone(); b = json.loads(r['Body']); b['started'] = float(b['started']) - 1394
    s.cx.execute('UPDATE chatlog SET Body=? WHERE Id=?', (json.dumps(b), r['Id'])); s.cx.commit()
print('TID', tid)
