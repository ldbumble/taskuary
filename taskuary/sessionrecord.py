"""What an agent did and thought, in one shape whoever the agent was (the owner, 2026-10-10: "unify what gets saved and
show as much information about what gets saved ... different cli tools, general agent vs regular ... the agent work
section carries enough info to let user know everything the agent did and thought about").

A session's record was whatever its road happened to leave: a coding pane left a 12k tail of rendered SCREEN and a
three-field report; a general chat left its turns and threw its tool calls away with the next turn; nobody kept the
thinking. Every CLI already writes the whole account to disk - claude's project .jsonl, codex's rollout, copilot's
events.jsonl, gemini's chat file - addressed by the conversation id we already file (transcript.ExtId). This reads
that account into one list of steps, and keeps a copy beside the task's artifacts when the session is saved, so a CLI
pruning its logs next month does not take the record with it.

A step is {k, text, name?, file?, at?}: k is `you` (what the agent was told), `brief` (what Taskuary told it - keep_seed),
`thought`, `said`, `tool` (name + what it was pointed at), `plan` (its todo list), `compact` (the CLI compacted its context) or `error`. Tool OUTPUT is left out on purpose - it is the noise the record
is read past, and the agent's next thought or answer says what it made of it."""
import json, threading, time
import re
from datetime import datetime
from pathlib import Path

from loguru import logger

from . import session_artifacts
from .wrapup import REPORTS

THOUGHT_N, SAID_N, YOU_N, TARGET_N = 6000, 20000, 3000, 300
MAX_STEPS = 800
NOTE_ACTOR = 'taskuary'   # who files Taskuary's own notes into a task's chat - a receipt, the Advisor's word - never an agent's turn
_FILE_TOOLS = {'Edit', 'Write', 'MultiEdit', 'NotebookEdit', 'apply_patch', 'edit', 'write', 'create', 'str_replace_editor',
               'write_file', 'replace', 'edit_file'}
_TARGET_KEYS = ('command', 'cmd', 'pattern', 'query', 'url', 'file_path', 'path', 'filePath', 'absolute_path', 'description', 'prompt')
# A DRAFT'S BODY STAYS IN THE DRAFT (the owner, 2026-11-04): a login the thread asks for goes in the drafted reply for the owner's Send,
# never on the pane, the live trace or a kept step - so the call that files one (the toolbox's propose_*, or `taskuary --reply/--draft`
# in a shell) is shown by what it is, its body replaced. The draft itself lands in the review untouched.
DRAFT_SHOWN = '(the drafted reply)'
_DRAFTING = ('propose',)                  # agenttools: the call whose `text` is a draft for his review (its old names too)
_DRAFT_FLAG = re.compile(r'(--(?:reply|draft))(?:=|\s+).*?(?=\s--(?:to|attach|subject|item|cc)\b|$)', re.S)


def _hide_flags(v):
    if isinstance(v, str): return _DRAFT_FLAG.sub(lambda m: f'{m[1]} "{DRAFT_SHOWN}"', v) if ('--reply' in v or '--draft' in v) else v
    if isinstance(v, dict): return {k: _hide_flags(x) for k, x in v.items()}
    return [_hide_flags(x) for x in v] if isinstance(v, list) else v


def drafting(name, args=None) -> bool:
    "Is this the call that files a draft - by its name, or by the title an ACP call carries when it is named by its kind ('other')?"
    title = args.get('title') if isinstance(args, dict) else ''
    return any(d in str(x or '') for d in _DRAFTING for x in (name, title))


def hide_draft(name, args):
    "A tool call's args with any draft body in them replaced by DRAFT_SHOWN - everything else as it was."
    if drafting(name, args):
        if isinstance(args, str):
            try: j = json.loads(args)
            except ValueError: return DRAFT_SHOWN
            return json.dumps(hide_draft(name, j)) if isinstance(j, dict) else DRAFT_SHOWN
        if isinstance(args, dict): return {**args, **{k: DRAFT_SHOWN for k in ('text', 'body') if k in args}}
    return _hide_flags(args)


def _home() -> Path: return Path.home()
def _cut(s, n): s = str(s or '').strip(); return s if len(s) <= n else s[:n].rstrip() + '…'


def _target(args) -> str:
    """What a tool was pointed at, in one line: the command, the file, the search - never the whole payload."""
    if isinstance(args, str):
        try: args = json.loads(args)
        except ValueError: return _cut(args.splitlines()[0] if args.strip() else '', TARGET_N)
    if not isinstance(args, dict): return ''
    v = next((args[k] for k in _TARGET_KEYS if args.get(k)), None)
    if v is None: v = next((x for x in args.values() if isinstance(x, str) and x.strip()), '')
    if (args.get('pattern') or args.get('query')) and args.get('path'): v = f"{v} in {args['path']}"     # a search says where it looked
    # ...a command as the words it was run with (Codex's ["bash", "-lc", "ls vendors"]): its list's repr read "Ran ['bash', ...]"
    if isinstance(v, list): v = ' '.join(map(str, v[2:] if len(v) > 2 and str(v[1]) in ('-lc', '-c', '-Command') else v))
    return _cut(' '.join(str(v).split()), TARGET_N)


# THE CODING CHAT DRAWS A STEP FROM ITS OWN ARGUMENTS (chatStream.js -> agentSteps.describeCall: "Read store.py", "Ran pytest"), and an
# edit as its diff ("Edited budget.py (+12 −3)", the owner 2026-11-06: "i do like you can review the code diffs"). Kept small: the strings
# a step line is built from, each cut short, and an edit's own before/after - never a tool's output
ARG_N, EDIT_N = 300, 20000
# ...and `name`: which of his skills, routines or people a Taskuary tool was asked for is what its line says (walk 26, 2026-11-27: "read your skills")
_ARG_KEYS = _TARGET_KEYS + ('glob', 'title', 'dir_path', 'directory', 'q', 'search_term', 'regex', 'notebook_path', 'name', 'skill', 'routine')


def _args(a: dict) -> dict: return {k: _cut(v, ARG_N) for k, v in a.items() if k in _ARG_KEYS and isinstance(v, str) and v.strip()}


def _edit(a: dict) -> dict | None:
    "An edit's before/after as the tool was handed it: {parts: [{old, new}]} - a Write is all new, a MultiEdit each of its edits."
    one = lambda o, n: {'old': str(o or '')[:EDIT_N], 'new': str(n or '')[:EDIT_N]}
    if isinstance(a.get('edits'), list): parts = [one(e.get('old_string'), e.get('new_string')) for e in a['edits'] if isinstance(e, dict)]
    elif 'old_string' in a or 'new_string' in a: parts = [one(a.get('old_string'), a.get('new_string'))]
    elif isinstance(a.get('content'), str): parts = [one('', a['content'])]
    else: return None
    return {'parts': parts[:20]} if parts else None


def _parsed(args):
    "A call's arguments as given, or the object a JSON string of them holds (Codex's function_call, an OpenAI-style tool call)."
    if not isinstance(args, str): return args
    try: j = json.loads(args)
    except ValueError: return args
    return j if isinstance(j, dict) else args


def did(s: dict, out) -> None:
    "What a browser call's own output says it did (browsergate.DID, written where the page was read), kept on its step for every surface."
    from .browsergate import did_of
    if (w := did_of(out)): s['did'] = w


def _tool(name, args, at=None) -> dict:
    # ...read as the object they are (2026-11-17): kept as a string, a call had no args, file or edit, so the chat drew a write by its own
    # text and an email draft as "Running a command" (agentSteps.describeCall)
    args = hide_draft(name, _parsed(args))
    s = {'k': 'tool', 'name': str(name or 'tool'), 'text': _target(args), 'at': at}
    a = args if isinstance(args, dict) else {}
    if (kept := _args(a)): s['args'] = kept
    if name in _FILE_TOOLS and (e := _edit(a)): s['edit'] = e
    # a command the agent DESCRIBED reads as what it was for; the command itself stays one click away
    if str(a.get('description') or '').strip() and (a.get('command') or a.get('cmd')):
        s['text'], s['detail'] = _cut(a['description'], TARGET_N), _cut(a.get('command') or a.get('cmd'), 4000)
    f = a.get('file_path') or a.get('path') or a.get('filePath') or a.get('absolute_path')
    if name in _FILE_TOOLS and f: s['file'] = str(f)
    todos = a.get('todos') or a.get('plan')
    if isinstance(todos, list) and todos:
        items = [{'text': _cut(t.get('content') or t.get('step') or t.get('text') or '', 300),
                  'status': str(t.get('status') or 'pending')} for t in todos if isinstance(t, dict)]
        if items: return {'k': 'plan', 'name': str(name), 'items': items, 'at': at}
    return s


def _blocks(content):
    return content if isinstance(content, list) else [{'type': 'text', 'text': content}] if isinstance(content, str) else []


# ── each CLI's own log ───────────────────────────────────────────────────────────────────
_FOUND = {}                     # conversation id -> its file: a glob over every project folder is not paid on each read


def _newest(base: Path, pattern: str):
    k = (str(base), pattern)
    if k in _FOUND and _FOUND[k].is_file(): return _FOUND[k]
    f = next(iter(sorted(base.glob(pattern), key=lambda p: -p.stat().st_mtime)), None)
    if f: _FOUND[k] = f
    return f


def _claude_file(ext: str): return _newest(_home() / '.claude' / 'projects', f'*/{ext}.jsonl')


def _hunks(sp) -> list:
    "Claude's own structuredPatch for an edit (its toolUseResult): the hunks with their real line numbers, as git writes them."
    keep = ('oldStart', 'oldLines', 'newStart', 'newLines')
    return [{**{k: h.get(k) for k in keep}, 'lines': [str(l) for l in h.get('lines') or []][:2000]}
            for h in (sp or [])[:50] if isinstance(h, dict) and isinstance(h.get('lines'), list)]


# A COMPACTION IS THE CLI'S OWN, NOT ANYONE'S WORDS (the owner, 2026-11-10: "what is this garbage? automated compaction? it shoudl not show it
# please just say it was compacted"): Claude writes a `compact_boundary` system entry, then the summary it carries on from as a USER entry
# marked isCompactSummary - drawn as the owner's bubble, "This session is being continued..." and all. One `compact` step in their place
COMPACTED = 'Conversation compacted'
def _compact(out: list, at):
    if not (out and out[-1]['k'] == 'compact'): out.append({'k': 'compact', 'text': COMPACTED, 'at': at})


# ONLY WHAT A HUMAN TYPED IS THE OWNER'S (the owner, 2026-11-10: "this is obvious stuff that your stress test should be catching.."): Claude
# writes its own user-role entries too - a background task's <task-notification>, another agent's message, "[Request interrupted by user]".
# The log says who: `origin.kind` is 'human' on a typed line. A log too old to carry one is read by Claude's own test for its markers - a
# leading <tag>, or the interrupt's bracket - and the line typed MID-TURN, which it keeps as a queued_command attachment, is the owner's too
_CHROME = re.compile(r'^(?:<[a-z][\w-]*[\s>]|\[Request interrupted by user[^\]]*\])')
def _typed(j: dict, x: str) -> bool:
    kind = (j.get('origin') or {}).get('kind') if isinstance(j.get('origin'), dict) else None
    return kind == 'human' if kind else not (_CHROME.match(x) or x.startswith('Caveat:'))
def _texts(content) -> list: return [x for b in _blocks(content) if b.get('type') == 'text' and (x := str(b.get('text') or '').strip())]


# EACH LOG IS READ AS A FEED, one line at a time onto a state ({'out': the steps, ...what a later line completes}): the whole file at once
# (_read_all), or only the lines a growing log added since (cli_steps) - the same steps either way
def _read_all(path: Path, line_of) -> list:
    st = {'out': []}
    for line in path.read_text(encoding='utf-8', errors='replace').splitlines():
        try: j = json.loads(line)
        except ValueError: continue
        line_of(st, j)
    return st['out']


def _claude(path: Path) -> list: return _read_all(path, _claude_line)


def _claude_line(st: dict, j) -> None:
    "One line of a Claude Code log onto `st` - a tool call its later result completes is kept by id (`uses`)."
    out, uses = st['out'], st.setdefault('uses', {})
    if not isinstance(j, dict): return
    if j.get('isCompactSummary') or (j.get('type') == 'system' and j.get('subtype') == 'compact_boundary'):
        if not j.get('isSidechain'): _compact(out, j.get('timestamp'))
        return
    q = j.get('attachment') if j.get('type') == 'attachment' and isinstance(j.get('attachment'), dict) else {}
    if q.get('type') == 'queued_command' and not j.get('isSidechain'):
        out += [{'k': 'you', 'text': _cut(x, YOU_N), 'at': j.get('timestamp') or q.get('timestamp')} for x in _texts(q.get('prompt')) if _typed(q, x)]
        return
    if j.get('isMeta') or j.get('isSidechain') or j.get('type') not in ('user', 'assistant'): return
    at, msg = j.get('timestamp'), j.get('message') or {}
    # ...an API error is a failure, said as one; any other line Claude writes in the agent's place ("No response requested.") is no one's
    if j['type'] == 'assistant' and (j.get('isApiErrorMessage') or j.get('sessionFailureNotice')):
        out.append({'k': 'error', 'text': _cut(' '.join(_texts(msg.get('content'))) or 'The model could not answer.', 400), 'at': at}); return
    if j['type'] == 'assistant' and msg.get('model') == '<synthetic>': return
    # ...an edit's result carries the patch Claude wrote, line numbers and all: it replaces the before/after its call was handed
    res = j.get('toolUseResult') if isinstance(j.get('toolUseResult'), dict) else {}
    for b in _blocks(msg.get('content')):
        t = b.get('type')
        if t == 'tool_result' and (s := uses.get(b.get('tool_use_id'))) and (h := _hunks(res.get('structuredPatch'))): s['edit'] = {'hunks': h}
        if t == 'tool_result' and (s := uses.get(b.get('tool_use_id'))): did(s, ' '.join(_texts(b.get('content'))) if isinstance(b.get('content'), list) else b.get('content'))
        # ...A CALL THAT FAILED READS AS FAILED, with what it said (a held step's "Taskuary held this" too - the chat draws that held, not red)
        if t == 'tool_result' and b.get('is_error') and (s := uses.get(b.get('tool_use_id'))):
            s['status'], s['output'] = 'failed', _cut(' '.join(_texts(b.get('content'))) if isinstance(b.get('content'), list) else b.get('content'), 400)
        if j['type'] == 'user':
            if t == 'text' and (x := str(b.get('text') or '').strip()) and _typed(j, x): out.append({'k': 'you', 'text': _cut(x, YOU_N), 'at': at})
        elif t == 'thinking' and str(b.get('thinking') or '').strip(): out.append({'k': 'thought', 'text': _cut(b['thinking'], THOUGHT_N), 'at': at})
        elif t == 'text' and str(b.get('text') or '').strip(): out.append({'k': 'said', 'text': _cut(b['text'], SAID_N), 'at': at})
        elif t == 'tool_use': out.append(s := _tool(b.get('name'), b.get('input'), at)); uses[b.get('id')] = s


def _codex_file(ext: str): return _newest(_home() / '.codex' / 'sessions', f'**/rollout-*{ext}.jsonl')


def _codex(path: Path) -> list: return _read_all(path, _codex_line)


def _codex_line(st: dict, j) -> None:
    out = st['out']
    if not isinstance(j, dict): return
    p, at = j.get('payload') or {}, j.get('timestamp')
    if j.get('type') == 'compacted': _compact(out, at); return           # ...and Codex's own compaction, its rollout's `compacted` item
    if j.get('type') == 'event_msg' and p.get('type') == 'user_message' and str(p.get('message') or '').strip():
        out.append({'k': 'you', 'text': _cut(p['message'], YOU_N), 'at': at})
    if j.get('type') != 'response_item': return
    t = p.get('type')
    if t == 'reasoning':
        # its summary when the model wrote one; the rest is encrypted and stays that way
        x = '\n\n'.join(str(s.get('text') or '') for s in p.get('summary') or [] if isinstance(s, dict)).strip()
        if x: out.append({'k': 'thought', 'text': _cut(x, THOUGHT_N), 'at': at})
    elif t == 'message' and p.get('role') == 'assistant':
        x = '\n'.join(str(c.get('text') or '') for c in p.get('content') or [] if isinstance(c, dict)).strip()
        if x: out.append({'k': 'said', 'text': _cut(x, SAID_N), 'at': at})
    elif t in ('function_call', 'custom_tool_call', 'local_shell_call'):
        args = p.get('arguments') or p.get('input') or (p.get('action') or {})
        if t == 'custom_tool_call' and p.get('name') == 'apply_patch':
            # ...each file with its own part of the patch, the diff the coding chat draws (chatStream.js)
            cuts = re.split(r'^\*\*\* (?:Update|Add|Delete) File: (.+)$', re.sub(r'\n?\*\*\* End Patch\s*$', '', str(args)), flags=re.M)
            out += [{'k': 'tool', 'name': 'apply_patch', 'text': _cut(f, TARGET_N), 'file': f, 'at': at, 'edit': {'patch': p.strip('\n')[:EDIT_N]}}
                    for f, p in zip(cuts[1::2], cuts[2::2])] or [_tool('apply_patch', '', at)]
        elif t == 'custom_tool_call' and (cmds := re.findall(r'\bcmd:\s*"((?:[^"\\]|\\.)*)"', str(args))):
            out += [{'k': 'tool', 'name': 'shell', 'text': _cut(_hide_flags(c.replace('\\"', '"')), TARGET_N), 'at': at} for c in cmds]   # codex's js harness: the commands it ran
        else: out.append(_tool(p.get('name') or 'shell', args, at))


def _copilot_file(ext: str):
    p = _home() / '.copilot' / 'session-state' / ext / 'events.jsonl'
    return p if p.is_file() else None


def _copilot(path: Path) -> list: return _read_all(path, _copilot_line)


def _copilot_line(st: dict, j) -> None:
    out = st['out']
    if not isinstance(j, dict): return
    d, at, t = j.get('data') or {}, j.get('timestamp'), j.get('type')
    if t == 'user.message' and str(d.get('content') or '').strip(): out.append({'k': 'you', 'text': _cut(d['content'], YOU_N), 'at': at})
    elif t == 'assistant.message':
        if str(d.get('reasoningText') or '').strip(): out.append({'k': 'thought', 'text': _cut(d['reasoningText'], THOUGHT_N), 'at': at})
        if str(d.get('content') or '').strip(): out.append({'k': 'said', 'text': _cut(d['content'], SAID_N), 'at': at})
    elif t == 'tool.execution_start': out.append(s := _tool(d.get('toolName'), d.get('arguments'), at)); st.setdefault('uses', {})[d.get('toolCallId')] = s
    # ...A TOOL'S FAILURE IS ITS CALL'S, as Claude's is (design round 5, 2026-11-19): a note of its own drew the tool's words to the agent whole
    elif t == 'tool.execution_complete' and d.get('success') is False and (s := st.get('uses', {}).get(d.get('toolCallId'))):
        s['status'], s['output'] = 'failed', _cut((d.get('error') or {}).get('message') if isinstance(d.get('error'), dict) else d.get('error') or 'a tool failed', 400)


def _gemini_file(ext: str):
    """gemini names no file by id: the chat file that carries it (layout from its docs - sessionfiles)."""
    for p in sorted((_home() / '.gemini' / 'tmp').glob('*/chats/session-*.json*'), key=lambda p: -p.stat().st_mtime)[:200]:
        try:
            if ext in p.read_text(encoding='utf-8', errors='replace')[:4000] or p.stem.endswith(ext[:8]): return p
        except OSError: continue
    return None


def _gemini(path: Path) -> list:
    try: j = json.loads(path.read_text(encoding='utf-8', errors='replace'))
    except ValueError: return []
    out = []
    for m in (j.get('messages') if isinstance(j, dict) else j) or []:
        if not isinstance(m, dict): continue
        at, text = m.get('timestamp'), m.get('content') if isinstance(m.get('content'), str) else ' '.join(
            str(x.get('text') or '') for x in m.get('content') or [] if isinstance(x, dict))
        if m.get('type') == 'user':
            if text.strip(): out.append({'k': 'you', 'text': _cut(text, YOU_N), 'at': at})
            continue
        for th in m.get('thoughts') or []:
            x = ': '.join(str(th.get(k) or '') for k in ('subject', 'description') if th.get(k)) if isinstance(th, dict) else str(th)
            if x.strip(): out.append({'k': 'thought', 'text': _cut(x, THOUGHT_N), 'at': at})
        out += [_tool(c.get('name'), c.get('args'), at) for c in m.get('toolCalls') or [] if isinstance(c, dict)]
        if text.strip(): out.append({'k': 'said', 'text': _cut(text, SAID_N), 'at': at})
    return out


# cli name (terminal.cli_of / transcript.Brain) -> (find the file by conversation id, read it, what to call it)
READERS = {'claude': (_claude_file, _claude, 'Claude Code log'), 'codex': (_codex_file, _codex, 'Codex rollout'),
           'copilot': (_copilot_file, _copilot, 'Copilot session log'), 'gemini': (_gemini_file, _gemini, 'Gemini chat file')}
# ...the logs written a line at a time, read as a feed (_read_all): a log that grew is read from where the last read stopped (cli_steps)
FEEDS = {_claude: _claude_line, _codex: _codex_line, _copilot: _copilot_line}


# ...READ ONCE PER VERSION OF THE LOG (the owner's live app, 2026-11-16: a coding task's chat took 15-43 s a poll - every poll parsed each of its
# sessions' whole CLI log again, ~1 s per 100 MB, and the page polls every few seconds): kept by the file, read again only when the log changed
# ...AND A LOG THAT GROWS IS READ ONLY WHERE IT GREW (the owner's live app, the same day: a WORKING agent's log grows every few seconds, so every
# poll missed and parsed the whole multi-hundred-MB log again - 25-40 s a call): the bytes read so far (`pos`) and the parser's state are kept,
# and only what was appended since is read, its last line left for later until it is whole. A log that shrank or was replaced (its head is
# not the one read) is read afresh. ONE READ OF A LOG AT A TIME: two polls at once wait on its lock, and the second finds it read
_STEPS, _STEPS_LOCK = {}, threading.Lock()
HEAD = 4096                                     # the bytes that say it is still the same file

def _read_from(f: Path, pos: int) -> bytes:
    "The log's bytes from `pos` to its end (one place, so a test can count what is read)."
    with open(f, 'rb') as h: h.seek(pos); return h.read()


def _head(f: Path) -> bytes:
    with open(f, 'rb') as h: return h.read(HEAD)


def _fed(f: Path, line_of, hit: dict | None) -> dict:
    "`hit` brought up to the log's end: {'pos', 'head', 'st'} - from where it stopped when the log only grew, else from the start."
    head = _head(f)
    if not hit or f.stat().st_size < hit['pos'] or head[:min(len(head), len(hit['head']))] != hit['head'][:min(len(head), len(hit['head']))]:
        hit = {'pos': 0, 'head': b'', 'st': {'out': []}}
    data = _read_from(f, hit['pos'])
    cut = data.rfind(b'\n') + 1
    lines, rest = data[:cut].split(b'\n'), data[cut:]
    # ...a last line with no newline yet is read when it parses whole (a log that ends without one); else it waits for the next read
    try: tail = json.loads(rest.decode('utf-8', errors='replace')) if rest.strip() else None
    except ValueError: tail = None
    else: cut += len(rest)
    for raw in lines:
        if not raw.strip(): continue
        try: j = json.loads(raw.decode('utf-8', errors='replace'))
        except ValueError: continue
        line_of(hit['st'], j)
    if tail is not None: line_of(hit['st'], tail)
    hit['pos'] += cut
    if len(hit['head']) < HEAD: hit['head'] = head
    return hit


def _cli_read(cli: str, ext: str):
    "(the log's kept read - {'st': {'out': steps}, 'ver'}, its steps never edited by a reader -, source), or (None, '') where none can be read."
    r = READERS.get(str(cli or '').split('/')[-1].removesuffix('.exe'))
    if not (r and ext): return None, ''
    try:
        f = r[0](str(ext))
        if not f: return None, ''
        key = (r[2], str(f))
        with _STEPS_LOCK:
            if len(_STEPS) > 64: _STEPS.clear()
            slot = _STEPS.setdefault(key, {'lock': threading.Lock(), 'hit': None})
        with slot['lock']:
            st, line_of = f.stat(), FEEDS.get(r[1])
            ver = (st.st_mtime_ns, st.st_size)
            if line_of: slot['hit'] = _fed(f, line_of, slot['hit']) if not slot['hit'] or slot['hit'].get('ver') != ver else slot['hit']
            elif not slot['hit'] or slot['hit'].get('ver') != ver: slot['hit'] = {'st': {'out': r[1](f)}}
            slot['hit']['ver'] = ver
            return slot['hit'], r[2]
    except Exception as e:
        logger.debug(f'session record: {cli} log for {ext} unreadable - {e}'); return None, ''


def cli_steps(cli: str, ext: str) -> tuple[list, str]:
    """(steps, source) from the CLI's own log, or ([], '') when it keeps none we can read."""
    hit, src = _cli_read(cli, ext)
    return ([dict(x) for x in hit['st']['out']], src) if hit else ([], '')


# A LONG SESSION'S LOG IS MARKED ONCE, NOT ON EVERY READ OF ITS CHAT (the owner's restart, 2026-11-16: GET .../conversation took 7 s, and a 200 MB
# log's ~100,000 steps run through mark_briefs on each of the page's polls held the interpreter from every other request): kept beside the log's
# read, for as long as neither the log nor the task's kept seeds change
def marked_steps(tid: int, cli: str, ext: str) -> tuple[list, str]:
    "cli_steps, each told step marked as the seed it was (mark_briefs) - a copy of each step, so a reader may edit what it gets."
    hit, src = _cli_read(cli, ext)
    if not hit: return [], ''
    try: sv = (lambda st: (st.st_mtime_ns, st.st_size))(_seeds_path(tid).stat())
    except OSError: sv = None
    # ...only a told step is marked, each once: the rest is what the log says (a tool step a later result completes included), read fresh
    memo, mark, out = hit.setdefault('marks', {}).setdefault((int(tid), sv), {}), None, []
    for i, x in enumerate(hit['st']['out']):
        if x.get('k') not in ('you', 'brief'): out.append(dict(x)); continue
        if (c := memo.get(i)) is None or c[0] != x.get('text'): mark = mark or _marker(tid); c = memo[i] = (x.get('text'), mark(dict(x)))
        out += [dict(y) for y in c[1]]
    return out, src


# WHAT A RUN COST (the owner, 2026-10-22: cost & time per run): the tokens each CLI's own log counts, from `since` - a resumed
# conversation's log holds every earlier run too. {'in': every input token, cached ones included, 'cached', 'out', 'cost'?}; a log
# that counts nothing gives {}, and only a log that prices its run gives 'cost' - an unknown cost is said by saying nothing, never $0.
def _after(at, since) -> bool: return not since or _local(at) >= since


def _claude_usage(path: Path, since: str) -> dict:
    msgs, cost = {}, 0.0
    for line in path.read_text(encoding='utf-8', errors='replace').splitlines():
        try: j = json.loads(line)
        except ValueError: continue
        if j.get('type') != 'assistant' or j.get('isSidechain') or not _after(j.get('timestamp'), since): continue
        m = j.get('message') or {}
        if isinstance(m.get('usage'), dict): msgs[m.get('id') or len(msgs)] = m['usage']    # one message spans lines, each with its usage
        if isinstance(j.get('costUSD'), (int, float)): cost += j['costUSD']
    if not msgs: return {}
    n = lambda k: sum(int(u.get(k) or 0) for u in msgs.values())
    cached = n('cache_read_input_tokens')
    return {'in': n('input_tokens') + n('cache_creation_input_tokens') + cached, 'cached': cached, 'out': n('output_tokens'),
            **({'cost': round(cost, 4)} if cost else {})}


def _codex_usage(path: Path, since: str) -> dict:
    got = {'in': 0, 'cached': 0, 'out': 0}
    for line in path.read_text(encoding='utf-8', errors='replace').splitlines():
        try: j = json.loads(line)
        except ValueError: continue
        p = j.get('payload') or {}
        if j.get('type') != 'event_msg' or p.get('type') != 'token_count' or not _after(j.get('timestamp'), since): continue
        u = (p.get('info') or {}).get('last_token_usage') or {}       # each turn's own; total_token_usage runs across runs
        for k, f in (('in', 'input_tokens'), ('cached', 'cached_input_tokens'), ('out', 'output_tokens')): got[k] += int(u.get(f) or 0)
    return got if got['in'] or got['out'] else {}


def _gemini_usage(path: Path, since: str) -> dict:
    try: j = json.loads(path.read_text(encoding='utf-8', errors='replace'))
    except ValueError: return {}
    got = {'in': 0, 'cached': 0, 'out': 0}
    for m in (j.get('messages') if isinstance(j, dict) else j) or []:
        t = m.get('tokens') if isinstance(m, dict) else None
        if not isinstance(t, dict) or not _after(m.get('timestamp'), since): continue
        got['in'] += int(t.get('input') or 0); got['cached'] += int(t.get('cached') or 0)
        got['out'] += int(t.get('output') or 0) + int(t.get('thoughts') or 0)
    return got if got['in'] or got['out'] else {}


USAGE = {'claude': _claude_usage, 'codex': _codex_usage, 'gemini': _gemini_usage}


def cli_usage(cli: str, ext: str, since: str = '') -> dict:
    """What this run cost by its CLI's own count, from `since` (local time) - {} when the CLI keeps no count we can read."""
    name = str(cli or '').split('/')[-1].removesuffix('.exe')
    if not (ext and name in USAGE): return {}
    try:
        f = READERS[name][0](str(ext))
        return USAGE[name](f, since) if f else {}
    except Exception as e:
        logger.debug(f'session record: {cli} usage for {ext} unreadable - {e}'); return {}


def _models(cli: str, f: Path) -> list:
    "Each model the run's log names, in order: claude's assistant messages, codex's turn contexts, gemini's messages."
    if cli == 'gemini':
        try: j = json.loads(f.read_text(encoding='utf-8', errors='replace'))
        except ValueError: return []
        return [m.get('model') for m in (j.get('messages') if isinstance(j, dict) else j) or [] if isinstance(m, dict) and m.get('model')]
    out = []
    for line in f.read_text(encoding='utf-8', errors='replace').splitlines():
        try: j = json.loads(line)
        except ValueError: continue
        if cli == 'claude' and j.get('type') == 'assistant': out.append((j.get('message') or {}).get('model'))
        elif cli == 'codex' and j.get('type') == 'turn_context': out.append((j.get('payload') or {}).get('model'))
    return [m for m in out if m and m != '<synthetic>']


def run_model(cli: str, ext: str) -> str:
    "The model a run's own log says answered last - '' when its CLI keeps no log we read, or the log names none."
    name = str(cli or '').split('/')[-1].removesuffix('.exe')
    if not (ext and name in USAGE): return ''
    try: f = READERS[name][0](str(ext)); ms = _models(name, f) if f else []
    except Exception as e: logger.debug(f'session record: {cli} model for {ext} unreadable - {e}'); return ''
    return ms[-1] if ms else ''


def took(steps: list, started: str, ended: str = '') -> int | None:
    """Seconds from the run's start to the last thing it did - not to when its pane closed, which can be hours of waiting on the
    owner later. A run whose log has no times is measured to `ended`; None when the start is unknown."""
    if not started: return None
    times = [t for x in steps if x.get('at') and (t := _local(x['at'])) >= started]
    end = max(times) if times else ended
    try: return max(0, int((datetime.fromisoformat(end) - datetime.fromisoformat(started)).total_seconds())) if end else None
    except ValueError: return None


def screen_steps(text: str) -> list:
    """No readable log (cursor, devin, muse, a pane with no id yet): what was on screen is still the record."""
    return [{'k': 'screen', 'text': str(text).strip()[-SAID_N:]}] if str(text or '').strip() else []


# ── the general agent: its turns are comments, its steps were thrown away with the next turn ──
def _gen_path(tid: int) -> Path:
    d = session_artifacts.root() / str(int(tid)); d.mkdir(parents=True, exist_ok=True)
    return d / 'general-steps.jsonl'


def _live_path(tid: int) -> Path: return _gen_path(tid).with_name('general-live.json')
# A TURN UNDER WAY IS ON DISK TOO (the product audit, 2026-11-08): its words and steps lived only in the process until the turn filed its
# reply, so a restart mid-turn erased 70 seconds of work and said nothing. The trace so far is written as it grows; the turn's own end
# takes it away (drop_live), and one still there at start-up is a turn the restart cut (general.keep_cut_turns)
def keep_live(tid: int, trace: list):
    p = _live_path(tid); tmp = p.with_suffix('.tmp')
    tmp.write_text(json.dumps(trace, default=str), encoding='utf-8'); tmp.replace(p)
def drop_live(tid: int): _live_path(tid).unlink(missing_ok=True)
def cut_turns() -> list:
    "[(task id, its trace)] of every turn a restart cut, each taken off disk as it is read."
    out = []
    for p in session_artifacts.root().glob('*/general-live.json'):
        try: out.append((int(p.parent.name), json.loads(p.read_text(encoding='utf-8')) or []))
        except (ValueError, OSError) as e: logger.debug(f'cut turn {p} unreadable - {e}')
        p.unlink(missing_ok=True)
    return out
# A LINE OF HIS STEERED INTO THE TURN AT WORK CUTS IT WHERE IT WAS HEARD (the owner, 0.4.0.26: "when i type in prompt the agent is typing on top
# of it then under it"): one CLI turn goes on under his line, but what it wrote before stands above the line as it was drawn, and the turn
# under it was drawn from the whole trace - its first words over his line and again under it. GeneralSession.steer marks the trace just
# before the hand-over is written down; what stands under his line, at work and filed, is what came after the newest mark. `upto`: the
# newest hand-over a read's ledger holds - a mark whose hand-over that read has not seen yet cuts nothing, so no read cuts the turn while
# his line still waits by the box
HEARD = 'heard'
def heard_mark() -> dict: return {'type': HEARD, 'name': '', 'detail': '', 'at': time.time()}
def since_heard(trace: list, upto: float = float('inf')) -> list:
    "The part of a turn's trace under the newest line steered into it (heard_mark) - all of it where none was."
    xs = list(trace or [])
    cut = max((i for i, e in enumerate(xs) if e.get('type') == HEARD and float(e.get('at') or 0) <= upto), default=-1)
    return xs[cut + 1:]
def said(trace: list) -> str:
    "What a turn said so far, under the newest line steered into it: its text, in order."
    return '\n\n'.join(str(e.get('detail')).strip() for e in since_heard(trace)
                       if e.get('type') == 'progress' and e.get('name') in ('text', 'agent_message') and str(e.get('detail') or '').strip())


ACCOUNT_N, RESULT_N = 4000, 300
def account(trace: list) -> str:
    "A turn's steps as plain lines - each call with what came back, cut short, and what it said: what the turn after a stopped one is told."
    out, at = [], {}
    for e in since_heard(trace):
        k, name, d = e.get('type'), e.get('name'), e.get('detail')
        if k == 'tool_call':
            s = _tool(name, (d or {}).get('args') if isinstance(d, dict) else d)
            out.append(f"- {s['name']}: {s.get('detail') or s.get('text') or ''}".rstrip(': '))
            if isinstance(d, dict) and d.get('tool_call_id'): at[d['tool_call_id']] = len(out) - 1
        elif k == 'tool_result' and isinstance(d, dict) and out:
            i = at.get(d.get('tool_call_id'), len(out) - 1)
            out[i] += f" -> {_cut(' '.join(str(d.get('result') or '').split()), RESULT_N)}"
        elif k == 'progress' and name in ('text', 'agent_message') and str(d or '').strip(): out.append(f"- said: {_cut(' '.join(str(d).split()), RESULT_N)}")
    text = '\n'.join(out)
    return text if len(text) <= ACCOUNT_N else '…' + text[-ACCOUNT_N:]
def _acc_path(tid: int) -> Path: return _gen_path(tid).with_name('general-accounts.jsonl')
def keep_account(tid: int, reply_id, trace: list):
    "A stopped turn's account (account), kept under the line it was filed as."
    if (a := account(trace)):
        with _acc_path(tid).open('a', encoding='utf-8') as f: f.write(json.dumps({'reply': reply_id, 'account': a}) + '\n')
def account_of(tid: int, reply_id) -> str:
    "The account kept for the stopped turn filed as `reply_id` - '' with none."
    try: rows = [json.loads(l) for l in _acc_path(tid).read_text(encoding='utf-8').splitlines() if l.strip()]
    except (OSError, ValueError): return ''
    return next((r.get('account') or '' for r in reversed(rows) if r.get('reply') == reply_id), '')


def keep_turn(tid: int, reply_id, trace: list):
    """A general turn's tool calls and thinking, filed under the reply they led to (general.send_prompt)."""
    if not (steps := trace_steps(since_heard(trace))): return
    with _gen_path(tid).open('a', encoding='utf-8') as f: f.write(json.dumps({'reply': reply_id, 'steps': steps}) + '\n')


def _cut_said(text) -> str:
    """A failed call's words, cut in what happened and never across the agent's next-step line after it (the UI judge, 2026-11-18: cut at
    400 characters, a 395-character refusal ended "...on the task. Nex…" in the owner's note, its step no longer a line the page leaves out).
    The step's line starts after a line break or the app's own mark for one (agenttools.LINE_MARK, as agents._result_text joins them)."""
    from .agenttools import LINE_MARK, NEXT_STEP, STEP_MAX, WHAT_MAX
    s = str(text or '').strip()
    for sep in (f'\n{NEXT_STEP}', f'{LINE_MARK}{NEXT_STEP}'):
        head, at, step = s.rpartition(sep)
        if at: return _cut(head, WHAT_MAX + 1) + at + _cut(step, STEP_MAX + 1)
    return _cut(s, WHAT_MAX + 1)


def trace_steps(trace: list) -> list:
    "A chat turn's trace as steps, the one shape every road's record reads in - the turn at work's too (conversation.items)."
    from .viewspec import MARK
    steps, calls = [], {}
    for e in trace or []:
        k, name, d = e.get('type'), e.get('name'), e.get('detail')
        # ...A CALL WHOSE RESULT CAME BACK HAS FINISHED (walk evidence, 2026-11-17): left without a status, the newest call read as running until
        # another step came (chatStream.eventsOf) - "Reading notes.md" stood on the working line for 10 s while the model wrote its answer
        # ...and ONE THAT FAILED IS FAILED, its words on it (the real-Claude walk, 2026-11-19: a Write refused with "File has not been read yet"
        # read completed - its diff drawn as made, then again for the retry - and its error stood as a raw note the page could tie to no row)
        if k == 'tool_result' and isinstance(d, dict) and (s := calls.get(d.get('tool_call_id') or name)):
            s['status'] = 'failed' if d.get('is_error') else 'completed'
            if d.get('is_error') and not s.get('output'): s['output'] = _cut_said(d.get('result'))
            did(s, d.get('result'))
        if k == 'tool_call':
            steps.append(s := _tool(name, (d or {}).get('args') if isinstance(d, dict) else d))
            if isinstance(d, dict): calls[d.get('tool_call_id')] = s
        # ...a VIEW the agent showed keeps its answer, the checked spec the chat draws (2026-11-09): its arguments are cut to strings here, so
        # once the turn was filed the table or chart was gone from the chat - only the live turn had ever drawn one
        elif k == 'tool_result' and isinstance(d, dict) and MARK in str(d.get('result') or '') and (s := calls.get(d.get('tool_call_id') or name)):
            s['output'] = str(d['result'])
        # ...a thought still being written is ONE open step its snapshots update (agents.ACPSteps._thinking), the whole paragraph taking its place
        elif k == 'live' and name == 'thinking' and str(d or '').strip():
            if steps and steps[-1].get('live'): steps[-1]['text'] = _cut(d, THOUGHT_N)
            else: steps.append({'k': 'thought', 'text': _cut(d, THOUGHT_N), 'live': True})
        elif k == 'progress' and name in ('thinking', 'reasoning') and str(d or '').strip():
            if steps and steps[-1].get('live'): steps.pop()
            steps.append({'k': 'thought', 'text': _cut(d, THOUGHT_N)})
        elif k == 'progress' and name in ('text', 'agent_message') and str(d or '').strip(): steps.append({'k': 'said', 'text': _cut(d, SAID_N)})
        # ...named by the call it came from, so the page reads a Taskuary tool's refusal as the owner's words alone (stepWhy.forOwner)
        elif k == 'tool_result' and isinstance(d, dict) and d.get('is_error'):
            s = calls.get(d.get('tool_call_id') or name)
            steps.append({'k': 'error', 'text': _cut_said(d.get('result')), **({'name': s['name']} if s else {})})
        elif k == 'error': steps.append({'k': 'error', 'text': _cut((d or {}).get('result') if isinstance(d, dict) else d, 400)})
    return steps


# TASKUARY'S INSTRUCTIONS ARE NOT THE OWNER'S WORDS (the owner, 2026-10-30): a coding agent's log has the prompt Taskuary typed into it
# as the first user turn, and the record showed it as "Told" beside what the owner typed into the pane. Each seed is kept here as it
# was sent (terminal.spawn), and a told step that IS one is a `brief` - drawn as one folded line, "Taskuary's instructions".
SEED_N = 160            # a typed seed is flattened and may be clipped (terminal.fit_typed): its head is what both copies share

def _seeds_path(tid: int) -> Path:
    d = session_artifacts.root() / str(int(tid)); d.mkdir(parents=True, exist_ok=True)
    return d / 'seeds.jsonl'


def _flat(s) -> str: return ' '.join(str(s or '').split()).removesuffix('…')


def keep_seed(tid: int, seed: str):
    try:
        with _seeds_path(tid).open('a', encoding='utf-8') as f: f.write(json.dumps({'seed': _flat(seed)[:SEED_N]}) + '\n')
    except OSError as e: logger.warning(f'the seed of task {tid} was not kept: {e}')


# THE WAITING ROOM'S BATCH TYPED INTO A PTY (waitroom.batch) is Taskuary's head round the owner's notes: drawn whole it was their bubble, "While
# you were working, the owner queued 1 note for you..." (the owner, 2026-11-09: only what they typed, or what came in on the thread, is an input)
# ...WHO left them is a name of a few words (waitroom.batch: the owner, Taskuary, a teammate, both) - bounded, or a long step of words with no
# stop in them was searched from every word to its end, and a 200 MB log's steps took minutes (2026-11-16)
# ...its words before 2026-11-27 ("Take them in order, ...") too, as old records hold them
_QUEUED = re.compile(r'(?:While you were working, (?P<a>[\w ]{1,40}?) queued \d+ notes? for you(?:, oldest first:|\. Take them in order, after finishing '
                     r'the step you are on; if one conflicts with work already done, say so instead of undoing it:)|(?P<b>[\w ]{1,40}?) left \d+ notes? '
                     r'for you(?: after the last session ended)?\. (?:Oldest first|Take them in order):)')
_LEFT = re.compile(r'\s*\(\d+ more notes? waits? behind this one.*$', re.S)
def queued(text):
    "[(k, text)] of a typed waiting-room batch - the owner's notes `you`, the rest `brief` - or None when `text` is not one."
    s = ' '.join(str(text or '').split())
    if ' for you' not in s: return None              # ...the words every head has, looked for at C speed before the pattern walks the step
    if not (m := _QUEUED.search(s)): return None
    if 'owner' not in (m.group('a') or m.group('b') or '').lower(): return [('brief', s)]
    rest = s[m.end():]; tail = _LEFT.search(rest)
    head, rest = (s[:m.end()] + (tail.group(0) if tail else '')).strip(), rest[:tail.start()] if tail else rest
    notes = [n.strip() for n in re.split(r'(?:^|\s)\(\d+\)\s+', rest) if n.strip()]
    return [('brief', head)] + [('you', n) for n in notes]


_CONTINUED = 'This session is being continued from a previous conversation'     # Claude Code's chrome over a compact summary
# A NOTE TASKUARY TYPED BEFORE IT MARKED ITS NOTES (2026-11-09/10): an approval's "The owner approved it and Taskuary ran `gh pr comment ...`"
# was kept as no seed and drew as the owner's line - its fixed opening, Taskuary's own words, is the mark left (chatStream.TOLD, the same)
TOLD = re.compile(r'^\s*(?:The owner (?:approved it|pressed .{1,60}? on what you set up)|Taskuary left \d+ notes? for you|While you were working, Taskuary queued \d+ notes?)')


def mark_briefs(tid: int, steps: list) -> list:
    """The told steps that are a seed Taskuary sent, as `brief` - and the owner's words a seed carries ("FROM THE OWNER: ..."), as their own
    `you` line just before it (outcomes.owner_split). A told step headed with those words is ours too, kept seed or not: only Taskuary writes
    them (2026-11-09: a typed resume lost a space - "try now" landed "trynow" - matched no kept seed, and the chat drew the whole wrapper,
    Resume's handover and all, as the owner's line). Compared without spacing, which a typed seed does not keep."""
    mark = _marker(tid)
    return [y for x in steps for y in mark(x)]


def _marker(tid: int):
    "mark_briefs' rule for one step - [the step it is, as `you`, `brief` or `compact`] - with the task's kept seeds read once."
    from .outcomes import owner_split
    p, seeds = _seeds_path(tid), set()
    if p.is_file():
        for line in p.read_text(encoding='utf-8', errors='replace').splitlines():
            try: seeds.add(''.join(str(json.loads(line).get('seed') or '').split()).removesuffix('…'))
            except ValueError: continue
    def ours(x):
        a = ''.join(_flat(x.get('text')).split())[:SEED_N]
        return any(s and a and (s.startswith(a) or a.startswith(s)) and min(len(a), len(s)) >= 20 for s in seeds)
    def mark(x):
        # ...a record SAVED before 2026-11-10 kept the summary as a told step, its structure gone: the CLI's own fixed opening is the one mark left
        if x.get('k') == 'you' and _flat(x.get('text')).startswith(_CONTINUED): return [{**x, 'k': 'compact', 'text': COMPACTED}]
        if x.get('k') == 'you' and TOLD.match(_flat(x.get('text'))) and queued(x.get('text')) is None: return [{**x, 'k': 'brief'}]
        if x.get('k') == 'you' and (b := queued(x.get('text'))) is not None: return [{**x, 'k': k, 'text': t} for k, t in b]
        if x.get('k') not in ('you', 'brief') or (x['k'] == 'you' and not ours(x) and not owner_split(x.get('text'))[0]): return [x]
        w, rest = owner_split(x.get('text'))
        return ([{**x, 'k': 'you', 'text': w}] if w else []) + ([{**x, 'k': 'brief', 'text': rest}] if rest.strip() else [])
    return mark


def general_steps(store, tid: int) -> list:
    from .general import ASSISTANT_TYPE, chat_rows, is_brief
    from .selfclose import is_raw
    p, by = _gen_path(tid), {}
    if p.is_file():
        for line in p.read_text(encoding='utf-8', errors='replace').splitlines():
            try: j = json.loads(line); by.setdefault(j.get('reply'), []).extend(j.get('steps') or [])
            except ValueError: continue
    # TASKUARY'S OWN NOTES IN THE CHAT ARE NOT THE AGENT'S WORDS (the owner, 2026-10-27, a finished agent's Result read "You replied in WhatsApp
    # on TQ-n ... I removed the unused draft"): a receipt or a note Taskuary files there (channels, the Advisor) is a `note` step, never the
    # said step its last words are read from. One by its actor (NOTE_ACTOR); one written before that, by having no agent turn filed with it -
    # each turn's reply is audited the moment it is written (general.send_prompt) - where the task has any such audit to go by
    turns = [_when(a.get('CreatedAt')) for a in store._rows("SELECT CreatedAt FROM audit WHERE EntityType='task' AND EntityId=? AND Action='assistant_reply'", (int(tid),))]
    def turn(c) -> bool:
        if c.get('Actor') == NOTE_ACTOR: return False
        if not turns: return True
        at = _when(c.get('CreatedAt'))
        try: t0 = datetime.strptime(at, '%Y-%m-%d %H:%M:%S')
        except ValueError: return True
        return any(0 <= (datetime.strptime(t, '%Y-%m-%d %H:%M:%S') - t0).total_seconds() <= 5 for t in turns if len(t) == 19)
    out = []
    for c in chat_rows(store, tid):
        mine = c.get('ActorType') == ASSISTANT_TYPE
        # a turn's own working comes BEFORE its reply - and the reply is the said step, so a streamed copy of it is not said twice
        # ...nor a quick answer's raw JSON, kept as its working while a quick answer was one JSON call (cut at SAID_N, it never parses)
        if mine: out += [s for s in by.get(c['CommentId'], []) if not (s['k'] == 'said' and (s['text'].strip() == str(c.get('Body') or '').strip() or is_raw(s['text'])))]
        out.append({'k': ('said' if turn(c) else 'note') if mine else 'brief' if is_brief(c) else 'you', 'text': _cut(c.get('Body'), SAID_N if mine else YOU_N), 'at': c.get('CreatedAt')})
    return out


# ── the record ───────────────────────────────────────────────────────────────────────────
def _saved_path(tid: int, sid: str) -> Path:
    d = session_artifacts.root() / str(int(tid)); d.mkdir(parents=True, exist_ok=True)
    return d / f"record-{re.sub(r'[^A-Za-z0-9._-]+', '-', str(sid))[:80]}.json"


def save(store, tid: int, sid: str, cli: str, ext: str, screen: str = '', started: str = '') -> dict:
    """Snapshot a session's steps beside the task (wrapup.wrap), so the record outlives the CLI's own log - with how long the run
    took and what it cost, where its start is known (`started`, local) and its CLI counts."""
    steps, source = cli_steps(cli, ext)
    steps = mark_briefs(tid, steps)
    if not steps: steps, source = screen_steps(screen), 'screen'
    rec = {'sid': sid, 'cli': cli, 'ext': ext, 'source': source, 'steps': _bound(steps)}
    if (secs := took(steps, _when(started), datetime.now().strftime('%Y-%m-%d %H:%M:%S'))) is not None: rec['took'] = secs
    if started and (use := cli_usage(cli, ext, _when(started))): rec['usage'] = use
    try: _saved_path(tid, sid).write_text(json.dumps(rec), encoding='utf-8')
    except OSError as e: logger.warning(f'session record for task {tid} not kept: {e}')
    # ...and on the task's AI use: this run's model, tokens and time (aiusage.session), once per session however often it is saved
    from . import aiusage
    aiusage.session(store, tid, sid, cli, _when(started), rec, run_model(cli, ext))
    return rec


def _bound(steps: list) -> list:
    if len(steps) <= MAX_STEPS: return steps
    keep = MAX_STEPS // 4
    return steps[:keep] + [{'k': 'gap', 'text': f'{len(steps) - MAX_STEPS} steps in the middle are not kept'}] + steps[-(MAX_STEPS - keep):]


def summarise(steps: list) -> dict:
    """What the steps add up to: the files it wrote, its last plan, how much it thought, did and said."""
    files = list(dict.fromkeys(s['file'] for s in steps if s.get('file')))
    plan = next((s['items'] for s in reversed(steps) if s['k'] == 'plan'), [])
    n = lambda k: sum(s['k'] == k for s in steps)
    return {'files': files, 'plan': plan, 'counts': {'thought': n('thought'), 'tool': n('tool'), 'said': n('said'), 'you': n('you')}}


_REPORT = re.compile(r'^(Determination|Actions|Summary):[ \t]*', re.M)


def parse_report(body: str) -> dict:
    """An AGENT REPORT comment, back into its parts: decided / changed / summary, and the session's LAST MESSAGE.
    A general chat's note is its last answer and nothing else, so it is all `last`."""
    rep, _, last = re.sub(r'^(AGENT REPORT|HANDOVER NOTE)\n?', '', str(body or '')).strip().partition('\n\nLAST MESSAGE\n')
    parts = _REPORT.split(rep)
    if len(parts) < 3: return {'last': (last or rep).strip()}
    f = dict(zip(parts[1::2], (x.strip() for x in parts[2::2])))
    return {'decided': f.get('Determination', ''), 'changed': f.get('Actions', ''), 'summary': f.get('Summary', ''), 'last': last.strip()}


def _when(s) -> str: return str(s or '').replace('T', ' ')[:19]


def _local(at) -> str:
    """A step's time as the store writes one (local, 'YYYY-MM-DD HH:MM:SS'): a CLI log stamps UTC ('...Z')."""
    s = str(at or '')
    if not re.search(r'(Z|[+-]\d\d:?\d\d)$', s): return _when(s)
    try: return datetime.fromisoformat(s.replace('Z', '+00:00')).astimezone().strftime('%Y-%m-%d %H:%M:%S')
    except ValueError: return _when(s)


def _keeps_last(s: dict, rep: dict) -> bool:
    """A second write-up of a session nothing has happened in since the first is a RE-WRAP - the same transcript read again
    with no agent left to speak - so it may not replace the agent's last message: an upstream ending filed its own sentence
    there, and the card swapped the agent's account of its merge for "was merged on GitHub" (2026-10-12)."""
    prev = s.get('report') or {}
    if not prev.get('last') or prev.get('last') == rep.get('last'): return False
    times = [_local(x['at']) for x in s['steps'] if x.get('at')]
    return bool(times) and max(times) <= _when(prev.get('at'))


def _nearest(sessions: list, at: str):
    """Which session a note belongs to: the first that ended at or after it (a report is written, then the pty closes),
    else the last one before it (a session wrapped up from its filed transcript, after the pane had gone)."""
    at = _when(at)
    return next((s for s in sessions if s['at'] >= at[:16]), None) or (sessions[-1] if sessions else None)


def held(store, tid: int) -> list:
    """TASKUARY'S OWN RECORD of every outward step it held on this task (shellgate, browsergate, agentdesktop): what the step was, and
    whether it is still held, ran on the owner's yes, or was turned down - with when it was answered. What the agent SAID about a merge
    or a push is its words; this is what happened (the owner, 2026-11-02: "saying it was merged but it was not", ten times over)."""
    from .proposals import HELD_ACTS
    out = []
    for r in store._rows("SELECT Status, DraftText, CreatedAt, DecidedAt FROM review WHERE TaskId=? AND Kind='action' ORDER BY ReviewId", (int(tid),)):
        try: p = json.loads(r.get('DraftText') or '{}') or {}
        except (TypeError, ValueError): continue
        if p.get('action') not in HELD_ACTS: continue
        st = r.get('Status')
        state = 'held' if st in ('pending', 'held') else 'done' if st in ('approved', 'edited') else 'declined'
        out.append({'what': p.get('what') or _cut(p.get('command'), 120) or 'a step', 'state': state, 'at': _when(r.get('CreatedAt')),
                    'answered': _when(r.get('DecidedAt')) if state != 'held' else ''})
    return out


def _supersede(s: dict, answered: str) -> None:
    """ONE ACCOUNT, THE LATEST: what the session said before the owner answered a held step is a turn their answer moved past - "it is
    held, waiting for you" beside "merged after your approval". Those lines stay in the record, marked `stale`, and are not its last words;
    and its LAST MESSAGE (the wrap's own turn text, which can carry the held turn along) drops the paragraphs that only repeat them."""
    old = []
    for x in s['steps']:
        if x['k'] == 'said' and x.get('at') and _local(x['at']) < answered: x['stale'] = True; old.append(_flat(x['text']))
    rep = s.get('report') or {}
    if old and rep.get('last'):
        rep['last'] = '\n\n'.join(p for p in re.split(r'\n\s*\n', rep['last']) if not (_flat(p) and any(_flat(p) in o for o in old))).strip()


# A DRAWN VIEW IS KEPT WITH THE TASK (2026-11-10): the chat drew a view from its session's trace alone, which is the CLI's own log - cleaned up
# or replaced, the view was gone. Each is kept as `show` checked it (session_artifacts.view); one no trace still holds is put back as the
# step that drew it, in the session it was drawn in, at its time - the same renderer reads it (chatStream.viewOf). The trace wins: a view
# it still carries, in any session, is not drawn twice. A view after every session's end belongs to a turn still at work, which draws its own.
def with_views(sessions: list, arts: list) -> list:
    from .viewspec import MARK
    views = sorted((a for a in arts or [] if a.get('Kind') == session_artifacts.VIEW), key=lambda a: (str(a.get('CreatedAt') or ''), a['ArtifactId']))
    if not views: return sessions
    hay = json.dumps(sessions, default=str)
    for a in views:
        p = session_artifacts.confined(a.get('Path'))
        try: spec = p.read_text(encoding='utf-8').strip() if p else ''
        except OSError: spec = ''
        once = json.dumps(spec)[1:-1]
        if not spec or once in hay or json.dumps(once)[1:-1] in hay: continue
        at = _when(a.get('CreatedAt'))
        s = next((s for s in sessions if s.get('live') or _when(s.get('at')) >= at), None)
        if not s: continue
        said, vid = f"Shown in the owner's chat. {MARK}{spec}", f"view{a['ArtifactId']}"
        if s.get('updates') is not None:
            ups = s['updates']; i = next((i for i, u in enumerate(ups) if _local(u.get('_at')) > at), len(ups))
            ups.insert(i, {'sessionUpdate': 'tool_call', 'toolCallId': vid, 'title': 'show', 'status': 'completed', 'rawOutput': said, '_at': at})
        else:
            st = s.setdefault('steps', []); i = next((i for i, x in enumerate(st) if x.get('at') and _local(x['at']) > at), len(st))
            st.insert(i, {'k': 'tool', 'id': vid, 'name': 'show', 'text': '', 'output': said, 'at': at})
    return sessions


def views_onto(turns: list, arts: list) -> list:
    """...AND A CONVERSATION'S TURNS THE SAME WAY (recorded on the real CLI, 2026-11-15): Codex calls `show` from inside its own `exec` tool, so
    its turn's step held the call's title and no answer - "Your bar chart is ready" over no chart, and the step opened to `show {"title": ...}`
    as JSON. Each view the task kept goes on the `show` step of the turn it was drawn in, as the server's answer (viewspec.shown): the chat
    draws the checked spec, from whichever CLI it came. The last steps of a turn take its views - a refused first try stays a step."""
    from .viewspec import MARK
    from .conversation import ep
    views = sorted((a for a in arts or [] if a.get('Kind') == session_artifacts.VIEW), key=lambda a: (str(a.get('CreatedAt') or ''), a['ArtifactId']))
    used = set()
    for t in (x for x in turns if x.get('kind') == 'turn' and x.get('started')):
        mine = [a for a in views if a['ArtifactId'] not in used and t['started'] - 1 <= ep(a.get('CreatedAt')) <= (t.get('ended') or float('inf')) + 1]
        shows = [x for x in t.get('steps') or [] if x.get('k') == 'tool' and re.fullmatch(r'(mcp__taskuary__)?show', str(x.get('name') or ''))
                 and MARK not in str(x.get('output') or '')]
        for x, a in zip(reversed(shows), reversed(mine)):
            p = session_artifacts.confined(a.get('Path'))
            try: spec = p.read_text(encoding='utf-8').strip() if p else ''
            except OSError: spec = ''
            if spec: x['output'] = f"Shown in the owner's chat. {MARK}{spec}"; used.add(a['ArtifactId'])
    return turns


def record(store, tid: int) -> dict:
    """Every session this task has had, oldest first, each in the one shape the Agent work card draws:
    who ran it, its result, what it decided and changed, its plan, the files it wrote, and every step."""
    from . import general
    rows = store._rows('SELECT * FROM transcript WHERE TaskId=? ORDER BY TranscriptId', (int(tid),))
    sessions = []
    for r in rows:
        saved = _saved_path(tid, r.get('Sid') or '')
        rec = json.loads(saved.read_text(encoding='utf-8')) if saved.is_file() else None
        if not rec:
            steps, source = cli_steps(r.get('Brain'), r.get('ExtId'))
            steps = mark_briefs(tid, steps)
            rec = {'steps': _bound(steps), 'source': source} if steps else {'steps': screen_steps(r.get('Text')), 'source': 'screen'}
        sessions.append({'sid': r.get('Sid'), 'by': r.get('Agent') or 'agent', 'cli': r.get('Brain') or '', 'cwd': r.get('Cwd') or '',
                         'at': _when(r.get('CreatedAt')), 'source': rec.get('source') or '', 'steps': mark_briefs(tid, rec.get('steps') or []),
                         **{k: rec[k] for k in ('took', 'usage') if rec.get(k) is not None}})
    # A RESUMED CONVERSATION IS ONE LOG (the stress round, 2026-11-10): `claude --resume` writes on into the file the session before it wrote,
    # and each session read the whole of it - every earlier turn drawn again under the next. Each keeps the turns up to its own end; a step
    # with no time, the newest
    shared = {}
    for x, r in zip(sessions, rows):
        if r.get('ExtId'): shared.setdefault((x['cli'], r['ExtId']), []).append(x)
    for group in (g for g in shared.values() if len(g) > 1):
        prev = ''
        for i, x in enumerate(sorted(group, key=lambda x: x['at'])):
            last = i == len(group) - 1
            x['steps'] = [st for st in x['steps'] if (last if not st.get('at') else prev < _local(st['at']) and (last or _local(st['at']) <= x['at']))]
            prev = x['at']
    chat = general.chat_rows(store, tid)
    if chat and any(c.get('ActorType') == general.ASSISTANT_TYPE for c in chat):
        turns = []
        for a in store._rows("SELECT Detail FROM audit WHERE EntityType='task' AND EntityId=? AND Action='assistant_reply' ORDER BY Id", (int(tid),)):
            try: turns.append(json.loads(a.get('Detail') or '{}'))
            except ValueError: continue
        ran = turns[-1] if turns else {}
        # the conversation's time is its turns' own, summed: the gaps between them are the owner's
        spent = sum(int(x['took']) for x in turns if isinstance(x.get('took'), (int, float)))
        sessions.append({'sid': 'general', 'by': 'assistant', 'cli': ' · '.join(x for x in (ran.get('provider'), ran.get('model')) if x) or 'assistant', 'cwd': '',
                         'at': _when(chat[-1].get('CreatedAt')), 'source': 'conversation', 'steps': general_steps(store, tid),
                         **({'took': spent} if spent else {})})
    sessions.sort(key=lambda s: s['at'])
    for c in store.list_comments(tid, internal=True):
        if str(c.get('Body') or '').startswith(REPORTS) and (s := _nearest(sessions, c.get('CreatedAt'))):
            rep = parse_report(c['Body'])
            if _keeps_last(s, rep): rep['last'] = s['report']['last']
            s['report'] = rep | {'by': c.get('Actor') or '', 'at': _when(c.get('CreatedAt'))}
    arts = store.list_task_artifacts(tid)
    with_views(sessions, arts)
    for a in sorted((a for a in arts if a.get('Kind') == 'agent_result'), key=lambda a: str(a.get('CreatedAt') or '')):
        p = session_artifacts.confined(a.get('Path'))
        if p and (s := _nearest(sessions, a.get('CreatedAt'))):
            s['answer'], s['answer_at'] = re.sub(r'^# .*\n+', '', p.read_text(encoding='utf-8'), count=1).strip(), _when(a.get('CreatedAt'))
    hs = held(store, tid)
    answered = max((h['answered'] for h in hs if h['answered']), default='')
    # what the floor refused a stranger's session (floor.py): the agent carries on, so the worker state never shows it -
    # without this the owner saw a refusal only if the pane was open when it happened
    refused = {}
    for e in store.worker_events(int(tid)):
        if e['Kind'] == 'floor_denied': refused.setdefault(str(e['Sid']), []).append({'text': e['Text'] or '', 'at': _when(e['CreatedAt'])})
    ext = {r.get('Sid'): r.get('ExtId') for r in rows}     # a headless run's events carry the CLI's id (hooks.run_sid)
    for s in sessions:
        if (got := refused.get(str(s['sid'])) or refused.get(str(ext.get(s['sid']) or ''))): s['refused'] = got
        if answered: _supersede(s, answered)
        rep = s.get('report') or {}
        said = next((x['text'] for x in reversed(s['steps']) if x['k'] == 'said' and not x.get('stale')), '')
        answer, answer_at = s.get('answer') or '', s.pop('answer_at', '')
        if answered and answer_at < answered: answer = ''         # saved before the owner answered: the held turn's, moved past
        # THE RESULT IS ONE THING, the fullest account the session left, shown once: the answer it saved, else its last
        # message, else the last thing its own log has it saying - the agent's words beat a second model's 55-word summary,
        # which stays in the full record as the summary it is
        s['result'] = answer or rep.get('last') or said or rep.get('summary') or ''
        s.update(summarise(s['steps']))
    # ...and what ended it upstream (a merge, a close), as a status line ADDED to the record, never in place of it; and every step
    # Taskuary held, as Taskuary recorded it - the page says a held merge is held until Taskuary ran it, whatever the agent wrote
    from .channels import ended_line
    return {'sessions': sessions[::-1], 'ended': ended_line(store, tid), 'held': hs}
