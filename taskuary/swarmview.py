"""WHAT EACH HELPER OF A SWARM IS DOING (the owner, 2026-12-27: "i want way to see the agent swarms working and what they are doing"): read, never
kept - a helper's steps are already written down by its own CLI. Codex gives each helper a session log of its own beside the lead's, naming who
started it (session_meta.source.subagent) and the task's folder; Claude's helpers' calls stand in the chat's rows under the call that started
them (`parent`). Both come back as one shape. A log is read on from where the last read stopped."""
import json, re, threading, time
from collections import deque
from datetime import datetime, timedelta
from pathlib import Path

STEPS, SAID = 400, 6000           # the newest steps of one helper, and the length of what it reported
_LOGS, _LOCK = {}, threading.Lock()
_NATIVE = {'exec_command': 'Bash', 'shell': 'Bash', 'shell_command': 'Bash', 'apply_patch': 'Edit'}
_QUIET = {'write_stdin', 'send_message', 'wait', 'wait_agent', 'update_plan'}      # its plumbing: waiting on a command, talking to the lead


def _at(s):
    try: return datetime.fromisoformat(str(s).replace('Z', '+00:00')).timestamp()
    except ValueError: return 0.0


def _args(raw) -> dict:
    try: a = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError: a = {'input': raw}
    return a if isinstance(a, dict) else {}


def _shown(args: dict) -> dict:
    "A call's input as his screen may show it: short, no key in it."
    from . import redact
    return {k: (redact.command(v) if k == 'command' else redact.scrub(v))[:1200] for k, v in args.items() if isinstance(v, str) and v.strip()}


class Log:
    "One helper's Codex log, followed: `meta` is None for a file that is no helper's."
    def __init__(self, path):
        self.path, self.pos, self.buf, self.meta, self.on = path, 0, b'', None, False
        self.h = {'id': '', 'name': '', 'at': 0.0, 'ended': 0.0, 'state': 'working', 'steps': [], 'said': ''}; self.by = {}
        with open(path, 'rb') as f: first = f.readline()
        if not first.endswith(b'\n'): raise ValueError('its first line is still being written')
        j = json.loads(first); m = j.get('payload') or {}; src = m.get('source')
        sub = ((src.get('subagent') or {}).get('thread_spawn') or {}) if isinstance(src, dict) and isinstance(src.get('subagent'), dict) else {}
        if j.get('type') == 'session_meta' and sub:
            self.meta = {'cwd': str(m.get('cwd') or ''), 'lead': str(m.get('parent_thread_id') or sub.get('parent_thread_id') or '')}
            self.h.update(id=str(m.get('id') or Path(path).stem), name=str(sub.get('agent_path') or sub.get('agent_role') or 'helper').rstrip('/').split('/')[-1], at=_at(m.get('timestamp')))

    def read(self):
        with open(self.path, 'rb') as f: f.seek(self.pos); new = f.read(); self.pos = f.tell()
        *lines, self.buf = (self.buf + new).split(b'\n')
        for l in lines:
            try: self.take(json.loads(l))
            except (ValueError, AttributeError, TypeError): continue
        return self.h

    def take(self, j):
        p, at, h = j.get('payload') or {}, _at(j.get('timestamp')), self.h; k = p.get('type')
        # ...a helper's log opens with a copy of the lead's talk: its own work begins at the turn another agent gave it
        if k == 'task_started' and ((p.get('turn_attribution') or {}).get('parent_turn_id')): self.on = True; h.update(state='working', ended=0.0)
        if not self.on: return
        if k == 'function_call' or k == 'custom_tool_call':
            name = str(p.get('name') or '')
            if name in _QUIET or p.get('namespace') == 'collaboration': return
            a = _args(p.get('arguments') if k == 'function_call' else p.get('input')); a = {'command': a.get('cmd') or a.get('command'), **a} if name in _NATIVE else a
            if isinstance(a.get('command'), list): a['command'] = ' '.join(map(str, a['command']))
            ns = str(p.get('namespace') or '')
            self.step(str(p.get('call_id')), _NATIVE.get(name) or (f'{ns}__{name}' if ns.startswith('mcp__') and not name.startswith('mcp__') else name), _shown({x: v for x, v in a.items() if x != 'cmd'}), at)
        elif k == 'web_search_call': self.step(str(p.get('id') or at), 'web_search', _shown({'query': str((p.get('action') or {}).get('query') or (p.get('action') or {}).get('url') or '')}), at, 'completed')
        elif k in ('function_call_output', 'custom_tool_call_output'): self.end(str(p.get('call_id')), at, bool(re.search(r'Process exited with code [1-9]', str(p.get('output') or '')[:400])))
        elif k == 'item_completed' and (it := p.get('item') or {}).get('type') == 'McpToolCall' and it.get('status') == 'failed': self.end(str(it.get('id')), at, True)
        elif k == 'item_completed' and it.get('type') == 'AgentMessage': self.say(''.join(str(c.get('text') or '') for c in it.get('content') or [] if isinstance(c, dict)))
        elif k == 'task_complete': self.say(str(p.get('last_agent_message') or '')); h.update(state='done', ended=at)
        elif k == 'turn_aborted': h.update(state='stopped', ended=at)

    def say(self, t):
        from . import redact
        if t.strip(): self.h['said'] = redact.scrub(t.strip())[:SAID]

    def step(self, id_, name, args, at, status='in_progress'):
        s = self.by[id_] = {'id': id_, 'name': name, 'args': args, 'at': at, 'status': status}
        self.h['steps'].append(s)
        if len(self.h['steps']) > STEPS: self.by.pop(self.h['steps'].pop(0)['id'], None); self.h['cut'] = self.h.get('cut', 0) + 1

    def end(self, id_, at, bad):
        if (s := self.by.get(id_)) and s['status'] != 'failed': s.update(status='failed' if bad else 'completed', ended=at)


def _homes() -> list:
    from . import climodels, sandboxsetup
    return list(dict.fromkeys([Path(sandboxsetup.cli_env().get('CODEX_HOME') or climodels.codex_home()), climodels.codex_home()]))


def _codex(ref: str, since: float) -> list:
    "The helpers' logs of the task whose folder is `ref`, written since it was made."
    day, last, out = datetime.fromtimestamp(since).date() - timedelta(days=1), datetime.now().date() + timedelta(days=1), []
    days = [day + timedelta(days=i) for i in range((last - day).days + 1)][-14:]
    for home in _homes():
        for d in days:
            for f in sorted((home / 'sessions' / f'{d:%Y}' / f'{d:%m}' / f'{d:%d}').glob('rollout-*.jsonl')):
                try:
                    log = _LOGS.get(str(f)) or _LOGS.setdefault(str(f), Log(f))
                    if log.meta and Path(log.meta['cwd'].replace('\\', '/')).name == ref: out.append(log.read())
                except (OSError, ValueError): continue
    return out


def _claude(store, tid: int) -> list:
    "The helpers whose calls stand in the chat under the call that started them."
    rows, hosts, out = [], {}, {}
    for r in store._rows("SELECT Body, At FROM chatlog WHERE TaskId=? AND Kind='step' ORDER BY Id", (int(tid),)):
        try: rows.append((json.loads(r['Body']), float(r['At'] or 0)))
        except (ValueError, TypeError): continue
    kids = {s.get('parent') for s, _ in rows if s.get('parent')}
    for s, at in rows:
        sid = s.get('call') or s.get('id')
        if sid in kids or s.get('id') in kids:
            a = s.get('args') or {}; state = {'completed': 'done', 'failed': 'stopped'}.get(s.get('status'), 'working')
            h = out[sid] = {'id': str(sid), 'name': str(a.get('description') or a.get('subagent_type') or 'helper')[:60], 'at': at, 'ended': 0.0,
                            'state': state, 'steps': deque(maxlen=STEPS), 'said': str(s.get('output') or '')[:SAID] if state != 'working' else ''}
            hosts[sid] = hosts[s.get('id')] = h
        elif (h := hosts.get(s.get('parent'))) and s.get('k') == 'tool':
            if len(h['steps']) == STEPS: h['cut'] = h.get('cut', 0) + 1
            h['steps'].append((sid, s, at))
            h['ended'] = at if h['state'] != 'working' else 0.0
    for h in out.values():
        h['steps'] = [{'id': str(sid), 'name': s.get('name') or 'tool', 'args': _shown(s.get('args') or {}),
                       'at': at, 'status': s.get('status') or 'completed'} for sid, s, at in h['steps']]
    return list(out.values())


def read(store, tid: int, working: bool) -> dict:
    """{helpers: [{id, name, state, at, ended, steps, said}], now} of task `tid`, oldest first. `working`: is its lead's turn at work - a helper
    whose log just stops, under a lead that has stopped, is stopped too, never at work for ever."""
    from .store import task_ref
    t = store.get_task(int(tid)) or {}
    if not t.get('SwarmPick'): return {'helpers': [], 'now': time.time()}
    try: since = datetime.fromisoformat(str(t.get('CreatedAt'))).timestamp()
    except ValueError: since = time.time()
    with _LOCK: hs = json.loads(json.dumps(_codex(task_ref(int(tid)), since) if 'codex' in str(t['SwarmPick']) else []))
    hs = sorted(hs or _claude(store, tid), key=lambda h: h['at'])
    for h in hs:
        if h['state'] == 'working' and not working: h.update(state='stopped', ended=max([h['at'], *(s.get('ended') or s['at'] for s in h['steps'])]))
    return {'helpers': hs, 'now': time.time()}
