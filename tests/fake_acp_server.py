"""A minimal ACP agent over stdio for tests: initialize, session/new, session/prompt.

It exists so the transport can be exercised without installing gemini, cursor or copilot, and it
deliberately does the one thing MCP never does: it sends a REQUEST BACK to the client mid-turn
(session/request_permission) and will not finish the turn until that is answered. A client that
only knows how to match replies to its own requests hangs here - which is the point.

Set in its environment, for the tests that need more:
  FAKE_ACP_FAIL=init     it dies at initialize, as an adapter that cannot start does
  FAKE_ACP_SPAWN=<secs>  it takes that long to start before it reads anything, as npx fetching an adapter does
  FAKE_ACP_THINK=<secs>  each turn takes that long before its first word, as a model thinking does
  FAKE_ACP_FAIL=new      session/new fails as claude-agent-acp's SDK answers a throw: a bare "Internal error", the reason in data.details
  FAKE_ACP_FAIL=turn     its first turn answers with an error after a word, as an overloaded model's does
  FAKE_ACP_RESUME=1      it offers session/resume (no replay) beside session/load
  FAKE_ACP_GONE=1        it no longer has the session it is asked to reopen, as the CLI after its own cleanup says
  FAKE_ACP_GONE=prompt   it reopens the session, then answers the first prompt on it that the thread is gone (codex-acp's "thread not found")
  FAKE_ACP_ASK=<command> the permission it asks for is to run that shell command (kind execute)
  FAKE_ACP_AFTER=<secs>  the turn works on that long after his answer to its permission
  FAKE_ACP_ABORT=1       its only reject is codex-acp's `cancel`, and a no ends its turn (stopReason cancelled, nothing said), as Codex's
                         "cancel" does; the turns after it - a next prompt on the same session - ask nothing and say what they heard
                         (FAKE_ACP_ABORT=<n>: only after n of them; =every: each asks the same again). "{n}" in FAKE_ACP_ASK is the turn's number
  FAKE_ACP_CODE=<file>   a coding turn: a plan, an edit of that file asked for (kind edit, its location) and, once allowed, made -
                         a comment line on top, sent back as a diff - then `git status` run, its output streamed as terminal deltas
  FAKE_ACP_HANG=1        a turn that only ends when it is cancelled (session/cancel) - or steered
  FAKE_ACP_STEER=1       it advertises mid-turn input (_meta.steering.supported, as claude-agent-acp and codex-acp do): `_session/steering`
                         joins the running turn, which then ends saying what it was steered with; with no turn running it is promptRequired
  FAKE_ACP_STEER_ECHO=1  ...and echoes the steered words back as a user_message_chunk before it answers the steer
  FAKE_ACP_STEER_HOLD=1  ...and the turn goes on after a steer, as a real one at a tool does: only session/cancel ends it; `said`: it
                         says a word after taking the steer in, then goes on
  FAKE_ACP_STEPS=<n>     a turn of n tool calls, each call's rawInput `heard`: every word said to it so far. After its first call it waits (up to
                         10 s) for words to come in mid-turn, read at its next call - by `_session/steering` (FAKE_ACP_STEER) or, with
                         FAKE_ACP_JOIN=1, by a session/prompt sent while it runs (OpenCode's road: no steering advertised; the prompt joins the
                         running loop, read at its next step, and is answered when that loop ends). session/cancel ends it, said in its answer
  FAKE_ACP_STOP=<reason> every turn ends with that stopReason (refusal, max_tokens, max_turn_requests), as an adapter's PromptResponse says it
  FAKE_ACP_USAGE=1       each turn's answer carries its usage and _meta.quota, as both adapters' PromptResponses do
  FAKE_ACP_MODELS=<a,b>  the model values it offers (default opus,sonnet)
  FAKE_ACP_RESOLVES=<id:row,...>  a model id it does not list, and the row that runs it (claude-agent-acp's resolvedModel); any other unlisted id is refused
  FAKE_ACP_LOG=<file>    each session/new, as a line: the env its _meta handed it, and its own process's TQ_ variables
  FAKE_ACP_DUMP=<file>   each session it opens or reopens, as a line: the request as it came (method, params) and its process's whole environment
  FAKE_ACP_PROMPTS=<file> each session/prompt's content blocks as they came, as a line: what the agent was handed (test_acp_inputs)
  FAKE_ACP_CAPS=<json>   the promptCapabilities it advertises (default {"image": false}) - both real adapters take images and embedded files
  FAKE_ACP_MODES=<a,b>   the modes it offers (default default,auto); it starts in the first where it was in none of them
  FAKE_ACP_NAMED=1       each of its messages has an id, as codex-acp's do
  FAKE_ACP_TOOL=<json>   the permission it asks for is that toolCall, as written - any adapter's spelling of a call
  FAKE_DIRECTOR=<folder> each turn's words come from a scenario (fake_director.py), no permission asked; a session/cancel ends it meanwhile
  FAKE_ACP_SCRIPT=<file>  fake_claude's script: the first rule whose `when` the owner's words match answers `first`, after its `post`s ran
                         as the agent's own `taskuary --reply` would (fake_director.post) - a coding agent filing a reply, no permission asked;
                         `wait` seconds before it answers, `exit` a code it dies with mid-turn (after its `updates`), `error` the message its
                         adapter answers the prompt with instead (a Codex adapter whose app-server died),
                         `updates` raw session updates said first, `silent` it says no words at all and ends the turn, `stop` the stopReason its turn ends with,
                         `ask` a shell command it then asks permission to run (FAKE_ACP_ASK's card), the turn ending at his answer
It offers config options (mode, model, effort) the way claude-agent-acp and codex-acp do, and says what they were set to.
"""
import json, os, re, sys
from fake_director import directed, folder_of, post

SID = 'sess_fake_1'
PERM_ID = 9001
_prompt_id = None                 # the turn waiting on the permission answer
_heard = ''                       # what it was asked, said back once the turn ends
_then = ''                        # a script rule's own words after his answer to its `ask`
SET = {'mode': 'auto', 'model': 'opus', 'effort': 'high'}
STARTS = 0                        # how many turns this one process has served: a kept connection serves more than one
RESUMED = ''                      # the session it was resumed into, said back in its answer


_OUT = __import__('threading').Lock()
NAMED = []
def send(msg):
    with _OUT: sys.stdout.write(json.dumps(msg) + '\n'); sys.stdout.flush()
def reply(i, result): send({'jsonrpc': '2.0', 'id': i, 'result': result})
def note(method, params): send({'jsonrpc': '2.0', 'method': method, 'params': params})


def update(what, **rest):
    if what == 'agent_message_chunk' and os.environ.get('FAKE_ACP_NAMED') == '1': NAMED.append(1); rest['messageId'] = f'm{len(NAMED)}'
    note('session/update', {'sessionId': SID, 'update': {'sessionUpdate': what, **rest}})


def code_done(granted):
    "The edit allowed: made, its diff sent, a command run with its output streamed, and the turn ends."
    path = os.environ['FAKE_ACP_CODE']
    if granted:
        old = open(path, encoding='utf-8').read()
        new = '# keeps the ledger totals\n' + old
        open(path, 'w', encoding='utf-8', newline='\n').write(new)
        update('tool_call_update', toolCallId=f'call_{STARTS}', status='completed',
               content=[{'type': 'diff', 'path': path, 'oldText': old, 'newText': new}])
        update('tool_call', toolCallId='call_2', title='git status', kind='execute', status='in_progress', rawInput={'command': 'git status --short'})
        update('tool_call_update', toolCallId='call_2', _meta={'terminal_output_delta': {'data': ' M ' + os.path.basename(path) + '\n'}})
        update('tool_call_update', toolCallId='call_2', status='completed', _meta={'terminal_exit': {'exit_code': 0}})
        update('plan', entries=[{'content': 'Read the file', 'status': 'completed'}, {'content': 'Add the comment', 'status': 'completed'}])
    else: update('tool_call_update', toolCallId=f'call_{STARTS}', status='failed')
    update('agent_message_chunk', content={'type': 'text', 'text': ('Added the comment.' if granted else 'denied') + f' - {_heard}'})


def ended(stop=None):
    "A turn's answer - with what it used, the shape claude-agent-acp and codex-acp give, when FAKE_ACP_USAGE asks."
    stop = stop or os.environ.get('FAKE_ACP_STOP') or 'end_turn'
    if os.environ.get('FAKE_ACP_USAGE') != '1': return {'stopReason': stop}
    n = {'inputTokens': 12 * STARTS, 'cachedReadTokens': 3000, 'cachedWriteTokens': 400, 'outputTokens': 250}
    return {'stopReason': stop, 'usage': {**n, 'totalTokens': sum(n.values())},
            '_meta': {'quota': {'token_count': n, 'model_usage': [{'model': 'claude-opus-5-5', 'token_count': n}]}}}


MODES = (os.environ.get('FAKE_ACP_MODES') or 'default,auto').split(',')
if SET['mode'] not in MODES: SET['mode'] = MODES[0]
def options():
    sel = lambda i, cat, vals: {'id': i, 'name': i, 'category': cat, 'type': 'select', 'currentValue': SET[i],
                                'options': [{'value': v, 'name': v} for v in vals]}
    return [sel('mode', 'mode', MODES), sel('model', 'model', (os.environ.get('FAKE_ACP_MODELS') or 'opus,sonnet').split(',')),
            sel('effort', 'thought_level', ['low', 'high'])]


_STEPS = {}                       # the turn of FAKE_ACP_STEPS at work: its prompt's id, the words it heard, prompts that joined it, cancelled
def steps_turn(mid, said):
    import threading, time
    _STEPS.update(mid=mid, heard=[said], joined=[], cancelled=False, came=threading.Event())
    def run():
        n = int(os.environ['FAKE_ACP_STEPS'])
        for i in range(1, n + 1):
            if _STEPS['cancelled']: break
            update('tool_call', toolCallId=f'step_{i}', title=f'step {i}', kind='execute', status='in_progress', rawInput={'heard': list(_STEPS['heard'])})
            time.sleep(0.05)   # the sleep is the point: the call's own work
            update('tool_call_update', toolCallId=f'step_{i}', status='cancelled' if _STEPS['cancelled'] else 'completed')
            if i == 1: _STEPS['came'].wait(10)
        update('agent_message_chunk', content={'type': 'text', 'text': f"calls done; heard: {' | '.join(_STEPS['heard'])}" + (' [cancelled]' if _STEPS['cancelled'] else '')})
        done = {'stopReason': 'cancelled' if _STEPS['cancelled'] else 'end_turn'}
        for j in [mid, *_STEPS['joined']]: reply(j, done)
        _STEPS.clear()
    threading.Thread(target=run, daemon=True).start()
def steps_hear(words):
    _STEPS['heard'].append(words); _STEPS['came'].set()


if os.environ.get('FAKE_ACP_SPAWN'): __import__('time').sleep(float(os.environ['FAKE_ACP_SPAWN']))   # the sleep is the point: a stand-in adapter that is slow to start, as long as the test asked
for line in sys.stdin:
    line = line.strip()
    if not line: continue
    msg = json.loads(line)
    method, mid = msg.get('method'), msg.get('id')
    if os.environ.get('FAKE_ACP_DUMP') and method in ('session/new', 'session/load', 'session/resume'):
        with open(os.environ['FAKE_ACP_DUMP'], 'a', encoding='utf-8') as f: f.write(json.dumps({'method': method, 'params': msg['params'], 'environ': dict(os.environ)}) + chr(10))

    if method is None:                                  # the client answering our request
        if mid == PERM_ID and _prompt_id is not None:
            granted = ((msg.get('result') or {}).get('outcome') or {}).get('outcome') == 'selected' and \
                str(((msg.get('result') or {}).get('outcome') or {}).get('optionId')).startswith('allow')
            if os.environ.get('FAKE_ACP_CODE'): code_done(granted)
            else: update('tool_call_update', toolCallId=f'call_{STARTS}', status='completed' if granted else 'failed')
            if not granted and os.environ.get('FAKE_ACP_ABORT'):
                reply(_prompt_id, {'stopReason': 'cancelled'}); _prompt_id = None; continue
            def done_(pid=_prompt_id, granted=granted):
                # ...FAKE_ACP_AFTER=<secs>: the turn works on that long after his answer, as a real agent goes on from an allowed step - still its
                # running turn meanwhile, so words steered in after the answer are taken in, and a session/cancel or a steer that ends it ends it
                global _prompt_id
                __import__('time').sleep(float(os.environ.get('FAKE_ACP_AFTER') or 0))   # the sleep is the point: a stand-in that goes on working after its answer, as long as the test asked
                if _prompt_id != pid: return
                if not os.environ.get('FAKE_ACP_CODE'): update('agent_message_chunk', content={'type': 'text', 'text': _then or (('granted' if granted else 'denied') + f' - {_heard}')})
                reply(pid, ended()); _prompt_id = None
            if os.environ.get('FAKE_ACP_AFTER'): __import__('threading').Thread(target=done_, daemon=True).start()
            else: done_()
        continue

    if method == 'initialize':
        if os.environ.get('FAKE_ACP_FAIL') == 'init': sys.exit(3)
        caps = {'loadSession': True, 'promptCapabilities': json.loads(os.environ.get('FAKE_ACP_CAPS') or '{"image": false}')}
        if os.environ.get('FAKE_ACP_RESUME') == '1': caps['sessionCapabilities'] = {'resume': {}}
        reply(mid, {'protocolVersion': msg['params'].get('protocolVersion', 1), 'agentCapabilities': caps,
                    'agentInfo': {'name': 'fake-acp', 'version': '0'}, 'authMethods': [],
                    **({'_meta': {'steering': {'supported': True}}} if os.environ.get('FAKE_ACP_STEER') == '1' else {})})
    elif method == 'session/new' and os.environ.get('FAKE_ACP_FAIL') == 'new':
        send({'jsonrpc': '2.0', 'id': mid, 'error': {'code': -32603, 'message': 'Internal error', 'data': {'details': "EPERM: operation not permitted, open 'settings.json'"}}})
    elif method == 'session/new':
        # the cwd we were given is echoed back so a test can prove the run was placed correctly
        os.environ['FAKE_ACP_CWD'] = str(msg['params'].get('cwd') or '')
        # ...FAKE_ACP_LOG=<file>: each session's opening, with the environment it was handed and the one its process runs on
        if os.environ.get('FAKE_ACP_LOG'):
            with open(os.environ['FAKE_ACP_LOG'], 'a', encoding='utf-8') as f:
                f.write(json.dumps({'pid': os.getpid(), 'env': ((((msg['params'].get('_meta') or {}).get('claudeCode') or {}).get('options') or {}).get('env')),
                                    'proc': {k: v for k, v in os.environ.items() if k.startswith('TQ_')}}) + chr(10))
        reply(mid, {'sessionId': SID, 'configOptions': options()})
    elif method in ('session/load', 'session/resume') and os.environ.get('FAKE_ACP_GONE') == '1':
        send({'jsonrpc': '2.0', 'id': mid, 'error': {'code': -32603, 'message': f"No conversation found with session ID: {msg['params'].get('sessionId')}"}})
    elif method == 'session/load':
        update('agent_message_chunk', content={'type': 'text', 'text': 'replayed'})
        update('tool_call', toolCallId='old_1', title='an earlier turn', kind='read', status='completed', rawInput={'path': 'old.txt'})
        reply(mid, {'configOptions': options()})
    elif method == 'session/resume':
        RESUMED = str(msg['params'].get('sessionId') or '')
        reply(mid, {'configOptions': options()})
    elif method == 'session/set_config_option':
        cid, val = msg['params']['configId'], msg['params']['value']
        if cid == 'model':
            listed = (os.environ.get('FAKE_ACP_MODELS') or 'opus,sonnet').split(',')
            rows = dict(x.split(':', 1) for x in (os.environ.get('FAKE_ACP_RESOLVES') or '').split(',') if ':' in x)
            if val not in listed and val not in rows:
                send({'jsonrpc': '2.0', 'id': mid, 'error': {'code': -32602, 'message': f'Invalid value for config option model: {val}'}}); continue
            val = rows.get(val, val)
        SET[cid] = val
        reply(mid, {'configOptions': options()})
    elif method == 'session/prompt' and os.environ.get('FAKE_ACP_GONE') == 'prompt' and RESUMED:
        send({'jsonrpc': '2.0', 'id': mid, 'error': {'code': -32603, 'message': f'Internal error - thread not found: {RESUMED}'}})
    elif method == 'session/prompt' and os.environ.get('FAKE_ACP_STEPS'):
        said = ' '.join(str(b.get('text') or '') for b in msg['params'].get('prompt') or [])
        if _STEPS and os.environ.get('FAKE_ACP_JOIN') == '1': _STEPS['joined'].append(mid); steps_hear(said)
        else: STARTS += 1; steps_turn(mid, said)
    elif method == '_session/steering' and os.environ.get('FAKE_ACP_STEPS') and os.environ.get('FAKE_ACP_STEER') == '1':
        if not _STEPS: reply(mid, {'outcome': 'promptRequired', 'reason': 'noRunningTurn'}); continue
        steps_hear(' '.join(str(b.get('text') or '') for b in msg['params'].get('prompt') or [])); reply(mid, {'outcome': 'injected'})
    elif method == 'session/cancel' and _STEPS:
        _STEPS['cancelled'] = True; _STEPS['came'].set()
    elif method == 'session/prompt':
        if os.environ.get('FAKE_ACP_PROMPTS'):
            with open(os.environ['FAKE_ACP_PROMPTS'], 'a', encoding='utf-8') as f: f.write(json.dumps(msg['params'].get('prompt')) + chr(10))
        STARTS += 1
        if os.environ.get('FAKE_ACP_THINK'): __import__('time').sleep(float(os.environ['FAKE_ACP_THINK']))   # the sleep is the point: the stand-in model's thinking time, set by the test
        # ...said back without Taskuary's markers its brief explains: a real agent never quotes them back, and one echoed from the brief raised a
        # sign-in nobody asked for
        said = re.sub(r'\[\[[^\]]*\]\]', '', ' '.join(str(b.get('text') or '') for b in msg['params'].get('prompt') or []))
        _heard = f"heard: {said} [mode={SET['mode']} model={SET['model']} effort={SET['effort']} turn={STARTS}" + (f' resumed={RESUMED}' if RESUMED else '') + ']'
        rule = next((r for r in (json.load(open(os.environ['FAKE_ACP_SCRIPT'], encoding='utf-8')) if os.environ.get('FAKE_ACP_SCRIPT') else [])
                     if re.search(r['when'], said, re.I)), None)
        if rule:
            # ...`updates`: session updates said as they are, in order, each after its own `_sleep` - a tool that fails, a compaction (chat-render)
            for u in rule.get('updates') or []:
                u = dict(u); __import__('time').sleep(float(u.pop('_sleep', 0) or 0)); update(u.pop('sessionUpdate'), **u)   # the sleep is the point: paces the scripted updates the test set, so a reader sees them in pieces
            if rule.get('exit') is not None: sys.exit(rule['exit'])   # an agent that dies mid-turn, as fake_claude's `exit` - after what it said
            if rule.get('error'): send({'jsonrpc': '2.0', 'id': mid, 'error': {'code': -32603, 'message': rule['error']}}); continue   # ...or lives and answers it so
            # ...`ask`: then it asks to run that shell command, as FAKE_ACP_ASK does - the turn ends at his answer (browser/step-words)
            if (ask := rule.get('ask')):
                tc = {'toolCallId': f'call_{STARTS}', 'title': ask, 'kind': 'execute', 'rawInput': {'command': ask}}
                update('tool_call', **tc, status='pending'); _prompt_id = mid; _then = rule.get('first') or ''
                send({'jsonrpc': '2.0', 'id': PERM_ID, 'method': 'session/request_permission', 'params': {'sessionId': SID, 'toolCall': tc,
                      'options': [{'optionId': 'reject-once', 'name': 'Reject', 'kind': 'reject_once'}, {'optionId': 'allow-always', 'name': 'Always', 'kind': 'allow_always'},
                                  {'optionId': 'allow-once', 'name': 'Allow once', 'kind': 'allow_once'}]}})
                continue
            # ...each post the shell call a real agent makes for it, reported running before it files and done after - never a card ahead of its turn
            # ...each its own call id, as a real adapter's: one reused across turns drew a later turn's call into the first one's step
            for i, p in enumerate(rule.get('post') or []):
                update('tool_call', toolCallId=f'post_{STARTS}_{i}', title='taskuary', kind='execute', status='in_progress', rawInput={'command': f"taskuary {p['path'].rsplit('/', 1)[-1]}"})
                post(p); update('tool_call_update', toolCallId=f'post_{STARTS}_{i}', status='completed')
            # ...its `steps` (fake_claude's): a call and its answer - failed where `error` - or a thought, streamed as the adapter streams them
            for i, st in enumerate(rule.get('steps') or []):
                if 'thought' in st: update('agent_thought_chunk', content={'type': 'text', 'text': st['thought']}); continue
                update('tool_call', toolCallId=f'step_{STARTS}_{i}', title=st['tool'], kind='execute', status='in_progress', rawInput=st.get('input') or {})
                __import__('time').sleep(float(st.get('wait') or 0.2))   # the sleep is the point: a stand-in turn that takes this long, for what happens while it works
                update('tool_call_update', toolCallId=f'step_{STARTS}_{i}', status='failed' if st.get('error') else 'completed',
                       content=[{'type': 'content', 'content': {'type': 'text', 'text': st.get('error') or st.get('output') or 'ok'}}])
            if rule.get('wait'):                       # a long turn: a session/cancel meanwhile ends it, as a real adapter's does
                _prompt_id = mid
                def finish(mid=mid, text=rule.get('first') or 'Ok.', wait=float(rule['wait'])):
                    global _prompt_id
                    __import__('time').sleep(wait)   # the sleep is the point: a stand-in turn that takes this long, for what happens while it works
                    if _prompt_id == mid: update('agent_message_chunk', content={'type': 'text', 'text': text}); reply(mid, ended()); _prompt_id = None
                __import__('threading').Thread(target=finish, daemon=True).start(); continue
            if not rule.get('silent') and rule.get('first') != '': update('agent_message_chunk', content={'type': 'text', 'text': rule.get('first') or 'Ok.'})
            reply(mid, ended(rule.get('stop'))); continue           # ...`stop`: this rule's turn ends with that stopReason
        if folder_of():                                # a scenario's own turn (fake_director.py): its words, no permission asked
            _prompt_id = mid                           # ...on a thread, so a session/cancel meanwhile ends the turn as a real adapter's does
            def answer_later(mid=mid, said=said):
                global _prompt_id
                text = directed(said)
                if _prompt_id == mid: update('agent_message_chunk', content={'type': 'text', 'text': text}); reply(mid, ended()); _prompt_id = None
            __import__('threading').Thread(target=answer_later, daemon=True).start(); continue
        if os.environ.get('FAKE_ACP_FAIL') == 'quota' and STARTS == 1:
            notice = "You've hit your 5-hour limit · resets 12:10pm (America/New_York)"
            update('agent_message_chunk', content={'type': 'text', 'text': notice})
            send({'jsonrpc': '2.0', 'id': mid, 'error': {'code': -32603, 'message': f'Internal error: {notice}'}})
            continue
        update('agent_message_chunk', content={'type': 'text', 'text': 'Looking. '})
        if os.environ.get('FAKE_ACP_FAIL') == 'turn' and STARTS == 1:
            send({'jsonrpc': '2.0', 'id': mid, 'error': {'code': -32603, 'message': 'Internal error: API Error: 529 Overloaded'}}); continue
        if os.environ.get('FAKE_ACP_HANG') == '1' and STARTS == 1:
            _prompt_id = mid; continue                  # only session/cancel ends this one
        if os.environ.get('FAKE_ACP_CODE'):
            path = os.environ['FAKE_ACP_CODE']
            update('plan', entries=[{'content': 'Read the file', 'status': 'completed'}, {'content': 'Add the comment', 'status': 'in_progress'}])
            tc = {'toolCallId': f'call_{STARTS}', 'title': f'Edit {os.path.basename(path)}', 'kind': 'edit', 'rawInput': {'file_path': path},
                  'locations': [{'path': path, 'line': 1}]}
            update('tool_call', **tc, status='pending')
            _prompt_id = mid
            send({'jsonrpc': '2.0', 'id': PERM_ID, 'method': 'session/request_permission', 'params': {'sessionId': SID, 'toolCall': tc,
                  'options': [{'optionId': 'reject-once', 'name': 'Reject', 'kind': 'reject_once'}, {'optionId': 'allow-once', 'name': 'Allow once', 'kind': 'allow_once'}]}})
            continue
        if (n := os.environ.get('FAKE_ACP_ABORT') or '').isdigit() and STARTS > int(n):
            update('agent_message_chunk', content={'type': 'text', 'text': _heard}); reply(mid, ended()); continue
        ask = (os.environ.get('FAKE_ACP_ASK') or '').replace('{n}', str(STARTS))
        tc = {'toolCallId': f'call_{STARTS}', 'title': ask, 'kind': 'execute', 'rawInput': {'command': ask}} if ask else \
             {'toolCallId': f'call_{STARTS}', **json.loads(os.environ['FAKE_ACP_TOOL'])} if os.environ.get('FAKE_ACP_TOOL') else \
             {'toolCallId': f'call_{STARTS}', 'title': 'read the ledger'}
        update('tool_call', **tc, status='pending')
        _prompt_id = mid
        # ...FAKE_ACP_ABORT offers codex-acp 2.5.0's options where `cancel` is its only reject (a file change, a command asked outside its sandbox)
        no = {'optionId': 'cancel', 'name': 'No, and tell Codex what to do differently', 'kind': 'reject_once'} if os.environ.get('FAKE_ACP_ABORT') \
             else {'optionId': 'reject-once', 'name': 'Reject', 'kind': 'reject_once'}
        send({'jsonrpc': '2.0', 'id': PERM_ID, 'method': 'session/request_permission',
              'params': {'sessionId': SID, 'toolCall': tc,
                         'options': [no, {'optionId': 'allow-always', 'name': 'Always', 'kind': 'allow_always'},
                                     {'optionId': 'allow-once', 'name': 'Allow once', 'kind': 'allow_once'}]}})
    elif method == '_session/steering' and os.environ.get('FAKE_ACP_STEER') == '1':
        if _prompt_id is None:
            reply(mid, {'outcome': 'promptRequired', 'reason': 'noRunningTurn'}); continue
        steered = ' '.join(str(b.get('text') or '') for b in msg['params'].get('prompt') or [])
        # ...echoed back first, as claude-agent-acp does when the CLI takes a steer in under a uuid of its own
        if os.environ.get('FAKE_ACP_STEER_ECHO') == '1': update('user_message_chunk', content={'type': 'text', 'text': steered})
        reply(mid, {'outcome': 'injected'})
        if folder_of(): continue                       # ...a scenario's turn takes the words in and goes on, as a real adapter's does: it ends when its script does
        if (hold := os.environ.get('FAKE_ACP_STEER_HOLD')):
            if hold == 'said': update('agent_message_chunk', content={'type': 'text', 'text': 'On it. '})
            continue
        update('agent_message_chunk', content={'type': 'text', 'text': f'steered: {steered} - {_heard}'})
        reply(_prompt_id, ended()); _prompt_id = None
    elif method == 'session/cancel':
        if _prompt_id is not None:
            reply(_prompt_id, {'stopReason': 'cancelled'}); _prompt_id = None
    elif mid is not None:
        reply(mid, {})
