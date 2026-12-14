"""A stand-in for headless `claude -p` that speaks its real I/O and keeps its timing profile, for repeatable latency numbers
(tests/assistant_walk.py). Never a network call, never a file outside FAKE_CLAUDE_LOG.

What it reproduces of Claude Code 2.x in `-p --output-format stream-json --verbose` mode:
  - `--input-format stream-json`: one process, one JSON `user` line per turn on stdin, a `result` event closing each turn
  - without it: the prompt is all of stdin, one turn, then exit (the per-call road)
  - `system`/`init` before the first turn's answer, `assistant` with the whole message, `result` with session_id
  - stdin read while a turn runs: a message written then is kept for a turn of its own, and each `result` counts those still waiting
    (`queued_turn_count`) - the real CLI may fold one into the turn at work instead; either way a reader reads on while the count is above 0
  - `--include-partial-messages`: `stream_event` content_block_delta text chunks as the words are written
  - `--resume <id>` keeps that session id; `--system-prompt-file` is read (its size counts toward the first turn)
Timing (seconds, env, defaults measured against claude 2.1 on the owner's machine - 4.2 s a cold turn, ~1.1 s warm):
  FAKE_CLAUDE_SPAWN  start-up before the process reads stdin (node, settings, auth)       2.5
  FAKE_CLAUDE_THINK  time to first token on a warm process, before any input is counted   0.7
  FAKE_CLAUDE_PREFILL per 10K characters of input the provider has not seen in this session 0.25
  FAKE_CLAUDE_TPS    output tokens a second (a token ~4 characters)                        70
What it SAYS comes from FAKE_CLAUDE_SCRIPT, a JSON list of {"when": regex, "first": text, "then": text, "wait": seconds}: the owner's words are
found where the Assistant puts them ("The owner says: " on a first round, "The owner asked: " on a look-up's second round,
"FROM THE OWNER: " in a Continue's turn - server.continue_work), the
first rule whose regex matches answers - `first` on a first round, `then` once it has looked something up, or `exit` with that code
mid-turn (a CLI that dies). No rule: "Ok."
FAKE_DIRECTOR (fake_director.py): an agent's turn - a kept conversation, or a run with Taskuary's tools - answers a scenario's words instead.
FAKE_CLAUDE_LOG, when set, gets one JSON line per event ({pid, ev, t, ...}) for the latency breakdown."""
import json, os, re, sys, time
from fake_director import directed, folder_of, post

T0 = time.time()
args = sys.argv[1:]
def arg(k): return args[args.index(k) + 1] if k in args and args.index(k) + 1 < len(args) else None
def env(k, d): return float(os.environ.get(k) or d)
# FAKE_CLAUDE_PRINTS=<file>: any CLI that prints its `lines` as they are (and `err` on stderr), then exits `code` - a text CLI's own words
if os.environ.get('FAKE_CLAUDE_PRINTS'):
    _p = json.load(open(os.environ['FAKE_CLAUDE_PRINTS'], encoding='utf-8'))
    sys.stdout.write(''.join(l + '\n' for l in _p['lines'])); sys.stdout.flush()
    if _p.get('err'): sys.stderr.write(_p['err'] + '\n')
    sys.exit(_p['code'])
if '--version' in args: print(f"{os.environ.get('FAKE_CLAUDE_VERSION') or '2.1.300'} (Claude Code)"); sys.exit(0)   # a stranger's task needs a new one (origin.py)
if '--help' in args:                     # an older claude has no --setting-sources: FAKE_CLAUDE_OLD=1
    print('Usage: claude [options]\n  -p, --print\n' + ('' if os.environ.get('FAKE_CLAUDE_OLD') else '  --setting-sources <sources>\n')); sys.exit(0)
SPAWN, THINK, PREFILL, TPS = env('FAKE_CLAUDE_SPAWN', 2.5), env('FAKE_CLAUDE_THINK', 0.7), env('FAKE_CLAUDE_PREFILL', 0.25), env('FAKE_CLAUDE_TPS', 70)
LIVE, PARTIAL = 'stream-json' in (arg('--input-format') or ''), '--include-partial-messages' in args
sid = arg('--resume') or f'fake-{os.getpid()}-{int(T0 * 1000) % 100000}'
_sp = arg('--system-prompt-file') or arg('--append-system-prompt-file')
system = open(_sp, encoding='utf-8').read() if _sp else ''
if system and folder_of(): open(os.path.join(folder_of(), 'system.txt'), 'w', encoding='utf-8').write(system)
script_path = os.environ.get('FAKE_CLAUDE_SCRIPT')
if not script_path and os.environ.get('TASKUARY_WALLED') and (shared := folder_of()):
    script_path = os.path.join(shared, 'standin-script.json')
script = json.load(open(script_path, encoding='utf-8')) if script_path else []


def log(ev, **kw):
    if not os.environ.get('FAKE_CLAUDE_LOG'): return
    with open(os.environ['FAKE_CLAUDE_LOG'], 'a', encoding='utf-8') as f: f.write(json.dumps({'pid': os.getpid(), 'ev': ev, 't': time.time(), **kw}) + '\n')


def out(j): sys.stdout.write(json.dumps(j) + '\n'); sys.stdout.flush()


def act(p: dict):
    """A rule's `post`: what the real agent's shell would run - `taskuary --reply ...` and kin - as the CLI sends it, on the session's own
    task and token (cli._post): {"path": "/api/agent/reply", "body": {...}} - task_id is filled in (browser/cards-in-their-turn)."""
    log('post', path=p['path'], got=post(p)[:400])
def answer(prompt: str) -> str:
    then = 'You looked up ' in prompt or 'You asked Taskuary for ' in prompt
    m = re.search(r'^(?:The owner (?:says|asked)|FROM THE OWNER): (.*)$', prompt, re.M)
    said = m.group(1).strip() if m else prompt.strip().splitlines()[-1] if prompt.strip() else ''
    for r in script:
        # ...`anywhere`: the rule reads the whole prompt - a task's turn names the owner's words its own way
        if not re.search(r['when'], prompt if r.get('anywhere') else said, re.I): continue
        # ...`events`: stream-json lines said as they are, in order, each after its own `_sleep` - a tool that fails, a compaction (chat-render)
        for e in r.get('events') or []:
            if isinstance(e, str): sys.stdout.write(e); sys.stdout.flush(); continue     # ...a line as it is, cut where its process died
            e = dict(e); time.sleep(float(e.pop('_sleep', 0) or 0)); out({'session_id': sid, **e})   # the sleep is the point: paces the scripted events the test set, so a reader sees them in pieces
        if r.get('exit') is not None: log('exit', code=r['exit']); sys.exit(r['exit'])   # a CLI that dies mid-turn (website/browser/agent-journey)
        for p in r.get('post') or []: act(p)
        STEPS[:] = r.get('steps') or []
        TAIL[0] = float(r.get('tail') or 0)
        time.sleep(r.get('wait') or 0)                   # a long turn, for a stop pressed while it works   # the sleep is the point: the stand-in turn takes as long as the test asked
        said = r.get('then' if then else 'first') or r.get('first')
        return 'Ok.' if said is None else said             # ..."" a turn that ends on its last step, no words after it
    return 'Ok.'


# a rule's `steps`: what the turn does before its words, as the CLI streams it - {"tool": name, "input": {...}, "error": text} a call and its
# answer (an error when `error`), {"thought": text} a thinking block. A rule whose `first` is "" ends on its last step, no words after it
STEPS, TAIL = [], [0.0]           # ...`tail`: seconds between its last words and the turn's result, as a CLI's Stop hooks take
def steps(sid_):
    for i, st in enumerate(STEPS):
        if 'thought' in st:
            out({'type': 'assistant', 'session_id': sid_, 'message': {'role': 'assistant', 'content': [{'type': 'thinking', 'thinking': st['thought'], 'signature': 'x'}]}})
            continue
        tid_ = f'toolu_{os.getpid()}_{i}'
        out({'type': 'assistant', 'session_id': sid_, 'message': {'role': 'assistant', 'content': [{'type': 'tool_use', 'id': tid_, 'name': st['tool'], 'input': st.get('input') or {}}]}})
        time.sleep(float(st.get('wait') or 0.2))   # the sleep is the point: a stand-in turn that takes this long, for what happens while it works
        out({'type': 'user', 'session_id': sid_, 'message': {'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': tid_, 'is_error': bool(st.get('error')),
                                                                                     'content': st.get('error') or st.get('output') or 'ok'}]}})


QUEUED = lambda: 0          # the sends still waiting behind this turn (the live loop's)


def turn(prompt: str, n: int):
    t = time.time()
    log('turn', chars=len(prompt), n=n, **({'prompt': prompt} if os.environ.get('FAKE_CLAUDE_LOG_PROMPT') else {}))   # what the agent itself was handed
    if n == 1: out({'type': 'system', 'subtype': 'init', 'session_id': sid, 'model': arg('--model') or 'default', 'tools': []})
    unseen = len(prompt) + (len(system) if n == 1 else 0)
    time.sleep(THINK + PREFILL * unseen / 10_000)   # the sleep is the point: the stand-in model's thinking time, set by the test
    # ...a scenario's own turn (fake_director.py) is an agent's - a kept conversation, or a run with Taskuary's tools (a stranger's task runs one
    # turn a process); a call beside it with no tools (a summary, a lesson) is answered at once - told by `--tools ''`, not by LIVE: a
    # one-shot runs on a process started ahead in stream-json input too (clipool.spare_turn), and each waited out the director (2026-11-21)
    text = directed(prompt) if folder_of() and (LIVE or '--mcp-config' in args) and arg('--tools') != '' else answer(prompt)
    log('first_token', n=n)
    steps(sid)
    chunks = re.findall(r'.{1,4}', text, re.S) or ['']
    start = time.time()
    for i, c in enumerate(chunks):
        if PARTIAL: out({'type': 'stream_event', 'session_id': sid, 'event': {'type': 'content_block_delta', 'index': 0, 'delta': {'type': 'text_delta', 'text': c}}})
        lag = start + (i + 1) / TPS - time.time()
        if lag > 0: time.sleep(lag)   # the sleep is the point: paces the stream as the test set it
    if text: out({'type': 'assistant', 'session_id': sid, 'message': {'role': 'assistant', 'content': [{'type': 'text', 'text': text}]}})
    time.sleep(TAIL[0])   # the sleep is the point: the stand-in goes on after its last line, as long as the test asked
    log('result', n=n, out_chars=len(text))
    out({'type': 'result', 'subtype': 'success', 'is_error': False, 'result': text, 'session_id': sid, 'num_turns': n,
         'duration_ms': int((time.time() - t) * 1000), **({'queued_turn_count': QUEUED()} if LIVE else {}),
         **json.loads(os.environ.get('FAKE_CLAUDE_RESULT') or '{}')})      # ...FAKE_CLAUDE_RESULT: its result as claude ends a turn otherwise


TAKES = {'--session-id', '--resume', '-r', '--settings', '--model', '--system-prompt-file', '--append-system-prompt-file', '--append-system-prompt', '--permission-mode',
         '--add-dir', '--tools', '--allowedTools', '--disallowedTools', '--mcp-config', '--setting-sources', '--output-format', '--input-format'}


def seed():
    """The interactive CLI's first prompt: its positional argument (terminal.SEED_ARGV), past the flags and their values."""
    out, skip = [], False
    for a in args:
        if skip: skip = False; continue
        if a in TAKES: skip = True; continue
        if not a.startswith('-'): out.append(a)
    return out[-1] if out else ''


def reflowing(n: int):
    """FAKE_CLAUDE_HISTORY=n: n lines of history, and on every change of the pty's size the whole of it cleared and printed again a few
    lines at a time - what Codex (and Claude Code) do on a resize, the reprint the pane must not show (browser/terminal-split.test.mjs).
    FAKE_CLAUDE_TICK=s: a working agent, one more line of output every s seconds."""
    import threading
    line = lambda i: f'history line {i:03d} - the vendor export, step {i}\r\n'
    lines, lock, tick = [line(i) for i in range(n)], threading.Lock(), env('FAKE_CLAUDE_TICK', 0)
    def paint(clear):
        with lock:
            if clear: sys.stdout.write('\x1b[H\x1b[2J\x1b[3J')
            for i in range(0, len(lines), 8): sys.stdout.write(''.join(lines[i:i + 8])); sys.stdout.flush(); time.sleep(.015)   # the sleep is the point: output paced so the pane reads it in pieces
            sys.stdout.write('> '); sys.stdout.flush()
    def size():
        try: return os.get_terminal_size(sys.__stdout__.fileno())
        except OSError: return None
    def watch(was):
        while True:
            time.sleep(.05)   # the sleep is the point: the stand-in pane's own redraw tick
            if (now := size()) != was: was = now; paint(True)
    def work():
        while True:
            time.sleep(tick)   # the sleep is the point: the stand-in pane's own redraw tick
            with lock: lines.append(line(len(lines))); sys.stdout.write('\r\x1b[2K' + lines[-1] + '> '); sys.stdout.flush()
    paint(False)
    threading.Thread(target=watch, args=(size(),), daemon=True).start()
    if tick: threading.Thread(target=work, daemon=True).start()


def interactive():
    """`claude` with no -p, as a coding agent runs it in a pty: the seed answered, then each line typed answered, until the pty goes.
    The rules match anywhere in what was said - a coding seed is Taskuary's whole prompt, not "The owner says: ..." (browser/agent-presses)."""
    # FAKE_CLAUDE_CHROME=1: the real CLI's own footer - "esc to interrupt" while a turn works, "? for shortcuts" at rest - which the
    # server's screen reading knows (terminal.phase_of), as it knows the real one's
    chrome = os.environ.get('FAKE_CLAUDE_CHROME') == '1'
    def say(text):
        if chrome: sys.stdout.write('\r\n✻ Thinking… (esc to interrupt)\r\n'); sys.stdout.flush()
        time.sleep(THINK)   # the sleep is the point: the stand-in model's thinking time, set by the test
        for r in script:
            if re.search(r['when'], text, re.I | re.S):
                if r.get('exit') is not None: sys.exit(r['exit'])
                reply = r.get('first') or 'Ok.'; break
        else: reply = 'Ok.'
        sys.stdout.write(f'\r\n● {reply}\r\n\r\n> ' + ('\r\n  ? for shortcuts\x1b[1A\r> ' if chrome else '')); sys.stdout.flush()
    sys.stdout.write(f'fake claude - session {sid}\r\n'); sys.stdout.flush()
    if os.environ.get('FAKE_CLAUDE_HISTORY'): reflowing(int(os.environ['FAKE_CLAUDE_HISTORY']))
    first = seed()
    if first: say(first)
    else: sys.stdout.write('> '); sys.stdout.flush()
    for line in sys.stdin:
        if line.strip(): say(line.strip())


if os.environ.get('FAKE_CLAUDE_BROKEN'): sys.exit(1)          # a CLI half-way through updating itself: it starts and dies
# FAKE_CLAUDE_GONE=1: it no longer has the conversation `--resume` names, as claude 2.1.326 says it - the line on the tty (stderr with -p), and
# with -p its stream-json result, error_during_execution with the line in `errors`, then exit 1 (measured on the real CLI, 2026-11-16)
if os.environ.get('FAKE_CLAUDE_GONE') and arg('--resume'):
    said = f"No conversation found with session ID: {arg('--resume')}"
    if '-p' not in args and '--print' not in args: sys.stdout.write(f'\x1b[38;2;171;43;63m{said}\x1b[39m\r\n'); sys.stdout.flush(); time.sleep(0.3); sys.exit(1)   # the sleep is the point: the refusal is on screen a beat before the process ends, as the real CLI leaves it
    sys.stderr.write(said + '\n'); sys.stderr.flush()
    out({'type': 'result', 'subtype': 'error_during_execution', 'is_error': True, 'num_turns': 0, 'session_id': arg('--resume'), 'errors': [said]})
    sys.exit(1)
time.sleep(SPAWN)   # the sleep is the point: a stand-in CLI that is slow to start, as long as the test asked
log('ready', spawn=round(time.time() - T0, 3), live=LIVE, args=args)
if '-p' not in args and '--print' not in args:
    interactive()
elif LIVE:
    import queue, threading
    q, n = queue.Queue(), 0
    def read():
        try:
            for line in sys.stdin:
                if line.strip(): q.put(line)
        finally: q.put(None)
    threading.Thread(target=read, daemon=True).start()
    QUEUED = lambda: sum(1 for x in list(q.queue) if x is not None)
    while (line := q.get()) is not None:
        n += 1
        c = json.loads(line)['message']['content']
        turn(c if isinstance(c, str) else ''.join(b.get('text', '') for b in c if isinstance(b, dict)), n)
else:
    turn(sys.stdin.read(), 1)
