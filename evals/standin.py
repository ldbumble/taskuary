"""THE STAND-IN MODEL (--road standin): a task's `standin` turns, played through the stand-in CLI's director (tests/fake_director.py) the way
tests/audit_scenarios.py plays them - each turn's tool calls made through the real /api/mcp door while the turn is at work, then its
words. Free, and no judgement in it: it proves the runner, the world, the owner script and the scorer end to end, never a model."""
import json, os, re, threading, time


def fill(x, ctx: dict):
    "A spec value with the run's own names put in: {{repo}}, {{files}}, {{message.erin}}, {{connector.database}}, {{task.<key>}}."
    if isinstance(x, dict): return {k: fill(v, ctx) for k, v in x.items()}
    if isinstance(x, list): return [fill(v, ctx) for v in x]
    if not isinstance(x, str): return x
    def one(m):
        v = ctx
        for part in m.group(1).split('.'): v = v.get(part) if isinstance(v, dict) else None
        return m.group(0) if v is None else str(v)
    whole = re.fullmatch(r'\{\{([\w.\- ]+)\}\}', x)
    if whole:                                          # ...a value that is only a name keeps its type (a connector's number)
        v = ctx
        for part in whole.group(1).split('.'): v = v.get(part) if isinstance(v, dict) else None
        if v is not None: return v
    return re.sub(r'\{\{([\w.\- ]+)\}\}', one, x)


class Standin(threading.Thread):
    def __init__(self, app, turns: list, ctx: dict, tid=lambda: None):
        super().__init__(daemon=True)
        self.app, self.turns, self.ctx, self.tid, self.k, self.stop, self.log, self.n, self.page = app, list(turns or []), ctx, tid, 0, threading.Event(), [], 0, ''
        # The Windows agent owns files it creates. Have the reader create the
        # prompt slots instead. The writer publishes a separate ready marker.
        for k in range(len(self.turns) + 1):
            (app.director / f'{k}.prompt').touch()

    def tool(self, tid: int, name: str, args: dict) -> str:
        self.n += 1
        r = self.app.post(f'/api/mcp?task={tid}', {'jsonrpc': '2.0', 'id': self.n, 'method': 'tools/call', 'params': {'name': name, 'arguments': args}},
                          headers=self.app.get(f'/api/evals/agent?task={tid}'), timeout=1800)
        if 'error' in r or r.get('_status'): return f"ERROR {json.dumps(r)[:600]}"
        return ('ERROR ' if r['result'].get('isError') else '') + (r['result']['content'][0]['text'] if r['result'].get('content') else '')

    def _refs(self, x):
        "{{ref:Sign in}} is that control's ref on the page the browser last answered with - a real agent reads it off the same answer."
        if isinstance(x, dict): return {k: self._refs(v) for k, v in x.items()}
        if isinstance(x, list): return [self._refs(v) for v in x]
        if not isinstance(x, str): return x
        return re.sub(r'\{\{ref:([^}]+)\}\}', lambda m: (re.search(r'"' + re.escape(m.group(1)) + r'[^"]*" \[(?:[^\]]*, )?ref=(e\d+)', self.page) or [None, m.group(0)])[1], x)

    def run(self):
        d = self.app.director
        while not self.stop.is_set():
            inp = d / f'{self.k}.prompt'
            if not (d / f'{self.k}.in').is_file(): time.sleep(0.1); continue
            try: prompt = inp.read_text(encoding='utf-8')
            except OSError: time.sleep(0.05); continue
            turn = self.turns.pop(0) if self.turns else {'say': 'Ok.'}
            end = time.time() + 30
            while not (tid := self.tid()) and time.time() < end: time.sleep(0.1)
            got = []
            for name, args, *how in turn.get('calls') or []:
                if self.stop.is_set(): break
                time.sleep(1.05)                         # ...a second between one move and the next: the app stamps to the second (audit_scenarios.pace)
                # ...{"leave": true}: the call is made and never waited on - its turn ends with the call still open, as a Codex code cell whose
                # model gave up polling it leaves its call (the owner's live routine, 2026-12-02)
                if (how or [{}])[0].get('leave'):
                    a = self._refs(fill(args, self.ctx)); threading.Thread(target=self.tool, args=(tid, name, a), daemon=True).start()
                    time.sleep(0.5); got.append([name, "left open"]); continue
                # ...["Write", {file_path, content}]: the CLI's own file write, never Taskuary's door - a file made in his folder, as a real agent's shell makes it
                if name == 'Write':
                    a = fill(args, self.ctx); f = __import__('pathlib').Path(a['file_path']); f.parent.mkdir(parents=True, exist_ok=True)
                    f.write_text(a.get('content') or '', encoding='utf-8'); got.append([name, f'wrote {f.name}']); continue
                said = self.tool(tid, name, self._refs(fill(args, self.ctx)))
                if name == 'browser' and 'ref=' in said: self.page = said          # ...the page as last read: an act's short answer names no controls
                got.append([name, said[:800]])
            self.log.append({'turn': self.k, 'prompt': prompt[:20000], 'calls': got, 'say': turn.get('say', '')})
            (d / f'{self.k + 1}.prompt').touch(exist_ok=True)
            tmp = d / f'{self.k}.tmp2'; tmp.write_text(fill(turn.get('say', 'Ok.'), self.ctx), encoding='utf-8'); os.replace(tmp, d / f'{self.k}.out')
            self.k += 1
