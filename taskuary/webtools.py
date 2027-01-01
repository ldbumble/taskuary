"""THE WEB AND THE BROWSER AS TASKUARY'S OWN TOOLS, on every road (agenttools): a page read as text (`fetch`), the model's own search or a search card or a
results page (`search`), and the `browser` tool's acts (`browse`), each answered in the one shape (agenttools.answer). The one schema every provider
takes (`portable`) is made here too."""
import re, shlex
from loguru import logger
from .agenttools import DONE, NOT_DONE, answer, no_tool, refusal, steps_of, within

CAP = 12_000                  # one tool answer, as the model reads it

WAIT = 45.0                    # one browser act

SEARCHERS = ('brave_search', 'tavily', 'exa', 'serpapi', 'serper')

def _cut(s, n=CAP) -> str: s = str(s or ''); return s if len(s) <= n else s[:n] + f'\n... (cut at {n:,} of {len(s):,} characters - the rest is not shown)'

# A LONG PAGE OR FILE IS READ PART BY PART (the browser-read round, 2026-11-18): cut with "look again for the rest", and no reading tool took a
# place to start, so looking again gave the same first part (and the turn served it as already read) - a payroll table's last runs were never
# reached. The reading tools take `from` (FROM), and the cut says where the next part starts.
def _part(s, a: dict) -> str:
    "One part of a reading tool's answer: CAP characters from the call's `from`, and where the cut is, where the next part starts."
    # ...COUNTED FROM 1, AS THE CUT SAYS ITS CHARACTERS (the Codex walk, 2026-12-06: `from: 1` read as "the start" lost the page's first letter -
    # "AGE https://...")
    s = str(s or '')
    try: at = max(1, int(a.get('from') or 1)) - 1
    except (TypeError, ValueError): at = 0
    part = s[at:at + CAP]
    if at + CAP >= len(s): return part if part or not at else f'(nothing past character {at:,} - it has {len(s):,})'
    return part + f'\n... (characters {at + 1:,}-{at + CAP:,} of {len(s):,}; call it again with from={at + CAP + 1} for the rest)'

def _act(store, tid, sid, args: list) -> str:
    "One agent-browser command in this task's browser - held for the owner first where it can't be undone (gate.judge, as a CLI's is)."
    from . import browsergate as bg, gate
    if (held := gate.judge(store, tid, sid, shlex.join([bg.EXE, *args]))): return held
    cmd = shlex.join([bg.EXE, *args])
    rc, said = bg.run_act(sid, args, WAIT, 'api')
    # ...what it did, in his words, and what the site did - the one road a CLI's command takes after it ran (browsergate.after)
    if rc != 0: raise ValueError('\n'.join(x for x in (said.strip()[-400:] or f'agent-browser {args[0]} failed', bg.did(sid, cmd, rc=rc)) if x))
    out = '\n'.join(x for x in (said.strip() or 'Done.', bg.after(store, tid, sid, cmd)) if x)
    if bg.failed(out): raise ValueError(out)          # ...one that did not do what it was asked is a failed call, as on a CLI's road (gate.main)
    return out

# ── THE BROWSER AS ONE TOOL OF TASKUARY'S, ON EVERY ROAD (the owner, 2026-11-29, after walk 27) ─────────────────────────────────────────
# A CLI drove agent-browser from its shell: PowerShell ate a bare @e10, agent-browser answered `fill "12-3456789"` with "Done", and a form went
# without three of its fields while the agent said it had sent them. agenttools' `browser` runs the acts this road already runs for an API
# card (run_tool, _act - each judged by the one gate before it runs, browsergate.check), its controls and words given as data, and answers
# in the one shape (agenttools.answer): what the page holds after each act - every field read back, the page after a press - as done, what did
# not take as not done, and the way on
def _tried(go) -> tuple:
    "(what the act answered, '') - or ('', why it did not run): refused, held for his press, or failed."
    from .gate import HELD_SAID, NOT_RUN_SAID
    try: out = go()
    # ...and a driver that did not answer in time (browsergate.LATE) is a failure said as one, never a raw error out of the one shape
    except (ValueError, RuntimeError, OSError) as e: return '', str(e).strip()
    return ('', out) if str(out).startswith((HELD_SAID, NOT_RUN_SAID)) else (str(out), '')

def _not_done(why: str) -> tuple:
    "(not done, next) for an act that did not run - his press next where it is held for him, else the way past its refusal."
    from .gate import HELD_SAID
    from .browsergate import DID, did_of
    held = why.startswith(HELD_SAID)
    said, step = steps_of(why)                       # ...a refusal that names its own way on keeps it
    if step: return said.removeprefix(NOT_DONE).strip(), step
    # ...WHAT IT TRIED AND WHY IT DID NOT TAKE (a site that never answers, 2026-11-29: "Not done: Tried to open 127.0.0.1", and no reason): the
    # driver's own words beside its DID line, never dropped for it
    because = ' '.join(x.strip().lstrip('✗').strip() for x in why.splitlines() if x.strip() and not x.startswith((DID, '✓')))
    return (' - '.join(x for x in (did_of(why), because) if x) or why) if not held else why, ('his press runs it' if held
                                                       else 'read the page (act read) to see what it holds now, then act on a control it shows')

def browse(store, tid: int, a: dict, sid: str = None) -> str:
    "One `browser` call (agenttools): its act run on this task's browser session, answered as done / not done / next."
    from . import browserview, workerstate as ws
    if browserview.disabled(store.get_task(tid)): raise ValueError(browserview.OFF_MESSAGE)
    sid = str(sid or getattr(ws._live(int(tid)), 'sid', None) or '')
    if not sid: raise ValueError('no turn of this task is running, so it has no browser - nothing was done')
    act, up = str(a.get('act') or '').strip().lower(), browserview.state(sid, fresh=True).get('open')
    # ...A NEW TAB WITH NO BROWSER UP IS ITS FIRST PAGE (walk 29, A: `open` with tab: true, the natural first call, was refused "no page open ...
    # open the address first" on four tasks)
    if act == 'open' and a.get('tab') and not up: a = {k: v for k, v in a.items() if k != 'tab'}
    # ...AND A BROWSER THAT CLOSED UNDER ITS TASK (a restart, a session begun again) IS OPENED AGAIN ON THE PAGE IT WAS LAST ON, before any act
    # needs a page (locked rule 7; the HIPAA AI eval round: after a restart its press ran, the agent was woken and its read answered "no page
    # open", its last call a failure): the look is that page; an act on a control is not done - its refs were the old page's - the page given
    if not up and act not in ('open', 'signup') and (was := browserview.last_page(tid)):
        back = browse(store, tid, {'act': 'open', 'url': was}, sid)
        if not back.startswith(DONE): return back
        if act == 'read': return answer(done="Its browser had closed, so Taskuary opened it again on the page it was last on. " + back.removeprefix(DONE).removeprefix('Opened it. '))
        if act == 'screenshot': return browse(store, tid, a, sid)
        return answer(not_done=f"this task's browser had closed, so Taskuary opened it again on the page it was last on - the {act} was not done: "
                               f"its controls have new refs there", next=f'{act} again with a ref from the page below', done=back.removeprefix(DONE))
    if act not in LOOKS: return _acted(store, tid, sid, act, a)
    import threading
    from . import browsergate as bg
    secs, gone = PAGE_WAIT + (0 if up else LAUNCH), threading.Event()
    # ...and one answered late does no more: its next driver call is refused (browsergate.GONE), never a command into the act after it
    if (got := within(lambda: bg.abandoned(gone, lambda: _acted(store, tid, sid, act, a)), secs)) is not None: return got
    gone.set(); return _late(sid, act, secs)

# A LOOK AT THE PAGE THAT DOES NOT ANSWER NEVER HOLDS THE TURN (another owner's machine, 2026-11-29: "1 step - opened youtube.com", then nothing
# for five minutes until he pressed Stop). Each driver call has its own bound, but an open is a chain of them - the launch, the open, the
# page's settle, its read, each first stopping a load left stuck over DevTools - and on a browser that answers nothing they add up to
# minutes. An act that only looks (LOOKS) answers within PAGE_WAIT once its browser is up, LAUNCH more while it starts: past that, what the
# page holds is read over DevTools and said with "still loading" as the fact it is; a browser that answers nothing even there is closed - its
# driver and its Chrome - and the act is not done, with why and the way on. Never a press: one cut short would run on behind the answer
# that said it did not
LOOKS = ('open', 'read', 'screenshot')

PAGE_WAIT = 30.0

LAUNCH = __import__('taskuary.browserview', fromlist=['LAUNCH_WAIT']).LAUNCH_WAIT * 1.6      # Chrome's start, then the helper's attach (ATTACH)

PEEK = 6.0                     # the look over DevTools at what arrived, and the stop of its load, each

def _late(sid: str, act: str, secs: float) -> str:
    "The answer of a look that had none within `secs`: what has arrived, still loading - or not done, the browser closed."
    import threading
    from . import browserview as bv
    within(lambda: bv.unstick(sid, every=True), PEEK)
    got = within(lambda: bv.page_now(sid), PEEK) or {}
    logger.info(f'browser {sid}: a {act} had no answer in {secs:.0f}s - ' + ('what had arrived was read' if got else 'the browser was closed'))
    if got:
        return answer(done=f"{'Opened it' if act == 'open' else 'Looked at it'}, but the page was still loading after {secs:.0f} s, so Taskuary "
                           f"stopped its load - this is what had arrived:\nPAGE {got['url']}\n{_part(got['text'] or '(no words on it yet)', {})}",
                      next='go on with what is there, or read it again in a moment for more')
    threading.Thread(target=bv.close, args=(sid,), daemon=True, name='browser-close').start()
    return answer(not_done=f'the browser did not answer for {secs:.0f} s - not even to say which page it is on - so Taskuary closed it',
                  next='open the address again (a fresh browser starts), or get what you need another way')

def _acted(store, tid: int, sid: str, act: str, a: dict) -> str:
    from . import browsergate as bg
    page = lambda: _tried(lambda: _look(sid, {}))[0]
    # ...A CONNECTED SERVICE'S SITE SAYS SO AS IT OPENS (browsergate._connected): the tool that posts there and what it carries, before the choice
    on = ''
    if act == 'open' and store:
        fact = bg._connected(store, a.get('url')) or bg.connected_tools(store, tid, a.get('url'))
        if fact: on = fact + '\n'
    if act in ('open', 'read', 'signup', 'screenshot') and not (act == 'open' and a.get('tab')):
        out, why = _tried(lambda: _browser(store, tid, sid, f"browser_{'look' if act == 'read' else act}", a))
        if why: return answer(not_done=_not_done(why)[0], next=_not_done(why)[1])
        return answer(done={'open': f'Opened it. {on}The page now:\n', 'read': '', 'signup': '', 'screenshot': ''}[act] + out)
    if act == 'open':
        out, why = _tried(lambda: _browser(store, tid, sid, 'browser_tab', a))
        return answer(not_done=_not_done(why)[0], next=_not_done(why)[1]) if why else answer(done=f'{bg.did_of(out) or "Opened a new tab"}. {on}The page now:\n{page()}')
    if act == 'fill':
        fs = [f for f in a.get('fields') or [] if isinstance(f, dict)]
        if not fs: raise ValueError('`fields` holds no {ref, text} - nothing was typed')
        took, missed = [], []
        for f in fs:
            out, why = _tried(lambda: _browser(store, tid, sid, 'browser_fill', {'ref': f.get('ref'), 'text': f.get('text')}))
            (missed if why else took).append(f"{f.get('ref')}: {_not_done(why)[0] if why else bg.did_of(out) or 'typed'}")
        if missed: return answer(done='; '.join(took), not_done='; '.join(missed), next='fill those again, or read the page to see what it holds')
        return answer(done='; '.join(took), **_unsent(page(), _sends(sid)))
    if act in ('click', 'press', 'upload', 'select'):
        # ...a click set up for his press (`wait`) is held as its card by the gate, whatever it is (browsergate.WAITS)
        held = (str(sid), str(a.get('ref') or '').lstrip('@')) if act == 'click' and a.get('wait') is True else None
        if held: bg.WAITS.add(held)
        try: out, why = _tried(lambda: _browser(store, tid, sid, f'browser_{act}', a))
        finally: bg.WAITS.discard(held)
        if why: return answer(not_done=_not_done(why)[0], next=_not_done(why)[1])
        now = page()
        if act == 'upload': return answer(done=f'File selected. {bg.UPLOAD_CHECK} The page now:\n{now}')
        return answer(done=f'{bg.did_of(out) or "Done"}. The page now:\n{now}', **(_unsent(now, _sends(sid)) if act == 'select' else {}))
    raise ValueError(f"act {act!r} is not one of open, read, fill, select, click, press, upload, signup, screenshot - nothing was done")

# A FORM FILLED IS NOT A FORM SENT (walk 36: "let me review it before you submit" - the agent filled the form, then asked him in words to press
# Submit on the page, and no card stood for it): what a fill leaves undone is said with its answer - the form's own button, by the page's
# structure, and the way on the tool has for it (a click with `wait` is his press)
_FORM = re.compile(r'^(\s*)- form\b')

_BUTTON = re.compile(r'^\s*- button "([^"]*)"(?:.*\bref=(e\d+))?')

def _unsent(page: str, sends=()) -> dict:
    """{not_done, next} naming the button of a form on `page` that nothing has pressed - {} where the page holds no form with one. `sends`: the
    names of the buttons that send a form, as its page says (_sends) - its first button where it cannot be read (walk 37: "Add photo" was named
    where "Post" sends the form)."""
    lines, at, got = str(page or '').splitlines(), None, []
    for l in lines:
        if (m := _FORM.match(l)): at = len(m.group(1)); continue
        if at is not None and l.strip() and len(l) - len(l.lstrip()) <= at: at = None
        if at is not None and (b := _BUTTON.match(l)): got.append(b)
    if not (b := next((b for b in got if ' '.join(b.group(1).split()) in sends), got[0] if got else None)): return {}
    ref = f' (ref {b.group(2)})' if b.group(2) else ''
    return {'not_done': f'the form is not sent - its "{b.group(1)}" button{ref} is not pressed',
            'next': (f'With `wait`, browser(act="click", ref="{b.group(2)}", wait=true) holds the click for approval.'
                     if b.group(2) else 'The page has no current reference for that button.')}

# ...the button a form is sent by is the page's own fact (HTML's default button: its first that submits), never the first one drawn
_SENDS = ("[...document.forms].map((f) => f.querySelector('button:not([type]), button[type=submit], input[type=submit], input[type=image]'))"
          ".filter(Boolean).map((b) => (b.innerText || b.value || b.getAttribute('aria-label') || '').trim())")

def _sends(sid) -> set:
    "The names of the buttons that send the forms on session `sid`'s page - empty where it cannot be read."
    from .signin import connect
    try:
        c = connect(sid)
        try: return {' '.join(str(x).split()) for x in c.js(_SENDS) or []}
        finally: c.close()
    except Exception: return set()

# A WEBSITE JOB IS DONE ONCE BEFORE IT IS KEPT (the owner, 2026-12-23: a clock-out routine was proposed twice, and saved, by an agent that had never
# opened the site - "first check if it actually works, and then you make it into a routine"). Read off this task's browser, never off the words:
# '' where it stands on a site past its sign-in, else what is missing and the way on. A routine that already works a website is changed freely
def untried(tid) -> str:
    from . import agenttools, signin
    def past(c):
        f = c.fields('') or {}
        return bool(f.get('top') and str(f.get('href') or '').startswith('http') and not signin.login_step(f))
    if (sid := agenttools._browser_sid(tid)) and signin.looking(sid, past): return ''
    return agenttools.refusal("this task's browser is not on the site past its sign-in, so the job was never tried - nothing was saved",
                              "do it once with the browser tool, up to any step that needs the owner's press, then call this again with the page open")


def _look(sid, a: dict) -> str:
    """The page the browser is on, as every act answers it: its address, its words and its controls with their refs, from `from` on (_part
    bounds it). WALK 28, B2: after Submit the controls alone came back, and the agent said the portal gave no reference - the page said it"""
    from . import browsergate as bg
    rc, snap = bg._run(sid, ['snapshot', '-c'], 30, 'look')
    if rc != 0: raise ValueError(snap.strip()[-300:] or 'the page could not be read')
    return _part(f'PAGE {bg.address(sid)}\n{snap.strip()}', a)

def _url(u) -> str:
    u = str(u or '').strip()
    if not u: raise ValueError('no address given')
    # ...A FILE OF THIS COMPUTER IS SHOWN, NOT BROWSED (walk 28, S1: a website the agent built was refused as "only http(s) addresses", and the
    # agent told the owner what the tool could not do): its way on is the tool that draws a file for him
    if re.match(r'^(file:|[a-z]:[\\/]|[\\/]|~[\\/])', u, re.I):
        raise ValueError(refusal(f'{u[:120]} is a file on this computer, not a web address - nothing was opened', 'show draws it for the owner: its path in `files`'))
    if re.match(r'^[a-z][a-z0-9+.-]*:', u, re.I) and not re.match(r'^https?://', u, re.I): raise ValueError('only web addresses (http or https) open here')
    return u if re.match(r'^https?://', u, re.I) else 'https://' + u

# A FUNCTION SCHEMA EVERY PROVIDER TAKES, made in one place (portable) for every tool a turn is offered (tools_for). Gemini behind the gateway turned
# the whole call down with a 400 when one tool's schema went past what it reads (the gateway walk, 2026-11-19): `propose_email`'s top-level
# `anyOf` of `required` lists ("parameters schema should be of type OBJECT"), and an `items` object that required fields it never declared
# ("required properties are specified but schema properties are empty"). The server checks every call's arguments itself (agenttools), so a
# schema here says only what the model needs to fill: keys a gateway's Gemini refuses go, a constraint-only combinator goes, `required`
# names only declared properties.
_DROP = ('$schema', 'additionalProperties', 'default', 'examples', 'title')

_ANY = ('anyOf', 'oneOf', 'allOf')

def _typed(x) -> bool: return isinstance(x, dict) and bool({'type', 'properties', 'items', 'enum'} & set(x))

def portable(x):
    "A schema any provider takes - never a PROPERTY of a dropped key's name: a tool's `title` field is its own (a gateway refused one taken, 2026-11-09)."
    if isinstance(x, list): return [portable(v) for v in x]
    if not isinstance(x, dict): return x
    out = {k: ({p: portable(s) for p, s in v.items()} if k in ('properties', '$defs', 'definitions') and isinstance(v, dict) else portable(v))
           for k, v in x.items() if k not in _DROP and not (k in _ANY and not (isinstance(v, list) and v and all(map(_typed, v))))}
    if 'required' in out:
        need = [n for n in out['required'] or [] if n in (out.get('properties') or {})]
        if need: out['required'] = need
        else: out.pop('required')
    return out

# A CONTROL IS ITS @REF, HOWEVER IT WAS GIVEN (walk 31, C: "let me review it before you submit" - the agent clicked Submit with `wait` as `e7`, and
# the gate names a control and holds a waiting click only by an @ref, so the click ran and every box read "a box"): the page lists `ref=e7`, so
# a bare e7 is the natural spelling, and it reaches agent-browser and the gate as the @e7 they read
def ref(x) -> str: return f"@{x}" if (x := str(x or '').strip().lstrip('@')) else ''

def _browser(store, tid: int, sid: str, name: str, a: dict) -> str:
    from . import browsergate as bg
    if name not in ('browser_open', 'browser_tab') or not str(a.get('browser_reason') or '').strip():
        return _browser_action(store, tid, sid, name, a)
    token = bg.UI_EXCEPTION.set((tid, sid, _url(a.get('url'))))
    try: return _browser_action(store, tid, sid, name, a)
    finally: bg.UI_EXCEPTION.reset(token)


def _browser_action(store, tid: int, sid: str, name: str, a: dict) -> str:
    "One act of this task's browser, by its old function's name (browser_open ... browser_screenshot) - the `browser` tool's road (browse)."
    from . import browserview as bv, browsergate as bg
    if name in ('browser_open', 'browser_tab'):
        from urllib.parse import urlsplit
        u = _url(a.get('url'))
        p = urlsplit(u)
        if store and (fact := bg.login_route(store, tid, u, str(a.get('browser_reason') or ''))): raise ValueError(fact)
        if bg.internal_page(u):
            step = ('Use owner_memory with changes=10 for LEARNED.md > What changed.'
                    if p.path.rstrip('/') == '/api/learned/changes' else 'Use the task tools for Taskuary data.')
            raise ValueError(refusal("The agent browser cannot open Taskuary or its browser controls.", step))
    if not bv.installed():
        # NO BROWSER ON THIS COMPUTER YET: Taskuary fetches its own and the call waits for it, each step said in the turn (browserruntime)
        why = bv.set_up() if bv.can_set_up() else 'the browser is not installed'
        # ...and NO STOP (design round 2, 2026-11-18): told to say it "and that asking again tries again", an API agent ended each turn on the
        # failure and the same either/or - the owner had answered it twenty minutes before. A missing tool is the best version, its gap named
        if why: raise ValueError(f'the browser could not be set up on this computer ({why}) - nothing was done in it')
    # ...AND A LOOK OR A CLICK WITH NO PAGE OPEN SAYS SO: a DevTools connect error came back for a look, and for a click "Taskuary held this
    # for the owner ... Run `agent-browser get url`" - nothing was held, and an API agent has no such command (the browser-read round, 2026-11-18)
    if name != 'browser_open' and not bv.state(sid, fresh=True).get('open'):
        raise ValueError("this task's browser has no page open (none was opened yet, or it closed) - nothing was done; open the address first (act open)")
    if name == 'browser_open':
        started = not bv.state(sid, fresh=True).get('open')
        if started:
            from . import gate                                                  # a magic link is judged like a click (browsergate.carries)
            # ...AND AN ADDRESS THAT HANDS A SITE DATA STARTS ON THE SITE'S OWN PAGE (a video search as the first open, 2026-11-29: "could not read
            # which page your browser is on ... nothing was done" - its query is judged as a click is, and a browser not up has no page to judge
            # it on): the browser comes up there, and the address itself is opened by the gate's road below, judged on that page
            first = f'{p.scheme}://{p.netloc}/' if p.netloc and (bg.sends(u, ()) or bg.carries(u)) else u
            # A URL with a query can start Chrome on its origin before the full
            # navigation is judged. Check the destination before opening either.
            if first != u and (why := bg.barred(u)):
                raise ValueError(refusal(f'Nothing opened because {why}', 'Use a permitted site address.'))
            if first == u and (held := gate.check(store, tid, sid, shlex.join([bg.EXE, 'open', u]), run=True)): return gate.reason(held) or bg.HELD
            if not bv.start(sid, first): raise ValueError(f'the browser did not start: {bv.failed_why(sid)} - nothing was opened. Open it again to try once more')
        # ...AND A START THAT FOUND ITS BROWSER UP ALREADY WENT NOWHERE (the render, 2026-11-29: "opened" over the page it was on): it is opened there
        if not (started and bg._same_page(bg.address(sid), u)):
            # ...A PAGE THAT CAME BUT NEVER FINISHED (an image or a tracker on it still loading) is open all the same: agent-browser's
            # "Timed out ... waiting for load state" over a page whose text was there read as a failed open (the browser-read round,
            # 2026-11-18). On that address, the agent gets the page and the line; anywhere else, the failure
            try: _act(store, tid, sid, ['open', u])
            except ValueError as e:
                if not bg._same_page(bg.address(sid), u): raise
                return f'(It had not finished loading - {str(e).strip()} - this is what has arrived.)\n' + _look(sid, {})
        return _look(sid, {})
    if name == 'browser_look': return _look(sid, a)
    if name == 'browser_tab': return _act(store, tid, sid, ['tab', 'new', u])
    if name == 'browser_click': return _act(store, tid, sid, ['click', ref(a.get('ref'))])
    if name == 'browser_fill': return _act(store, tid, sid, ['fill', ref(a.get('ref')), str(a.get('text') or '')])
    if name == 'browser_press': return _act(store, tid, sid, ['press', str(a.get('key') or '')])
    if name == 'browser_select': return _act(store, tid, sid, ['select', ref(a.get('ref')), str(a.get('option') or '')])
    if name == 'browser_upload':
        from . import outputs
        from .agenttools import mail_file
        files = a.get('files') or []
        if isinstance(files, str): files = [files]
        if not files: raise ValueError('upload needs a file path or an attachment id from this task')
        paths = []
        for raw in files:
            if m := re.fullmatch(r'attachment\s*#?(\d+)', str(raw).strip(), re.I):
                path = mail_file(store, tid, m[1])[1]
            else:
                path = outputs.take(store, tid, raw)
                if not path: raise ValueError(outputs.not_taken(store, tid, raw))
            paths.append(str(path.resolve()))
        return _act(store, tid, sid, ['upload', ref(a.get('ref')), *paths])
    if name == 'browser_signup':
        from . import signin
        return signin.signup(store, tid, sid)[1]
    if name == 'browser_screenshot':
        import time
        from . import outputs
        d = outputs.folder(tid); d.mkdir(parents=True, exist_ok=True)
        p = d / f'page-{time.strftime("%H%M%S")}.png'
        rc, said = bg._run(sid, ['screenshot', str(p)], 30, 'shot')
        if rc != 0 or not p.is_file(): raise ValueError(said.strip()[-300:] or 'no picture was taken')
        return f'Saved {p}; show puts it in the chat.'
    raise ValueError(no_tool(name))

SEARCH_PAGE = 'https://html.duckduckgo.com/html/?q='   # a results page that reads as text with no script and no sign-in

def search(store, tid: int, q: str, brain, system, fetch) -> str:
    """The model's OWN web search (llm `search`, each provider's own); a connected search card where the card has none or refuses it; and
    with neither, a search engine's plain results page read as web_fetch reads any page - never a failure handed back and no browser
    opened (the owner, 2026-11-20: a HIPAA AI card's every search came back "could not search the web"). ONE ROAD for this loop's
    web_search and the tool server's (agenttools: an API card's agent on its harness CLI): `system(card)` runs a search card, `fetch(url)` a page."""
    # ...ON A HIPAA PROFILE THE GATEWAY'S OWN SEARCH OR NONE: a public search card or a results page would carry the query - his patients'
    # words - to a hosted service (suggest.hipaa). Only the task's HIPAA AI card searches; without one the answer says nothing was sent
    from . import harness, suggest
    held, why = suggest.hipaa(store), 'the HIPAA AI gateway offers no web search'
    if held and (harness._task_card(store, tid) or {}).get('Type') != 'hipaa_ai': brain, why = None, 'this task does not run on the HIPAA AI card'
    if callable(getattr(brain, 'search', None)):
        try: return _cut(brain.search(q))
        except Exception as e: why = f'the HIPAA AI gateway did not search ({str(e)[:120]})'; logger.info(f'webtools: task {tid} native search refused - {e}')
    if held: return HIPAA_NO_SEARCH.format(why=why)
    cards = [c for c in store.list_connectors() if c['Type'] in SEARCHERS and c['Active'] and c.get('HasSecret')]
    if cards: return system({'type': cards[0]['Type'], 'connector_id': cards[0]['ConnectorId'], 'query': q})
    from urllib.parse import quote
    return _results_only(fetch(SEARCH_PAGE + quote(q)))

# ...the one line a HIPAA profile's search answers with where its gateway searched nothing (search above)
HIPAA_NO_SEARCH = 'Not searched: this is a HIPAA profile and {why}, so the query went to no public search service; a web address is still read with web_fetch.'

def _results_only(page: str) -> str:
    """The results page as its results: the run of short menu lines over them - its sixty regions and time filters - goes, so what the agent
    reads is the results (a forced fallback, 2026-11-22: half of "copper price per pound today" was the region menu, and the cut fell on results).
    By the page's own shape: the first line long enough to be a result's title or summary starts what is kept, its PAGE line above it."""
    lines = str(page or '').split(chr(10))
    head = lines[:1] if lines and lines[0].startswith('PAGE ') else []
    body = lines[len(head):]
    at = next((i for i, l in enumerate(body) if len(l.strip()) > 40), 0)
    # ...with the title and address above that first summary: a result is its title, its address, then its summary
    for _ in range(2):
        prev = next((j for j in range(at - 1, -1, -1) if body[j].strip()), None)
        if prev is not None: at = prev
    return chr(10).join([*head, *body[at:]]).strip()


# THE VENDOR'S OWN API DOCS (the owner, 2026-12-30): what a connection's API can do is written on its vendor's site, and the agent read only the few paths
# Taskuary had typed. One page as its words and its links - the docs' own menu is how a reader finds the next - on the vendor's site alone: the
# request carries an address and nothing of the task, so a HIPAA profile reads it too.
DOC_LINKS, PAGE_LINKS = 5000, 1500           # the menu on the page asked for first; after that the page is what was wanted, its links under it
_A = re.compile(r'(?is)<a\b[^>]*?\bhref\s*=\s*(?:"([^"#]+)|\'([^\'#]+)|([^\s"\'#>]+))[^>]*>(.*?)</a>')      # ...unquoted too: a minified docs page
_site_of = lambda u: '.'.join((__import__('urllib.parse', fromlist=['x']).urlsplit(u).hostname or '').split('.')[-2:])
def api_docs(a: dict) -> str:
    "The docs page of connection type `system`'s API (`url`: another page of that site): the links on it, those with `query`'s words first, then its text."
    from html import unescape
    from urllib.parse import urljoin
    from . import apireads, attachtext, webguard
    from .channels import _clean
    t = str(a.get('system') or '').strip().lower()
    t = next((t[:-len(x)] for x in ('_read', '_write') if t.endswith(x)), t)
    row = apireads.table().get(t)
    if not row: raise ValueError(refusal(f'{t or "no system"} has no API docs kept here', f'find_tools names what Taskuary does with {t or "a system"}; its vendor\'s own docs are on the web - web_search where you have it, or the browser tool'))
    u = _url(a.get('url') or row['docs'])
    if _site_of(u) not in {_site_of(row['docs']), _site_of(str(row.get('base') or ''))}: raise ValueError(f"{u} is not on {row['title']}'s own docs site ({row['docs']})")
    lost = lambda why: ValueError(refusal(f"{u} was not read: {why}", f"open it with the browser tool, or web_search where you have it; {row['title']}'s docs start at {row['docs']}"))
    try: r = webguard.get(u, timeout=20, stream=True, headers={'User-Agent': 'Taskuary (reading API docs)'})
    except Exception as e: raise lost(f'the site did not answer ({type(e).__name__})') from None
    try:
        if r.status_code >= 300: raise lost(f'the site answered {r.status_code}')
        html = (r.raw.read(attachtext.READ_BYTES, decode_content=True) or b'').decode('utf-8', 'replace')
    finally: r.close()
    links, want = {}, [w for w in re.findall(r'[a-z0-9]+', str(a.get('query') or '').lower()) if len(w) > 2]
    for *hrefs, said in _A.findall(html):
        to, words = urljoin(u, unescape(''.join(hrefs))), ' '.join(unescape(re.sub(r'<[^>]+>', ' ', said)).split())
        if words and to != u and to.startswith('http') and _site_of(to) == _site_of(u): links.setdefault(to, words[:80])
    listed = sorted(links.items(), key=lambda l: -sum(w in f'{l[1]} {l[0]}'.lower() for w in want))
    menu = '\n'.join(f'- {w}: {to}' for to, w in listed)
    most = PAGE_LINKS if a.get('url') else DOC_LINKS
    if len(menu) > most: menu = menu[:menu.rfind('\n', 0, most)] + f'\n(... {len(listed):,} links in all - name what you look for in `query` to see those first)'
    # ...the page's own part of it where it says which that is: a docs site prints its whole menu on every page, and each read paid for it again
    own = max(re.findall(r'(?is)<(?:main|article)\b[^>]*>(.*?)</(?:main|article)>', html), key=len, default='')
    text = next((x for x in (_clean(own, every=False).strip() if own else '', _clean(html, every=False).strip()) if len(x) > 200), '')
    page, links_ = f'PAGE\n{text}' if text else 'This page draws itself with a script and holds no words to read: open it with the browser tool.', f'LINKS\n{menu}' if menu else ''
    return _part('\n\n'.join(x for x in (f"{row['title']} API docs - {u}", *((page, links_) if a.get('url') else (links_, page))) if x), a)


def fetch(store, a: dict) -> str:
    "A page or document as text, by the road a linked document takes (linkdocs): its own charset, a sheet as its rows, a Google or SharePoint file through its card."
    from . import linkdocs
    u = _url(a.get('url'))
    d = linkdocs.classify(u)
    if not d: raise ValueError(f'{u} is not a page or document that reads as text (a picture, a script) - open it in the browser to see it')
    got = linkdocs.read(store, d, auto=False, full=True)
    if 'note' in got: raise ValueError(f"{u} was not read: {got['note']}. If it needs a sign-in or a click, open it in the browser instead")
    head = ' - '.join(x for x in (f'PAGE {u}', str(got.get('title') or '').strip(), str(got.get('more') or '')) if x)
    return _part(head + chr(10) + str(got.get('text') or '').strip(), a)
