"""First run, as three plain questions on the assistant canvas: what AI do you have, where does your work come in (email, chat
or a task system - email is the usual one), any other connection - then what came in is read and sorted.

The owner, 2026-10-14: "Think about a idiot user who knows nothing about nothing and he should setup this app in 2 steps
... it should never drop the user". Setup was a checklist popup over four tabs; a first run that connected Codex and
Outlook still sorted nothing, because nothing made Codex the brain (setup trace, 2026-10-14). Here every choice is one
click on a card, each card does the WHOLE step - connect, test, switch on, make it the brain, start reading - and every
answer says what happened and what to press next. Nothing here waits without a limit.

The step is read from real state (setup.py's own readers), never stored: a step is done when the thing works. The cards
under each question are the Connections page's own (the owner, 2026-10-15: "Don't create new ui. keep the same as we have in
connections but just show them/tell what to do next") - this file says which step, and the one line on top.
"""
import json, re, threading, time, weakref
from datetime import datetime, timedelta
from functools import wraps
from . import buttons, redact, sandboxsetup
from loguru import logger
from .timewords import plural
from . import shipped

# the CLIs most people already pay for, always offered; any OTHER installed CLI joins them
OFFERED = ('claude', 'codex', 'gemini')
# ChatGPT itself is the browser sign-in on its own card (choose_connector); Codex is ChatGPT's coding CLI, named as itself
PLAIN = {'claude': ('Claude', 'with a paid Claude plan'), 'codex': ('Codex', "ChatGPT's coding tool, with a paid plan"),
         'gemini': ('Gemini CLI', "Google's AI, free with a Google account"), 'copilot': ('Copilot', "GitHub's coding tool - if you pay for Copilot")}
KEYS = (('anthropic', 'Claude API key', 'console.anthropic.com → API Keys'),
        ('openai', 'OpenAI API key', 'platform.openai.com → API keys'))
MAIL = (('outlook', 'Microsoft 365 / Outlook', 'Work email or Outlook.com - a one-time Microsoft set-up, then one sign-in; no password here'),
        ('gmail', 'Gmail', 'Your Gmail address and a Google App Password'),
        ('imap', 'Other email', 'Any other mailbox: address, server and password'))
MAIL_TYPES = tuple(t for t, _l, _s in MAIL)
TEST_SECONDS = 60          # a CLI that has not answered in a minute is not going to: say so, never spin
# a pick that failed, kept until one works: the NEXT line said "pick your AI" again after it, and a reload lost Sign in (2026-10-15)
FIX = 'first_run_fix'
# ...and every CLI whose setup test failed, until it passes: the connection is saved before the test, so one that failed read
# "Connected - pick it to make it your AI" once another card was picked and FIX moved on (the UI audit, 2026-10-21)
FAILED = 'first_run_failed_clis'


def _failed(store) -> set:
    try: return set(json.loads(store.get_setting(FAILED) or '[]'))
    except ValueError: return set()


def _mark_failed(store, name: str, on: bool):
    names = _failed(store)
    if (name in names) != on: store.set_setting(FAILED, json.dumps(sorted(names | {name} if on else names - {name})), 'owner')
# ONE "SETUP IS PUT AWAY" FLAG. The old checklist kept its own (setup_dismissed) beside this one, so setup could be put away on one
# road and still open on the other (2026-10-18). An older install's flag is folded in on the first read, then only this one is kept.
DISMISSED, OLD_DISMISSED = 'first_run_dismissed', 'setup_dismissed'


def dismissed(store) -> bool:
    if store.get_setting(OLD_DISMISSED) == '1':
        store.set_setting(DISMISSED, '1', 'system'); store.set_setting(OLD_DISMISSED, '', 'system')
    return store.get_setting(DISMISSED) == '1'


def set_dismissed(store, on: bool, actor: str = 'owner'):
    dismissed(store); store.set_setting(DISMISSED, '1' if on else '0', actor)


def unchosen(store) -> bool:
    """No AI picked yet, on an install that sorts nothing: what a blank brain falls to is a guess, not the owner's - and asking it
    turned the bell red over the question asking which AI (a fresh-home run, 2026-10-15)."""
    from . import setup as setup_mod
    return not str(store.get_setting('triage_ai') or '').strip() and not setup_mod._first_items(store)


def _fix(store):
    try: return json.loads(store.get_setting(FIX) or 'null')
    except ValueError: return None


def _close_setup(store, name: str):
    """The Sign in pane's "Set up" task, closed once the AI answers - it stayed under On you after it worked."""
    from . import clisetup
    for t in store.list_tasks(active_only=True):
        if t.get('Kind') == clisetup.KIND and str(t.get('Tags') or '') == clisetup.tag(name) and t.get('Status') not in ('done', 'dropped'):
            clisetup.finish(store, t['TaskId'], 'owner')


def _sorting(store) -> int:
    """Mail read in and not judged yet - what the "reading" step counts down."""
    return int((store._one("SELECT COUNT(*) AS n FROM message WHERE Status IN ('new','triaging') "
                           "AND IFNULL(Direction,'in')<>'out'") or {}).get('n') or 0)


def _read_once(store) -> bool:
    """A mailbox read through at least once and no read running now: with nothing left to sort, an empty mailbox - "Reading your
    mail now..." stood for good over one that had nothing new in it (the non-coder audit, 2026-10-17)."""
    try: running = (json.loads(store.get_setting('ingest_status') or '{}') or {}).get('state') == 'running'
    except ValueError: running = False
    return not running and any(c.get('LastSyncAt') for c in store.list_connectors() if c.get('Active') and c.get('Type') in source_types())


def source_types() -> tuple:
    """The main source's choices, as the setup shelf orders them: email first - the usual one - then the catalogue's other groups of
    incoming work in its own order (connectorcatalog.source_types: chat, then task systems, then developer trackers)."""
    from . import connectorcatalog as cat
    from .channels import CH2SRC
    gs = cat._raw()['sources']['groups']
    return tuple(sorted(cat.source_types(), key=lambda t: (CH2SRC.get(t) != 'email', gs.index((cat.by_type(t) or {}).get('group')))))


def sources(store) -> list:
    """Every source connected so far, [{address, type, title}] (and `id`, a card's) - each mailbox by its address (histgen.mailboxes), any other source
    that brings work in by its card's name: what Is this you? says it was read from. A chat or a task system
    counts as much as a mailbox: a monday.com-only owner could never pass a step that counted only mailboxes (2026-10-21)."""
    from . import connectorcatalog as cat, setup as setup_mod
    try: names = set(setup_mod._inbound(store))
    except Exception as e: logger.debug(f'setup: sources not listed - {e}'); names = set()
    others = [{'id': c['ConnectorId'], 'address': c.get('Name') or c['Type'], 'type': c['Type'], 'title': (cat.by_type(c['Type']) or {}).get('title') or c['Type']}
              # ...never a vendor's MCP server, a tool for the agents that brings nothing in: named for its system now (no " MCP", 2026-11-10),
              # it took the name of that system's own card
              for c in store.list_connectors() if c['Type'] not in MAIL_TYPES and not (cat.by_type(c['Type']) or {}).get('mcp')
              and (c.get('Name') or c['Type']) in names]
    return [{**m, 'title': 'Email'} for m in _mailboxes(store)] + others


AI_ERR_HOURS = 6           # a failure nothing has repeated in this long is not today's news - a still-broken AI stamps a new one per mail
from .say import plain_ai_error     # one road for a failure's words (say.py)



def _ai_error(store) -> str:
    """The brain's last failure on the real mail, in a sentence - '' once it is older than AI_ERR_HOURS."""
    from datetime import datetime, timedelta
    err, at = str(store.get_setting('triage_last_error') or '').strip(), str(store.get_setting('triage_last_error_at') or '')
    try: old = bool(at) and datetime.now() - datetime.fromisoformat(at.strip()) > timedelta(hours=AI_ERR_HOURS)
    except ValueError: old = False
    if err and old: err = ''
    return plain_ai_error(err or store.get_setting('triage_last_unusable') or '')


def _first_time(store) -> bool: return not dismissed(store) and store.setting_writer(DISMISSED) == 'system'
def _confirmed(store, brain) -> bool:
    "The AI that would sort his mail now is the one that passed its test on the setup page."
    return bool(brain['ready'] and (p := str(brain.get('pick') or '')) and p == store.get_setting('first_run_verified_ai'))


def state(store) -> dict:
    """{step, brain, ais, keys, mail, connected, sorting, sorted, next}. `step` is ai -> email (the main source: any email, chat or task system) -> reading -> done."""
    from . import acpadapter, clis, setup as setup_mod, capabilities
    # an AI and a mailbox are asked the way every offer asks them (capabilities.py), so setup and the chips never disagree
    brain, inbound, items = capabilities.ai_brain(store), capabilities.mail_cards(store), setup_mod._first_items(store)
    # the CLIs, not the profiles that run them: detect also lists every worker on claude, and the first run showed eight
    # "Claude Code" cards (a fresh-install screenshot, 2026-10-14)
    found = list({k['name']: k for k in clis.detect(store) if not k.get('profile')}.values())
    # ...and only a CLI triage may run (clis.READONLY): Copilot was offered as "your AI" and then refused every mail (2026-10-15)
    ais = [k for k in found if (k['name'] in OFFERED or k['installed']) and k['name'] in clis.READONLY]
    ais.sort(key=lambda k: (k['name'] not in OFFERED, not k['installed'], OFFERED.index(k['name']) if k['name'] in OFFERED else 9))
    # the three most people pay for lead; any other CLI on this machine is offered under "more", never in the first glance
    # connected on the Connections page is its own fact, apart from being the one that sorts the mail: every CLI read "Not set up"
    # while Connections had them all connected (the owner, 2026-10-16)
    from . import config as config_mod
    linked, failed = set((config_mod.load() or {}).get('cli_connections') or {}), _failed(store)
    # ...and only one that is ON THIS MACHINE: a saved connection to a CLI nobody installed read "Connected - pick it to make it your
    # AI" and was lit, on a fresh install with no Claude Code (the owner, 2026-10-20: "stop assuming that")
    none = no_cli_here()                      # ...where no CLI can run, none is offered to install
    ais = [{'name': k['name'], 'title': PLAIN.get(k['name'], (k['label'], ''))[0], 'sub': PLAIN.get(k['name'], ('', 'Already on this computer'))[1],
            'runs': not none, 'installed': k['installed'], 'install': k['install'] if k.get('installable') and not none else '', 'setup': k.get('setup') or '', 'connects': bool(acpadapter.row(k['name'])),
            'why_not': k.get('why_not') or '', 'more': k['name'] not in OFFERED,
            'connected': k['name'] in linked and bool(k['installed']) and k['name'] not in failed,
            'failed': k['name'] in failed} for k in ais]
    by = lambda t: (store.get_connector_by_type(t) or {}).get('ConnectorId')
    keys = [{'type': t, 'title': label, 'sub': where, 'cid': by(t)} for t, label, where in KEYS if by(t)]
    mail = [{'type': t, 'title': label, 'sub': sub, 'cid': by(t)} for t, label, sub in MAIL if by(t)]
    # STEP 1 IS A CHOICE, not a CLI that happens to be on the PATH: Claude Code installed and never signed in read "ready" while
    # every mail failed. Done when the owner picked a brain that works - or when mail is already being sorted (an install that
    # set up before this card existed never sees it again)
    with _check_lock:
        checking = store in _checking
    if checking:
        brain = {**brain, 'ready': False}
    chosen = bool(items) or (bool(str(store.get_setting('triage_ai') or '').strip())
                             and store.setting_writer('triage_ai') not in ('system', 'migration', 'auto'))
    # NOBODY GETS PAST THE FIRST STEP ON AN AI THIS SETUP HAS NOT TESTED (the owner, 2026-12-30: "never skip the first step of ai choice regardless" -
    # "You can't get past ai screen if ai is not tested"): a set-up left half way weeks before still had its pick, and the next install opened past it
    unproven = _first_time(store) and not _saved(store).get('done') and not _confirmed(store, brain)
    held = _mail_why(store) if inbound and _first_time(store) and not _saved(store).get('done') else ''
    step = ('ai' if unproven else 'done' if brain['ready'] and inbound and items and not held else 'ai' if not (brain['ready'] and chosen)
            else 'email' if not inbound or held else 'reading')
    sorting = _sorting(store)
    # the AI by its own name - a CLI pick names the tool (agents.brain_key reads an old profile pick as the tool it ran)
    from . import agents
    pick, raw = str(brain.get('pick') or ''), (brain.get('Name') or '').replace(' (CLI)', '')
    via = agents.brain_key(store, pick) if pick.startswith('cli:') else ''
    cli = via or next((k['name'] for k in found if k['name'] == raw or k['name'] in pick), '')
    name = PLAIN[cli][0] if cli in PLAIN else raw
    # ONE NAME FOR CHATGPT: the brain read "ChatGPT (your plan)" over a card titled ChatGPT, so the card never knew it was the AI
    if pick.startswith('connector:') and pick[10:].isdigit() and (store.get_connector(int(pick[10:])) or {}).get('Type') == 'chatgpt': name = 'ChatGPT'
    # ...kept past step 1 too: Change brings the AI cards back, and a pick that fails there must still say why (2026-10-15)
    fix = _fix(store)
    # ...the sandbox set up since, on its own step: the card asks for the check, not for the sandbox again
    if fix and fix.get('fix') == 'wall' and ((w := wall()).get('walled') or w.get('building')):
        fix = {**fix, 'fix': 'check', 'detail': '', 'why': f"{'Your passwords are out of reach of your AI now' if w.get('walled') else w.get('line') or 'Still being set up'}. "
                                                           f"Press {buttons.label('try_again')} to check {fix['title']}."}
    ask = "What AI do you have? Pick it - Taskuary checks it works and uses it to sort what comes in."
    # a brain that fails on the mail itself: said, with the way out, instead of "Sorting 18 emails" for good (2026-10-15)
    ai_error = _ai_error(store) if step in ('reading', 'done') else ''
    mail_err = held or str(store.get_setting(MAIL_ERR) or '').strip()
    empty = step == 'reading' and not sorting and _read_once(store)
    nxt = {'ai': fix['why'] if fix else ask,
           'email': held or f"{mail_err} Fix it in the card and press Connect again - or pick a different source." if mail_err
                    # the card by the title it wears on the shelf: "Microsoft 365" named a card that read "Outlook mail" (2026-10-19)
                    # ...and any source of incoming work, email the usual one (the owner, 2026-10-21)
                    else f"{name or 'Your AI'} is ready. Where does your work come in? Connect your email, chat or task system - "
                         f"email is the usual one: {(store.get_connector_by_type('outlook') or {}).get('Name') or 'Outlook mail'} takes a one-time Microsoft set-up, "
                         "then one sign-in.",
           'reading': (f"{name or 'Your AI'} isn't sorting what comes in - {ai_error}. Change AI picks one that does." if ai_error
                       else "Connected. New messages are sorted as they arrive. Any other connection you'd like to set up?" if empty
                       else f"Sorting {plural(sorting, 'item')} now. Any other connection you'd like to set up while it reads?"
                       if sorting else "Reading what came in now. Any other connection you'd like to set up while it reads?"),
           'done': "You're set up. Anything else you connect is optional."}[step]
    # what is next, as the rail and the top bar's chip say it - from here, so the three never disagree (2026-10-15); the mail read and
    # his answers still to give are the step left, not "reading your mail" (the non-coder audit, 2026-10-17)
    done_about, wall_ = bool(_saved(store).get('done')), wall()
    todo = ('is this you?' if step in ('reading', 'done') and not done_about
            # ..."set up" only where there is a Set up to press: a wall still going on his folders says that (the owner's live app, 2026-12-08)
            else ('keep your passwords safe' if wall_.get('press') else wall_.get('line') or '') if step in ('reading', 'done') and wall_
                 and not wall_.get('walled')
            else {'ai': 'pick your AI', 'email': 'connect your main source', 'reading': 'reading what came in', 'done': ''}[step])
    out = {'step': step, 'checking': checking, 'todo': todo, 'brain': {'ready': brain['ready'], 'name': name, 'pick': pick, 'why': brain.get('why') or '',
                                                 'type': brain.get('Type') or ''}, 'fix': fix,
           'ais': ais, 'keys': keys, 'mail': mail, 'connected': inbound, 'sorting': sorting, 'sorted': len(items), 'first_items': items,
           'empty': empty, 'next': nxt, 'ai_error': ai_error, 'mail_error': mail_err if step == 'email' else '', 'about_done': done_about,
           'more_connected': more_connected(store), 'dismissed': dismissed(store),
           # ...never finished nor put away by him yet: its last page shows the first task an agent worked on (firsttask.py)
           'ai_confirmed': _confirmed(store, brain), 'first_time': _first_time(store),
           'sources': sources(store), 'source_types': source_types(), 'wall': wall_, **developer(store)}
    return {**out, **rail(out)}


def wall() -> dict:
    """THE AGENT SANDBOX IS A STEP OF SETUP (the owner, 2026-12-07: "Sandbox should be part of setup and nothing should work until setup no?"):
    the wall's one line and its press (sandboxsetup.card) where a wall can be built - {} where none can (a closed container: every agent start is refused,
    sandbox.NoWall), and the step is not drawn. Done once the wall is up, by the installer's Set up or his press on the step."""
    from . import sandbox
    if not sandbox.on(): return {}
    w = sandboxsetup.card()
    # ...in setup's own words: card() talks to somebody who knows what the wall is (the AI CLI agents card), and here nobody does yet (2026-12-31)
    return {**w, 'line': 'set up' if w['walled'] else _going() or ('not set up yet' if w['press'] and w['line'] == sandbox.NOT_YET else w['line'] if w['press'] else 'checking this computer')}


def _going() -> str:
    "How far the wall is over his folders, in plain words; '' when it is not going."
    from . import sandbox
    if not sandbox.building(): return ''
    b = sandbox.BUILD
    return 'Taskuary is still locking your folders away from your AI' + (f" ({b['of'] - b['left']} of {b['of']} done)" if b['of'] and b['left'] else '') + ' - it can take a few minutes, and goes on if you leave this page'


def developer(store) -> dict:
    "{developer_mode, dev_chosen, github}: the switch, whether the owner set it, and whether a GitHub card is on - the two optional steps' state."
    from . import agents
    return {'developer_mode': agents.developer_mode(store), 'dev_chosen': store.setting_writer(agents.DEV_MODE) == 'owner',
            'github': any(c.get('Active') and c.get('Type') == 'github' for c in store.list_connectors())}


# THE SETUP RAIL, said here once: which steps are done, which can be opened yet, and what a waiting one waits for. setupSteps.js
# re-derived all of it from `step` on the page (2026-10-18); it now only marks the row on the canvas.
ABOUT_STEP = 'Is this you?'          # ...the one page of what the mail says about him (FirstRunAbout)
RAIL = (('ai', 'Your AI', 'pick an AI that works first'), ('mail', 'Your main source', 'connect your main source first'),
        ('about', ABOUT_STEP, 'say it is you first'), ('wall', sandboxsetup.STEP, 'keep your passwords safe first'),
        ('dev', 'Developer mode', ''), ('github', 'Connect GitHub', ''), ('other', 'More connections', ''), ('finish', 'Finish', ''))
# OPTIONAL, like More connections: Developer mode is asked of everyone, and Connect GitHub only once it is on - a coding CLI runs with no
# repository too, in a scratch folder (the owner, 2026-11-02: "if they have no repos connected you should still be able to run the coding CLI")
OPTIONAL = ('dev', 'github', 'other')
PREV = {'mail': 'ai', 'about': 'mail'}


def rail(st: dict) -> dict:
    """{rail, ready, frontier, left} from a state's step, about_done, dismissed, more_connected, brain and empty.

    THREE STEPS ARE SETUP, the rest is optional (the owner, 2026-10-15: "it should be after email/ai/survey rest is optional"): Finish
    opens once the AI, the main source and his answers are done. A row past what is done waits, and says for what: pressed, his answers
    opened over no AI and no mail (2026-10-17). The page draws the three, and the sandbox while it is not up (setupSteps.stepsOf). Finish ticks only when finished AND the three are done: a setup put away early
    read "Finish" ticked over no email (a demo walk, 2026-10-17)."""
    step, about_done, put_away, more = st.get('step'), bool(st.get('about_done')), bool(st.get('dismissed')), st.get('more_connected') or 0
    ai, mail = step != 'ai', step in ('reading', 'done')
    # ...and THE AGENT SANDBOX, where one can be built (wall): no agent starts before it is up, so setup is not done before it is
    wall = st.get('wall') or {}
    walled = bool(wall.get('walled'))
    ready = mail and about_done and (walled or not wall)
    dev, gh = bool(st.get('developer_mode')), bool(st.get('github'))
    done = {'ai': ai, 'mail': mail, 'about': about_done, 'wall': walled, 'dev': dev or bool(st.get('dev_chosen')), 'github': gh, 'other': more > 0,
            'finish': put_away and ready}
    # ...FINISH OPENS ONLY ON THE THREE (the design walk, 2026-11-20): a setup put away early lit All ready and the Finish row over "connect
    # your main source" on the top bar - the same fact said two ways. Put away early, the way out is the sidebar; Finish waits for the three
    opens = {**{k: k not in PREV or done[PREV[k]] for k in done}, 'finish': ready}
    sub = {'ai': (st.get('brain') or {}).get('name') or '' if ai else '',
           'mail': ('connected - sorts new messages as they arrive' if st.get('empty') else 'connected - sorting what came in') if step == 'reading' else 'connected' if mail else '',
           'about': 'saved' if about_done else '', 'wall': wall.get('line') or '', 'dev': 'on' if dev else 'off - every job goes to a general agent',
           'github': 'connected' if gh else 'optional - a coding agent runs without it', 'other': f'{more} connected' if more else 'optional',
           'finish': 'ready' if ready else ('after AI, your main source, your answers and the agent sandbox' if wall
                                                                       else 'after AI, your main source and your answers')}
    need = {k: n for k, _l, n in RAIL}
    rows = [{'key': k, 'label': l, 'done': done[k], 'open': opens[k], 'optional': k in OPTIONAL, 'need': n,
             'sub': sub[k] if opens[k] or done[k] or k == 'finish' else ''} for k, l, n in RAIL
            if (k != 'github' or dev) and (k != 'wall' or wall)]
    # where setup opens: the first step not done, More connections once the three are
    frontier = 'ai' if not ai else 'mail' if not mail else 'about' if not about_done else 'wall' if wall and not walled else 'other'
    return {'rail': rows, 'ready': ready, 'frontier': frontier, 'left': {'ai': 2, 'email': 1}.get(step, 0) + (not about_done) + bool(wall and not walled)}


# ONE PICK IS THE AI (the owner, 2026-10-14: "this is only triage ai not the other ai's"): the four brains - triage, general
# tasks, the Assistant's voice and coding sessions - each read their own setting, and the first run set only triage's. A key
# cannot run a coding session, so a pasted key leaves that one where it was.
BRAINS = ('triage_ai', 'assistant_ai', 'concierge_ai')


# PROVEN ON MAIL, NOT ON "ok": a Vertex key answered its one-word Test, became the AI, and sorted no mail at all - every email
# came back unusable and setup spun (the owner, 2026-10-15: "if there is error timeout and say connect another one ... each cli tool
# or cloud tool or local tool should work by itself for assistant/triage/and agent"). One invented email, judged the way triage
# will judge the real ones, by the brain the settings now name - the same one the Assistant and a general agent read.
PROOF = {'from_email': 'erin.blake@northwind.example', 'from_name': 'Erin Blake', 'to': ['alex@northwind.example'],
         'subject': 'Q3 vendor invoice - can you approve by Friday?', 'sent_at': '2026-10-15 09:00:00',
         'body': 'Hi Alex, the Payworth invoice for Q3 is in the portal. Can you approve it by Friday so it goes out in this run? Thanks, Erin'}
PROVE_SECONDS = 90


def _prove(store, pick=None) -> str:
    """'' when the brain sorted the invented email; else why not, in a sentence."""
    from . import llm as llm_mod, triage
    pick = pick or store.get_setting('triage_ai')
    said = {}
    def go():
        try:
            from . import aiusage
            with aiusage.asking('triage.proof'): v = triage.classify_intent(dict(PROOF), llm=llm_mod.build_llm(store, job='triage', pick=pick, verify_pick=True), system=store.doc('triage'))
            if v.get('degraded') or v.get('intent') not in triage.INTENTS:
                said['e'] = f"it couldn't sort a test email - {v.get('parse_error') or v.get('error') or 'its answer was not a verdict'}"
        except Exception as e: said['e'] = f"it couldn't sort a test email - {str(e)[:300]}"
    t = threading.Thread(target=go, daemon=True, name='first-run-proof'); t.start(); t.join(PROVE_SECONDS)
    if t.is_alive(): return f'it took too long - more than {int(PROVE_SECONDS)} seconds to sort one test email'
    return said.get('e', '')


# ...with WHO wrote each: restoring a brain saved for the person as 'owner' would make it look picked (agents.picked)
def _brains(store) -> dict: return {k: (store.get_setting(k) or '', store.setting_writer(k) or 'migration') for k in BRAINS + ('default_brain',)}
def _restore(store, was: dict):
    for k in BRAINS + ('default_brain',): store.set_setting(k, *was.get(k, ('', 'migration')))


def _everywhere(store, pick: str, cli: str = ''):
    for k in BRAINS: store.set_setting(k, pick, 'owner')
    for k in ('triage_last_error', 'triage_last_unusable'): store.set_setting(k, '', 'system')   # the last brain's failure is not this one's
    if cli: store.set_setting('default_brain', cli, 'owner')


# AN AI CARD'S MODELS ARE HIS (the owner, 2026-12-02: "Just ask user to set it ... based on what they have available"): nothing reads a model's
# tier off its name and nothing fills a box for him. Blank is the card's own default - for a gateway, its own alias, which the gateway maps;
# each job's model is picked under Settings > Which AI does what, from the models the card lists
TIER_BOX = {'azure_openai': 'deployment'}          # the card's normal model is the box its requests name


# A MODEL IS ASKED WHETHER IT ANSWERS ITSELF: a gateway lists a model whether or not its quota lets it answer - LiteLLM then answers with
# another model under its name.
# ...ASKED ONCE A CONNECT (walk 35, D5: setup's tiers and its jobs each asked the same strong model, one after the other - a 42 s model asked
# four times made connecting a gateway take minutes): an answer is kept for the card's same address, code and model a while - a yes ANSWER_KEEP
# seconds, a no only MISS_KEEP, so a quota freed or a model switched on is asked again soon
ANSWER_KEEP, MISS_KEEP = 900, 60
# ...AND A SLOW MODEL IS SLOW, NOT BROKEN (walk 36: a strong model's 180 s read timeout failed the whole connect while the quick one had answered
# in a second): it is given PROBE_WAIT seconds to say "ok"; one that takes longer is `None` - kept on its tier, asked again after MISS_KEEP
PROBE_WAIT = 30
_ANSWERED: dict = {}
# ...and ONE QUESTION IN FLIGHT PER MODEL: a reader that needs a model already being asked waits for that answer, never asks again
_ASKING: dict = {}
_ASK_LOCK = threading.Lock()
def _key(c: dict, conf: dict, model: str) -> tuple:
    from hashlib import sha256
    road = {x: v for x, v in conf.items() if x not in ('light_model', TIER_BOX.get(c.get('Type'), 'model'))}     # ...its tier boxes are not its road
    return c.get('Type'), json.dumps(road, sort_keys=True, default=str), sha256(str(c.get('Secret') or '').encode()).hexdigest(), model
def asked(c: dict, conf: dict, model: str) -> tuple:
    "(True, None) when `model` on card `c` answers itself; (False, its error) when it fails or another model answers for it; (None, the timeout) when slow."
    from concurrent.futures import Future
    k = _key(c, conf, model)
    with _ASK_LOCK:
        if (hit := _ANSWERED.get(k)) and time.monotonic() - hit[0] < (ANSWER_KEEP if hit[1] else MISS_KEEP): return hit[1], hit[2]
        mine = (fut := _ASKING.get(k)) is None
        if mine: fut = _ASKING[k] = Future()
    if not mine: return fut.result()
    try: out = _ask(c, conf, model)
    except BaseException as e: out = (False, e)
    with _ASK_LOCK: _ANSWERED[k] = (time.monotonic(), *out); _ASKING.pop(k, None)
    fut.set_result(out)
    return out
def _ask(c: dict, conf: dict, model: str) -> tuple:
    import requests
    from . import llm
    try:
        from . import aiusage
        with aiusage.asking('setup.probe'), llm.hearing() as box, llm.waiting_at_most(PROBE_WAIT):
            llm.make_llm(c['Type'], {**conf, TIER_BOX.get(c['Type'], 'model'): model}, c.get('Secret') or '')('Reply with: ok', 'ok?', max_tokens=16)
        # ...ANOTHER MODEL ANSWERING FAILS ONLY A MODEL HE NAMED (a new organisation's HIPAA AI code was refused at first run because its
        # gateway's own model was not on its plan and the gateway answered with another): with none named, the gateway answering IS the card working
        ok, err = (False, RuntimeError(llm.fallback_line(model, box.get('answered') or ''))) if box.get('fell') and model else (True, None)
    except (requests.Timeout, TimeoutError) as e: ok, err = None, e
    except Exception as e: ok, err = False, e
    if err is not None: logger.info(f'{c["Type"]}: {model or "its default model"} {"was slow" if ok is None else "did not answer"} - {str(err)[:200]}')
    return ok, err
def answers(c: dict, conf: dict, model: str) -> bool | None:
    "Does `model` on card `c` answer, itself - True; False for an error or another model the gateway fell back to; None while it is only slow."
    return asked(c, conf, model)[0]


def first_answer(c: dict, conf: dict, alias: str = '') -> str:
    """THE CARD WORKS ONCE ONE OF ITS MODELS ANSWERS (walk 36): its own model and the models its boxes name are asked at once, and the first yes
    is the card's answer. The model that answered; else its own model's error is raised."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    import contextvars
    own = str(conf.get(TIER_BOX.get(c['Type'], 'model')) or '')
    ms = list(dict.fromkeys(m for m in (own, *(str(conf.get(k) or '').strip() for k in ('light_model',))) if m)) or ['']
    # ...HIS PRESS ASKS AGAIN (walk 38: a retry within a minute handed back the kept "did not answer in time" in half a second, asking nothing):
    # a no kept for these models is dropped here, so the connect he pressed asks them
    with _ASK_LOCK:
        for m in ms:
            if (hit := _ANSWERED.get(k := _key(c, conf, m))) and not hit[1]: _ANSWERED.pop(k, None)
    cx, ex = contextvars.copy_context(), ThreadPoolExecutor(len(ms), thread_name_prefix='card-test')
    try:
        got = {ex.submit(lambda m: cx.copy().run(answers, c, conf, m), m): m for m in ms}
        for f in as_completed(got):
            if f.result(): return got[f] or own
    finally: ex.shutdown(wait=False)
    raise asked(c, conf, ms[0])[1] or RuntimeError(f"{own or 'its model'} did not answer")      # ...its own model's answer, as it was kept


def _boxes(store, cid: int) -> tuple:
    "(the card's type, its config) - read off the row, nothing asked of its gateway."
    c = store.get_connector(cid) or {}
    try: return c.get('Type'), json.loads(c.get('ConfigJson') or '{}') or {}
    except ValueError: return c.get('Type'), {}


JOBS = ('triage_ai', 'concierge_ai', 'assistant_ai')      # the jobs an AI card is pointed at (models_by_job)
def models_by_job(store, cfg: dict, cid: int, only_blank: bool = False) -> dict:
    """Point triage, the Assistant and the general agent at the card; {fast, agent}: the models its quick jobs and its agents run, read off its
    own boxes - '' its default. No model is picked for him: each job's is his, under Settings > Which AI does what. `only_blank`: the
    Connections page - a job the owner pointed somewhere, or one a brain already runs, keeps it; setup's pick sets them all, models as he left them."""
    from . import agents, aidefaults, llm
    # A BLANK JOB IS NOT AN UNPOINTED ONE (2026-11-09: the card switched on in Connections took the general agent off the owner's own
    # Claude Code, which the blank slot already ran on, and wrote it as the owner's pick - "who decided this"). From Connections it takes only
    # a job nothing else would run: no CLI ready here, no other AI card on. Saved FOR the owner, never as their choice
    other = only_blank and (agents.ready_brains(store) or any(o['ConnectorId'] != cid and o['Type'] in llm.AI_TYPES and o['Active']
                                                               and (o['HasSecret'] or o['Type'] == 'ollama') for o in store.list_connectors()))
    free = lambda slot: not only_blank or (not str(store.get_setting(slot) or '').strip() and not other)
    for slot in JOBS:
        if free(slot): aidefaults.apply(store, cfg, slot, f'connector:{cid}', actor='migration' if only_blank else 'owner')
    typ, conf = _boxes(store, cid)
    if typ == 'hipaa_ai':
        from . import suggest
        if store.get_setting(suggest.BY) == suggest.OFF and store.setting_writer(suggest.BY) in ('', 'migration'):
            store.set_setting(suggest.BY, suggest.LOCAL, 'migration')
    agent = str(conf.get(TIER_BOX.get(typ, 'model')) or '').strip()
    return {'fast': str(conf.get('light_model') or '').strip() or agent, 'agent': agent}


# ...AND WHAT AN UPDATE GUESSED BEFORE THIS IS FORGOTTEN, ONCE: a quick or strong model Taskuary itself wrote on a card (read off its name by the
# rule before this one) is cleared, so that work runs on the card's own model until he picks one; one he saved stays - and so does a model the
# agents' or the Assistant's box holds that a migration saved for a card. GUESSED_V counts the rule
GUESSED_DONE, GUESSED_V = 'agent_tier_moved', '4'
def _ours(store, cid: int, box: str, now: str) -> bool:
    "Is `now` in the card's `box` what Taskuary itself wrote there last (a fill or move by the rule before) - not what the owner saved since?"
    for a in store.list_audit('connector', cid, 200):
        try: d = json.loads(a.get('Detail') or '{}')
        except ValueError: continue
        if not isinstance(d, dict): continue
        if a.get('Action') in ('fill_tiers', 'agent_tier') and box in d: return str(d[box] or '') == now
        if box in (d.get('config_keys') or ()): return False
    return False


def forget_guessed(store) -> list:
    "Once: each AI card's quick and strong model Taskuary guessed, and a job's model a migration saved for a card, cleared; [(card, box, was)]."
    from . import llm
    if store.get_setting(GUESSED_DONE) == GUESSED_V: return []
    out = []
    for row in store.list_connectors():
        if row['Type'] not in llm.AI_TYPES: continue
        cid, conf = row['ConnectorId'], _boxes(store, row['ConnectorId'])[1]
        for k in ('light_model', 'strong_model'):
            if (now := str(conf.get(k) or '').strip()) and _ours(store, cid, k, now):
                store.merge_connector_config(cid, {k: None}); store.audit('connector', cid, 'guess_cleared', 'migration', detail={k: '', 'was': now})
                out.append((cid, k, now))
    for k in ('assistant_model', 'concierge_model'):
        if (now := str(store.get_setting(k) or '').strip()) and store.setting_writer(k) == 'migration' and str(store.get_setting(k + '_for') or '').startswith('connector:'):
            store.set_setting(k, '', 'migration'); store.set_setting(k + '_for', '', 'migration'); out.append((0, k, now))
    for cid, k, was in out: logger.info(f"a model an earlier update guessed is cleared: {k} {was}{f' on card {cid}' if cid else ''} - it runs on the card's own")
    strong_to_hard(store)
    store.set_setting(GUESSED_DONE, GUESSED_V, 'migration')
    return out


# ...AND CLAUDE COMES OFF HIPAA AI, ONCE (the owner, 2026-12-02: "hipaa ai should have a default and not claude"): the ranking before 0.4.6.39 put
# a claude-* model on a HIPAA AI card's boxes, its jobs' models and the Hard row; Claude is on no HIPAA AI plan, so each goes back to blank -
# its defaults (llm.HIPAA_AI_LEVELS). Setup saved that ranking's pick through aidefaults.apply as his, so a job's model cannot be told from
# one he chose there; only a box he saved on the card itself (its own config_keys audit) or a Hard row he set stays.
HIPAA_CLAUDE_DONE = 'hipaa_claude_cleared'
def _set_by_him(store, cid: int, box: str) -> bool:
    "Did he save `box` on the card himself last - not a fill, a move or a job's pick setup wrote there?"
    for a in store.list_audit('connector', cid, 200):
        try: d = json.loads(a.get('Detail') or '{}')
        except ValueError: continue
        if not isinstance(d, dict): continue
        if a.get('Action') in ('fill_tiers', 'agent_tier', 'guess_cleared') and box in d: return False
        if box in (d.get('config_keys') or ()): return True
    return False


def hipaa_off_claude(store) -> list:
    "Once: every claude-* model the app set for a HIPAA AI card cleared, so it runs the card's defaults; [(where, was)]."
    if store.get_setting(HIPAA_CLAUDE_DONE): return []
    from . import brainroute
    from .llm import is_claude_model as claude
    cards, out = {r['ConnectorId'] for r in store.list_connectors() if r['Type'] == 'hipaa_ai'}, []
    for cid in cards:
        conf = _boxes(store, cid)[1]
        for k in ('model', 'light_model'):
            if claude(was := conf.get(k)) and not _set_by_him(store, cid, k):
                store.merge_connector_config(cid, {k: None}); store.audit('connector', cid, 'hipaa_claude_cleared', 'migration', detail={k: '', 'was': was})
                out.append((f'connector:{cid}.{k}', was))
    on = lambda p: str(p or '').startswith('connector:') and str(p)[10:].isdigit() and int(str(p)[10:]) in cards
    for k in ('assistant_model', 'concierge_model'):
        if claude(was := store.get_setting(k)) and on(store.get_setting(k + '_for')):
            store.set_setting(k, '', 'migration'); store.set_setting(k + '_for', '', 'migration'); out.append((k, was))
    lv = brainroute.by_level(store)
    if store.setting_writer(brainroute.LEVEL_KEY) != 'owner' and (hit := {l: v for l, v in lv.items() if on(v['pick']) and claude(v['model'])}):
        brainroute.save_by_level(store, {**lv, **{l: {**v, 'model': ''} for l, v in hit.items()}}, 'migration')
        out += [(f'{l} row', v['model']) for l, v in hit.items()]
    for where, was in out: logger.info(f"HIPAA AI runs its defaults: {was} cleared from {where}")
    store.set_setting(HIPAA_CLAUDE_DONE, '1', 'migration')
    return out


def strong_to_hard(store, cfg=None) -> dict:
    """HARD WORK'S MODEL HAS ONE PLACE (the owner, 2026-12-02): the Hard row under AI routing. A strong model he saved on a brain before -
    an AI card's or a CLI connection's - can migrate only for the configured general provider, and every
    one is taken off its brain, logged with what it was. The row he set wins. {pick, model} moved there, else {}."""
    from . import aidefaults, brainroute, config, llm
    cfg = config.load() if cfg is None else cfg
    had = [(f"connector:{r['ConnectorId']}", m) for r in store.list_connectors() if r['Type'] in llm.AI_TYPES
           and (m := str(_boxes(store, r['ConnectorId'])[1].get('strong_model') or '').strip())]
    had += [(f'cli:{k}', m) for k, c in (cfg.get('cli_connections') or {}).items() if (m := str((c or {}).get('strong_model') or '').strip())]
    if not had: return {}
    lv, moved = brainroute._levels(store), {}
    if not lv.get('hard', {}).get('pick') and store.setting_writer(brainroute.LEVEL_KEY) != 'owner':
        from . import agents
        agents_on = agents.resolve_brain(store, 'general')
        # Never turn an unrelated connector's old model into a provider override.
        if agents_on and agents_on in dict(had):
            moved = {'pick': agents_on, 'model': dict(had)[agents_on]}
            lv['hard'] = {**lv.get('hard', {}), **moved}
            brainroute.save_by_level(store, lv, 'migration')
    for p, m in had:
        if p.startswith('cli:'): aidefaults._save_gear(store, cfg, p[4:], 'strong_model', '')
        else: store.merge_connector_config(int(p[10:]), {'strong_model': None})
        store.audit('setting', 0, 'strong_to_hard', 'migration', detail=f"{p} strong_model={m} -> {'the Hard row' if moved.get('pick') == p else 'cleared'}")
        logger.info(f"{p}'s strong model {m} {'is the Hard row under AI routing now' if moved.get('pick') == p else 'is cleared: the Hard row names another'}")
    return moved


def no_cli_here() -> str:
    "Why no AI CLI can run on this computer at all (a closed container: sandbox.NoWall), '' where one can."
    from . import sandbox, spawn
    if sandbox.on(): return ''
    try: spawn.agent_ready(); return ''
    except sandbox.NoWall as e: return str(e)
    except sandbox.WallError: return ''


WALL_WAIT = 45             # a wall still going on his folders is given this long before the card says to try again
WALL_PRESS = 'Set up'        # ...the words on its button (FirstRun.jsx)
def _held(label: str) -> dict | None:
    """What the card says where the wall cannot take a CLI's test now, None where it can. EVERY CLI RUNS BEHIND THE WALL, its test and its
    sign-in too, and setup asks for the AI first: with no wall (the installer's admin prompt declined, Taskuary.exe or pip with no installer)
    the refused test read "installed but needs you to sign in once", and Sign in was refused the same way - for good."""
    from . import sandbox, spawn
    try:
        if sandbox.on() and not sandbox.settled(WALL_WAIT): raise sandbox.WallError(sandbox.building())
        spawn.agent_ready()
    except sandbox.WallError as e: return _walled_off(label, e)


def _walled_off(label: str, e) -> dict:
    "...and the same of a start the wall refused (sandbox.WallError): what is in the way, and the one press past it."
    from . import sandbox
    if (going := _going()):
        return {'ok': False, 'fix': 'check', 'detail': '', 'why': f"{label} is on this computer, but {going}. Press {buttons.label('try_again')} in a minute."}
    if sandbox.platform() == 'linux':          # ...nothing of ours can put it up: what he runs is the line, and Set up looks again
        return {'ok': False, 'fix': 'wall', 'detail': '', 'why': f"{label} is on this computer. One thing first: {e}. Then press {WALL_PRESS}."}
    ask = " - Windows asks for your permission once" if sandbox.platform() == 'win' else ''
    return {'ok': False, 'fix': 'wall', 'detail': '' if str(e) == sandbox.NOT_YET else str(e),
            'why': f"{label} is on this computer. One thing first: it gets its own locked-down account, so it can't reach your passwords. "
                   f"Press {WALL_PRESS}{ask}."}          # ...never "or pick an API key": every AI's agents run in it


_checking = weakref.WeakSet()
_check_lock = threading.Lock()


def _single_check(fn):
    @wraps(fn)
    def run(store, *args, **kwargs):
        with _check_lock:
            if store in _checking:
                return {'ok': False, 'why': 'An AI check is already running. Wait for it to finish and try again.'}
            _checking.add(store)
        try:
            result = fn(store, *args, **kwargs)
            if result.get('ok'):
                store.set_setting('first_run_verified_ai', store.get_setting('triage_ai') or '', 'owner')
            return result
        finally:
            with _check_lock:
                _checking.discard(store)
    return run


@_single_check
def choose_cli(store, cfg: dict, name: str) -> dict:
    """The owner clicked a CLI card: connect it, test it, make it the brain. {ok, why, fix} - `fix` is the ONE thing to press
    when it did not work: 'install', 'wall', 'check' (never tested yet), 'signin', 'update', 'retry' or 'limit' (its plan's allowance is used up)."""
    from . import agents, cli_connections, clis, config
    k = next((k for k in clis.detect(store) if k['name'] == name), None)
    if not k: return {'ok': False, 'why': f"Taskuary doesn't know an AI called {name} - pick another one.", 'fix': ''}
    label = PLAIN.get(name, (k['label'],))[0]
    if name not in clis.READONLY:
        return {'ok': False, 'fix': '', 'why': f"{label} can run tasks for you, but it can't sort what comes in - pick Claude, Codex or Gemini, or an API key."}
    def failed(out):
        _mark_failed(store, name, True)
        store.set_setting(FIX, json.dumps({'name': name, 'title': label, 'fix': out['fix'], 'setup': k.get('setup') or '', 'why': out['why'],
                                           'detail': out.get('detail') or '', 'install': k['install'] if k.get('installable') else '', 'wrong': bool(out.get('wrong'))}), 'owner')
        return out
    if (none := no_cli_here()):
        return failed({'ok': False, 'fix': '', 'detail': none, 'why': f"{label} can't run here - pick ChatGPT or an API key instead."})
    if not k['installed']:
        # one that cannot install here says what to pick instead: the installer's own words (npm, WSL2) are the detail, not the line
        if not k.get('installable'):
            return failed({'ok': False, 'fix': '', 'detail': k.get('why_not') or '',
                           'why': f"{label} can't be installed on this computer - pick ChatGPT or an API key instead."})
        # every button the line names, by the label the setup screen draws on it (FirstRun.jsx: `Install ${title}`, `Sign in to
        # ${title}`, `Update ${title}`, buttons.json's Try again) - "Press Sign in" stood over a button reading "Sign in to Claude" (2026-10-19)
        return failed({'ok': False, 'fix': 'install', 'why': f"{label} isn't on this computer yet. Press Install {label} - it takes about a minute."})
    if (held := _held(label)): return failed(held)
    conns = cfg.setdefault('cli_connections', {})
    key = next((n for n, c in conns.items() if cli_connections.cli_key(c.get('cmd')) == name), None)
    if not key:
        key = name
        conns[key] = cli_connections.with_defaults({f: k[f] for f in cli_connections.COMMAND_FIELDS if f in k})
        config.save(cfg); cli_connections.sync(cfg, store)
    from . import clisetup, sandbox
    def test():
        if not clisetup.answers({**conns[key], 'timeout': TEST_SECONDS}): raise RuntimeError('The CLI did not return the expected test answer.')
    try:
        # ...a Set up pressed a moment ago has only begun going on his folders: the start it refuses waits for it once
        try: test()
        except sandbox.WallError:
            if not sandbox.settled(WALL_WAIT): raise
            test()
    except sandbox.WallError as e: return failed(_walled_off(label, e))
    except Exception as e:
        logger.info(f'first run: {name} did not answer the CLI test ({type(e).__name__}): {redact.scrub(str(e))[:600]}')
        agents.record_cli_test(store, key, False)          # connected, but never a brain nobody chose (agents.ready_brains)
        # ITS PLAN'S ALLOWANCE IS NOT A FAULT (agents.failure_of reads it, on every road): when it is back, and never a bug to report
        if isinstance(e, agents.RateLimited):
            at = f" It is back at {agents.clock(e.until)}{'' if e.until.date() == datetime.now().date() else e.until.strftime(' on %A')}." if e.until else ''
            return failed({'ok': False, 'fix': 'limit', 'why': f"{label} works, but your plan's allowance is used up for now.{at} Try again later, or pick another AI."})
        if isinstance(e, TimeoutError) or re.search(r'timed out|took too long|timeout', str(e), re.I):
            return failed({'ok': False, 'fix': 'retry',
                           'why': f'{label} took too long to answer. Try again or choose another AI.'})
        from . import cliinstall, say
        # ...ONE THAT DOES NOT EVEN START IS NOT ONE THAT NEEDS A SIGN-IN (a fresh install, 2026-12-21: Windows refused to start Claude, and the
        # card said "installed but needs you to sign in once" - its Sign in then failed the same way): asked to start, it says why not
        if (why := cliinstall.broken(name, cliinstall.find(name) or name)):
            return failed({'ok': False, 'fix': 'install' if k.get('installable') else 'retry', 'detail': why[:400], 'wrong': True,
                'why': f"{label} is on this computer but doesn't start - {say.plain(why, 'any').rstrip('.')}."
                       + (f' Press Install {label} to put it in again, or pick another AI.' if k.get('installable') else ' Pick another AI.')})
        # ...and one that starts for him and is refused in the agents' own account said the same untrue thing (a new machine, 2026-12-30)
        if isinstance(e, agents.NotStarted):
            return failed({'ok': False, 'fix': 'retry', 'detail': e.line[:400],
                'why': f"{label} is on this computer, but Windows stopped it as it started. Press {buttons.label('try_again')}, or pick another AI."})
        if clisetup.signed_in(name):
            # signed in and still failing: the sign-in is not what is wrong, so it is never the move (clisetup.STATUS)
            return failed({'ok': False, 'fix': 'update' if k.get('installable') else 'retry',
                'why': f"{label} is signed in, but it didn't answer the test."
                       + (f' What it said is below - press Update {label}, or {buttons.label("try_again")}.' if k.get('installable')
                          else f' Press {buttons.label("try_again")}, or pick another AI.'),
                'detail': str(e)[:400]})
        # ...a first sign-in is the next step, never a fault; one he began that did not finish is (`wrong`)
        stopped = clisetup.refused(name)
        return failed({'ok': False, 'fix': 'signin' if k.get('setup') else '', 'wrong': bool(stopped),
                'why': (f"{label}'s sign-in didn't finish." if stopped else f"{label} is installed. Next, sign in to it once."
                        # ...his terminal's own sign-in is not the agents' (clisetup.agent_env): one signed in there read this as wrong
                        + (f" Taskuary's {label} keeps its own sign-in, even if you use {label} elsewhere." if clisetup.own_sign_in(name) else ''))
                       + (f" Press Sign in to {label} - Taskuary checks it by itself when you're done." if k.get('setup') else
                          ' Sign in to it on this computer, then pick it again.')})
    agents.record_cli_test(store, key, True)
    worker = next((o['value'] for o in agents.cli_agent_options(store) if o['cli'] == name), '') or key
    if (why := _prove(store, f'cli:{worker}')):
        return failed({'ok': False, 'fix': 'retry', 'why': f"{label} answered, but {why.split(' - ')[0]}. Press {buttons.label('try_again')}, or pick another AI.",
                       'detail': why})
    _everywhere(store, f'cli:{worker}', cli=key)
    # every role's row runs on it now: synced before a brain was chosen, the researcher's row named no CLI at all
    cli_connections.sync(cfg, store)
    store.audit('setting', 0, 'first_run_brain', 'owner', detail={'cli': name, 'pick': f'cli:{worker}'})
    store.set_setting(FIX, '', 'owner'); _mark_failed(store, name, False); _close_setup(store, name)
    return {'ok': True, 'why': f'{label} works - it will sort what comes in.'}


@_single_check
def choose_key(store, typ: str, secret: str, cid: int = None, config: dict = None) -> dict:
    """The owner pasted an API key on an AI card: save it (and the card's own fields - Azure's endpoint), switch the card on,
    test it, make it the brain."""
    c = store.get_connector(cid) if cid else store.get_connector_by_type(typ)
    out = _choose_key(store, c, typ, secret, config)
    # A FAILED KEY IS THE LINE'S TOO, and survives a reload, like a sign-in that failed (choose_connector): it showed on the card
    # alone while the line still asked "What AI do you have?" - on the organisation access-code road most of all (2026-10-17)
    if out['ok'] or not c: store.set_setting(FIX, '', 'owner')
    else: store.set_setting(FIX, json.dumps({'key': f"c{c['ConnectorId']}", 'name': typ, 'title': c.get('Name') or typ, 'fix': '',
                                             'why': out['why'], 'detail': out.get('detail') or '', 'setup': '', 'install': ''}), 'owner')
    return out


KEYLESS = ('ollama',)              # the AI cards that run without a key


def _choose_key(store, c, typ: str, secret: str, config: dict = None) -> dict:
    from .channels import test_connector
    secret = str(secret or '').strip()
    if not c: return {'ok': False, 'why': f'There is no {typ} card here.'}
    if typ == 'hipaa_ai':
        from . import llm
        config = dict(config or {})
        try: config['base_url'] = llm.gateway_url(config.get('base_url'))
        except ValueError as e: return {'ok': False, 'why': str(e)}
        try: saved = json.loads(c.get('ConfigJson') or '{}')
        except ValueError: saved = {}
        if not (config['base_url'] or saved.get('base_url') or llm.OPENAI_COMPATIBLE['hipaa_ai'][0]): return {'ok': False, 'why': llm.GATEWAY_MISSING}
    # a local model server needs no key (llm: keyless ollama): its card says "optional", and Connect stayed shut on an empty box. A key
    # that IS given is still checked whole
    if not (typ in KEYLESS and not secret) and len(secret) < 12:
        return {'ok': False, 'why': "That doesn't look like a whole key - copy it again and paste the full thing."}
    row = {'ConnectorId': c['ConnectorId'], 'Active': 1, **({'Secret': secret} if secret else {})}
    if config:
        try: conf = json.loads(c.get('ConfigJson') or '{}')
        except ValueError: conf = {}
        row['ConfigJson'] = json.dumps({**conf, **{k: v for k, v in config.items() if str(v).strip()}})
    store.save_connector(row, 'owner')
    # ...A PROVIDER WHOSE MODEL MUST BE NAMED ASKS HIM FOR IT FIRST (the owner, 2026-12-02: "never name models .. ask user to set it based on
    # what they have available"): from what this key lists, never a name the app chose - and Connect finishes only once one is picked
    from . import llm
    saved = json.loads((store.get_connector(c['ConnectorId']) or {}).get('ConfigJson') or '{}')
    if llm.needs_model(typ) and not str(saved.get('model') or '').strip():
        store.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 0}, 'owner')
        try: ms = llm._list_models(typ, saved, secret or (store.get_connector(c['ConnectorId'], with_secret=True) or {}).get('Secret') or '')
        except Exception as e: return {'ok': False, 'why': f"That key didn't work ({str(e)[:200]}). Copy all of it again and press Connect."}
        if not ms: return {'ok': False, 'why': f"{c.get('Name') or typ} lists no models for this key - name the one it should run on its card."}
        return {'ok': False, 'models': ms, 'why': f"Your key works. Pick the model {c.get('Name') or typ} should run, then press Connect."}
    out = test_connector(store, c['ConnectorId'])
    if not out.get('ok'):
        store.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 0}, 'owner')
        # the gateway's own words already say which of the address or the code is wrong (llm.gateway_problem)
        if typ == 'hipaa_ai': return {'ok': False, 'why': str(out.get('detail') or llm.GATEWAY_SILENT)[:300]}
        said = str(out.get('detail') or 'the provider said no')[:200]
        if not secret: return {'ok': False, 'why': f"{c.get('Name') or typ} didn't answer ({said}). Check it is running and the model is named, then press Connect."}
        return {'ok': False, 'why': f"That key didn't work ({said}). Copy all of it again and press Connect."}
    was = _brains(store)
    _everywhere(store, f"connector:{c['ConnectorId']}")
    # THE TEST EMAIL IS SORTED ON THE MODEL THAT WILL SORT THE MAIL: the jobs are pointed at the card before it (2026-11-03); one that cannot
    # sort it gives the jobs back
    kept = _models(store, c['ConnectorId'])
    if typ == 'hipaa_ai':
        from . import config as config_mod
        models_by_job(store, config_mod.load(), c['ConnectorId'])
    why = _prove(store)
    if why:
        _restore(store, was); _models(store, c['ConnectorId'], kept)
        return {'ok': False, 'why': f"The key works, but {why.split(' - ')[0]}. Pick another AI, or another model for it under Settings.", 'detail': why,
                **({'proof_pending': True} if why.startswith('it took too long -') else {})}
    # the jobs said, not the model names behind them - Settings has those for whoever wants them
    if typ == 'hipaa_ai':
        then = f' It answers you and works your tasks once the next steps are done.' if sandboxsetup.waits() else ''
        return {'ok': True, 'why': 'Your access code works - it sorts what comes in' + (f'.{then}' if then else ', answers you in the chat and works your tasks.')}
    name = c.get('Name') or typ.capitalize()
    return {'ok': True, 'why': f"Your {name} key works - it will sort what comes in." if secret else f"{name} works - it will sort what comes in."}


MODEL_SETTINGS = ('assistant_model', 'concierge_model')
MODEL_KEYS = ('model', 'light_model')            # what aidefaults.apply writes on an AI card


def _models(store, cid: int, put: dict = None) -> dict:
    """The models an AI card's jobs run on - its own model box, the Assistant's and the general agent's - read, or put back."""
    if put is None: return {'card': (store.get_connector(cid) or {}).get('ConfigJson') or '{}', **{k: store.get_setting(k) or '' for k in MODEL_SETTINGS}}
    # ...only the model keys the jobs' pick wrote: the whole card put back from its earlier read undid a field saved in between
    if (store.get_connector(cid) or {}).get('ConfigJson') != put['card']:
        try: was, now = json.loads(put['card']) or {}, json.loads((store.get_connector(cid) or {}).get('ConfigJson') or '{}') or {}
        except ValueError: was = now = {}
        back = {k: was.get(k) for k in MODEL_KEYS if was.get(k) != now.get(k)}
        if back: store.merge_connector_config(cid, back)
    for k in MODEL_SETTINGS:
        if (store.get_setting(k) or '') != put[k]: store.set_setting(k, put[k], 'owner')
    return put


@_single_check
def choose_connector(store, cid: int) -> dict:
    """An AI card that signs in rather than taking a key - ChatGPT (chatgptauth): signed in on its card, then tested on one email
    and made the brain here, in one call. One that does not answer keeps its words for the card, and survives a reload (FIX)."""
    from .channels import test_connector
    c = store.get_connector(cid)
    if not c: return {'ok': False, 'why': 'That card is not here any more.'}
    title = 'ChatGPT' if c.get('Type') == 'chatgpt' else (c.get('Name') or c.get('Type'))
    # the sign-in's own adoption (server.chatgpt_poll makes it the brain when none is chosen) is undone on a failure below: a brain
    # that does not answer moved setup on to email, and every mail after it failed
    was = {k: v for k, v in _brains(store).items() if v[0] != f'connector:{cid}'}
    out = test_connector(store, cid)
    if out.get('ok'):
        _everywhere(store, f'connector:{cid}')
        why = _prove(store)
        if not why:
            store.audit('setting', 0, 'first_run_brain', 'owner', detail={'pick': f'connector:{cid}'})
            store.set_setting(FIX, '', 'owner')
            return {'ok': True, 'why': f'{title} works - it will sort what comes in.'}
        detail = why
    else: detail = str(out.get('detail') or 'no reason given')
    _restore(store, was)
    # not "you're signed in": a sign-in that had lapsed at OpenAI read "You're signed in to ChatGPT, but..." (a real copy, 2026-10-15)
    msg = f"{title} didn't answer the test. What it said is below - press Sign in again or {buttons.label('try_again')}, or pick another AI."
    store.set_setting(FIX, json.dumps({'key': f'c{cid}', 'name': c.get('Type'), 'title': title, 'fix': 'retry', 'why': msg,
                                       'detail': detail[:400], 'setup': '', 'install': ''}), 'owner')
    return {'ok': False, 'why': msg}


# THE LAST SIGN-IN THAT FAILED, said on the Advisor's line with what to do (the owner, 2026-10-16: "after a failure for logins it should say
# why it failed and what's next steps") - the line kept asking "What email do you have?" under the card's own error
MAIL_ERR = 'first_run_mail_error'


# A MAILBOX THAT CANNOT BE READ IS NOT CONNECTED (the owner, 2026-12-30, on a new machine: "if it can not login into email then why did it get past the 2nd
# stage?"): a Microsoft sign-in that went through ticked the step, whatever the account behind it held - and "Is this you?" then had nothing to read
MAILBOX = 'first_run_mailbox'


def mailbox_seen(store, cid: int, account: str, counts: dict):
    "What the mailbox just signed in holds (msauth.mail_counts), kept for the mail step. The same empty one signed in again is his answer: it is the right one."
    was = _mailbox(store)
    empty = not counts.get('error') and not counts.get('inbox') and not counts.get('sent')
    again = empty and was.get('empty') and (was.get('account') or '').lower() == (account or '').lower()
    logger.info(f"mailbox {account[:1]}***@{account.rpartition('@')[2]}: " + (f"not read - {counts['error']}" if counts.get('error') else f"{counts['inbox']} in its inbox, {counts['sent']} sent"))
    store.set_setting(MAILBOX, json.dumps({'cid': cid, 'account': account, 'empty': empty, 'kept': again, 'error': counts.get('error') or '',
                                          'no_send': was.get('no_send') or ''}), 'system')


def _mailbox(store) -> dict:
    try: return json.loads(store.get_setting(MAILBOX) or '{}') or {}
    except ValueError: return {}


def _mail_why(store) -> str:
    "Why nothing comes in from the main source he connected - '' where one of them reads."
    from .channels import CH2SRC
    on, m = {s.get('ConnectorId') for s in store.list_sources()}, _mailbox(store)
    whys = []
    for c in (c for c in store.list_connectors() if c.get('Active') and c['Type'] in CH2SRC and c['ConnectorId'] in on and c['Type'] in source_types()):
        mine = m if m.get('cid') == c['ConnectorId'] else {}
        why = str(mine.get('error') or c.get('LastError') or '').strip().rstrip('.')
        if why: whys.append(f"Signed in{' as ' + mine['account'] if mine.get('account') else ''}, but {c.get('Name') or c['Type']} could not be read: {why[:220]}.")
        elif mine.get('empty') and not mine.get('kept'):
            whys.append(f"Signed in as {mine['account']}, but Microsoft shows no email in it. Sign in with the account you send from - "
                        'or sign in with this one again if it is the right one. Still empty? Ask your IT person whether that account has a mailbox, or press Set up later.')
        else: return ''
    return whys[0] if whys else ''


def connect_mail(store, typ: str, address: str, secret: str, host: str = '', cid: int = None, **servers) -> dict:
    """Gmail or any IMAP mailbox: address + password, switched on, tested, read. Microsoft 365 signs in instead (ms/signin).
    `cid` is the card that was pressed: a second Gmail card's Connect wrote its password over the first card's."""
    out = _connect_mail(store, typ, address, secret, host, cid, **servers)
    # EVERY ANSWER IS THE LINE'S: a missing "@" returned early, and the line kept the last address's "turned the connection away"
    # under the card's "Type your full email address" (a live walk, 2026-10-17)
    store.set_setting(MAIL_ERR, '' if out['ok'] else out['why'], 'owner')
    return out


def _connect_mail(store, typ: str, address: str, secret: str, host: str = '', cid: int = None, port: str = '', out_host: str = '', out_port: str = '') -> dict:
    from .channels import test_connector
    if typ not in ('gmail', 'imap'): return {'ok': False, 'why': 'Microsoft 365 signs in with its own button.'}
    c = store.get_connector(int(cid)) if cid else store.get_connector_by_type(typ)
    if c and c['Type'] != typ: c = None
    address, secret, host, port, out_host, out_port = (str(x or '').strip() for x in (address, secret, host, port, out_host, out_port))
    if not c: return {'ok': False, 'why': f'There is no {typ} card here.'}
    if '@' not in address: return {'ok': False, 'why': 'Type your full email address, like you@example.com.'}
    if typ == 'imap' and '@' in host + out_host:             # ...his address in the server's box was tried as a server, and came back as a wrong password
        return {'ok': False, 'why': f"The mail server box has an email address in it. A mail server looks like imap.{address.split('@', 1)[1]} - leave the box empty and Taskuary tries that one, "
                                    'or ask your provider or IT person for its name.'}
    if not secret: return {'ok': False, 'why': 'Paste the password' + (' - for Gmail, the 16-letter App Password.' if typ == 'gmail' else '.')}
    try: conf = json.loads(store.get_connector(c['ConnectorId']).get('ConfigJson') or '{}')
    except ValueError: conf = {}
    conf['address'] = address
    if typ == 'imap':
        # ...a server as IT gives it, "mail.northwind.example:993", is its name and its port
        (host, port), (out_host, out_port) = [(m[1], m[2]) if (m := re.fullmatch(r'(.+?):(\d{2,5})', h)) else (h, p) for h, p in ((host, port), (out_host, out_port))]
        if bad := next((p for p in (port, out_port) if p and not (p.isdigit() and 0 < int(p) < 65536)), ''):
            return {'ok': False, 'why': f'"{bad}" is not a port. A port is a number: usually 993 for incoming mail, and 587 or 465 for outgoing.'}
        conf['imap_host'] = host or f"imap.{address.split('@', 1)[1]}"
        for k, v in (('imap_port', port), ('smtp_host', out_host), ('smtp_port', out_port)):
            if v: conf[k] = int(v) if k.endswith('port') else v
            else: conf.pop(k, None)
    store.save_connector({'ConnectorId': c['ConnectorId'], 'ConfigJson': json.dumps(conf), 'Secret': secret.replace(' ', '') if typ == 'gmail' else secret,
                          'Active': 1}, 'owner')
    out = test_connector(store, c['ConnectorId'])
    if not out.get('ok'):
        store.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 0}, 'owner')
        said = str(out.get('detail') or '').strip()[:160].rstrip('.')
        # a reason that already says what to check is said once - "online.. Check the address" read twice (2026-10-15)
        hint = (' For Gmail you need an App Password, not your normal password: myaccount.google.com/apppasswords'
                if typ == 'gmail' else '' if 'check' in said.lower()
                else ' Type the password again. If it is right, ask your IT person for the name of the mail server.')
        if typ == 'imap' and not host: hint += f" Taskuary tried {conf['imap_host']} as the mail server; if yours has another name, type it in the mail server box."
        return {'ok': False, 'why': f"Couldn't sign in to {address}: {said}.{hint}"}
    # THE MAILBOX IS SOLID BEFORE SETUP GOES ON (the owner, 2026-12-31: "SHouldn't the mailbox page spin ensuring the connection is solid thne go to next
    # page?"): signed in was all it asked. Its mail is opened and its way out is tried, while Connect still says it is connecting - and a wrong outgoing
    # server is heard of here, never when a reply he approved does not go. The same press again is his answer: he goes on with what works
    from . import imapmail
    full = store.get_connector(c['ConnectorId'], with_secret=True)
    def held(why): store.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 0}, 'owner'); return {'ok': False, 'why': why}
    had = imapmail.mail_counts(full); mailbox_seen(store, c['ConnectorId'], address, had); m = _mailbox(store)
    if had.get('error'): return held(f"Signed in to {address}, but its mail could not be read: {had['error'].rstrip('.')}. Press Connect to try again.")
    if m['empty'] and not m['kept']: return held(f'Signed in to {address}, but there is no mail in it. Check the address. If it is right, press Connect again.')
    out_at = f"{address}|{conf.get('smtp_host') or ''}|{conf.get('smtp_port') or ''}".lower()
    if m.get('no_send') != out_at and (no := imapmail.sends(full)):
        store.set_setting(MAILBOX, json.dumps({**m, 'no_send': out_at}), 'system')
        return held(f"Your incoming mail works, but sending does not: {no}. {'Check the outgoing server and its port, then press Connect.' if typ == 'imap' else 'Press Connect to try again.'} "
                    'To go on with reading only, press Connect again without changing anything.')
    for s in store.list_sources(active_only=False):                 # the test claimed the mailbox; make sure it is ON
        if s['Channel'] == 'email' and (s['Address'] or '').lower() == address.lower() and not s.get('Active'):
            store.save_source({**s, 'Active': 1, 'ConnectorId': c['ConnectorId']}, 'owner')
    mine = store.owner() or {}
    if not mine.get('owner') or mine.get('owner') == 'the owner':
        guess = ' '.join(w.capitalize() for w in address.split('@')[0].replace('.', ' ').replace('_', ' ').split()) or address
        from . import store as store_mod
        store_mod.set_owner(store, guess, address, 'owner')    # through the one door, or the docs keep saying John Smith
    return {'ok': True, 'why': f"Connected {address}: {had['inbox']:,} in the inbox, {had['sent']:,} sent. Reading it now."}

# ABOUT YOUR WORK (the owner, 2026-10-15: "a few short question on setup screen to fill out soul.md and job.md (though you can generate
# as much as possible from history) ... we only have repo's in the soul.md not what other corporate system connectors they have for
# non technical people ... forgot to ask for their name").
# ...ONE QUESTION A SCREEN, AND THE JOB READ OUT OF THE MAIL (the owner, 2026-10-16: "about your work is too much on one screen ... let
# them fill out name/org/name of role/ then what they are responsible or job description should be prefilled using ai from their email
# and ask them if it's good description"): name, organisation, title and systems, suggested from the mail; then JOB.md's learned block,
# written with those in hand, shown for the owner to correct. All of it on one page since 2026-12-24 (read_me).
ABOUT_KEY = 'first_run_about'
ABOUT_GROUPS = ('Corporate systems', 'Project management', 'Files & sheets')
# the forty newest mails of a real mailbox were alerts, and the systems came back "SFTP" and "SharePoint" (the owner, 2026-10-16)
ABOUT_SYSTEM = shipped.prompt('firstrun-about')
ABOUT_WANT = {'name': 'about', 'schema': {'type': 'object', 'additionalProperties': False, 'required': ['name', 'org', 'role', 'systems'],
              'properties': {'name': {'type': 'string'}, 'org': {'type': 'string'}, 'role': {'type': 'string'},
                             'systems': {'type': 'array', 'items': {'type': 'string'}}}}}
SIG_MAILS, IN_MAILS = 12, 40            # sent mails whose ends are read for the signature; received mails read for names and systems
SYS_DOMAINS, SYS_TOPICS = 40, 40        # the vendors and the returning subjects the systems are read from


def _mailboxes(store) -> list:
    """The mailboxes connected so far - never a reason for the state itself to fail."""
    from . import histgen
    try: return histgen.mailboxes(store)
    except Exception as e: logger.debug(f'setup: mailboxes not listed - {e}'); return []


def more_connected(store) -> int:
    """Connections switched on beyond the AI, the main source and Taskuary's own Hub - what ticks More connections on the rail, which never
    ticked however many were set up (the owner, 2026-10-16: "why is it still not checked, what checks it?")."""
    from .connectorcatalog import connected
    from .llm import AI_TYPES
    on = [c for c in connected(store, failing=True) if c.get('Type') not in {*AI_TYPES, *GENERIC}]     # signed in, as the card says
    # ...and beyond the MAIN SOURCE, whichever kind it is: every mailbox when there is one, else the first source on the shelf - a
    # monday.com-only home read "More connections: 1 connected" over the one card that was its main source (the owner, 2026-10-21)
    order = source_types()
    srcs = sorted((c for c in on if c['Type'] in order), key=lambda c: (order.index(c['Type']), c['ConnectorId']))
    main = {c['ConnectorId'] for c in srcs if c['Type'] in MAIL_TYPES} or {c['ConnectorId'] for c in srcs[:1]}
    return sum(1 for c in on if c['ConnectorId'] not in main and c['Type'] not in MAIL_TYPES)


# HOW FILES MOVE OR WHERE THEY SIT, NOT A SYSTEM ONE WORKS IN - and Taskuary's own: never offered as "systems you work in" nor
# suggested as the next connection ("SFTP is the best next connection" - the owner, 2026-10-16: "remove this sftp because it can be
# many systems"). Each is still on the Connections page for whoever needs it.
GENERIC = ('sftp', 'smb_file', 'knowledge', 'handbook')


def _offered() -> list:
    from pathlib import Path
    cards = json.loads((Path(__file__).parent / 'connectorcatalog.json').read_text(encoding='utf-8'))['cards']
    return list(dict.fromkeys(c['title'] for c in cards if c.get('group') in ABOUT_GROUPS and c['type'] not in GENERIC))


def _saved(store) -> dict:
    try: a = json.loads(store.get_setting(ABOUT_KEY) or '{}')
    except ValueError: a = {}
    return a if isinstance(a, dict) else {}


def learned_job(store, name: str = 'job') -> str:
    """A doc's learned block as the owner reads it - JOB.md's by default - the provenance line off the top, and his name where the doc has its
    token: "Best, {{owner_first}}" stood on the page he was asked to check."""
    from .histgen import HIST_START, HIST_END
    from .store import render_doc
    doc = store.get_doc(name) or ''
    if HIST_START not in doc or HIST_END not in doc: return ''
    # the provenance line, or the template's "not generated yet" standing alone
    text = re.sub(r'^_[^\n]*_[ \t]*(\n+|$)', '', doc.split(HIST_START, 1)[1].split(HIST_END, 1)[0].strip()).strip()
    return render_doc(text, {**store.owner(), **({'owner': n, 'owner_first': n.split()[0]} if (n := _name(store)) else {})})


def _his(store, text: str) -> str:
    "A draft in his words, as its doc keeps it: marked his, and his name as the token it renders from."
    from datetime import datetime
    from .store import retoken_doc
    return f"_from your mail history, {HIS} {datetime.now().strftime('%Y-%m-%d %H:%M')}_\n\n{retoken_doc(text, _name(store), store.owner().get('owner_email') or '')}"


def about(store) -> dict:
    """What the page shows: his answers, else what the mail says (read_me), and the systems to pick from - a box he emptied stays empty. `reading`:
    {state, why} of that read; `drafts`: each draft's own."""
    a, g, has = _saved(store), guess(store), lambda k: str(store.get_setting(k) or '').strip()
    said = lambda k, kept: kept or ('' if k in a else str(g.get(k) or ''))
    return {'name': _name(store), 'org': said('org', has('owner_company')), 'role': said('role', has('owner_title')),
            'signature': said('signature', has('email_signature')), 'systems': list(a['systems'] if 'systems' in a else g.get('systems') or []),
            'reading': _reading(store), 'progress': _progress(store), 'drafts': drafts(store), 'done': bool(a.get('done')), 'offered': _offered()}


def _name(store) -> str:
    a, o = _saved(store), store.owner()['owner']
    if a.get('name') or ('name' in a and not a.get('done')): return a['name']
    return guess(store).get('name') or ('' if o in ('the owner', '') else o)


def guess(store) -> dict:
    "What the mail says of him - name, organisation, title, signature, systems - until he says it is right: kept apart, never as his answer."
    a = _saved(store)
    return {} if a.get('done') else a.get('guess') or ((_JOB.get(store) or {}).get('you') or {}).get('so_far') or {}


def _reading(store) -> dict:
    st = (_JOB.get(store) or {}).get('you') or {}
    return {'state': st.get('state') or 'none', 'why': st.get('why') or ''}


# ONE LINE THAT COUNTS (the owner, 2026-12-31: "on top show reading x emails .... out of x instead of each page spinning")
def _progress(store) -> dict:
    "What is being read or written for the page now: {text, n, of} - `of` 0 where the server does not say how many, {} with nothing under way."
    from . import histgen, imapmail
    ds = _drafts(store); over = sum(ds[d]['state'] in ('ready', 'empty', 'failed') for d in DRAFTS)
    if ds['you']['state'] != 'running' and not any(ds[d]['state'] == 'running' for d in DRAFTS): return {}
    say = lambda what, n, of: {'text': f'{what}: {n} of {of}', 'n': n, 'of': of}
    if of := histgen.SENT_READ.get('of'): return say('Reading your sent emails', histgen.SENT_READ.get('n') or 0, of)
    if not first_read_done(store):
        got = [list(x) for x in list(imapmail.READING.values())]
        if of := sum(x[1] for x in got): return say('Reading the emails you received', min(of, sum(x[0] for x in got)), of)
        n = len(store.scan_messages(include_body=False))
        return {'text': f'Reading the emails you received: {n} so far' if n else 'Reading your mail', 'n': n, 'of': 0}
    return say('Writing what Taskuary learned, parts ready', over, len(DRAFTS))


# IS THIS YOU?, READ BEHIND THE PAGE (the owner, 2026-12-24, over one question a screen: everything Taskuary worked out on one page, one press). One read
# of the mail for who he is, then the four drafts with that in hand - begun as the page first opens and carried on whether or not he stays on it: he may
# go to his tasks, and the page has it when he comes back. Opened again, or after a restart, only what is missing or failed is asked for - and all of it
# but what he corrected once another source is in (`read`: the sources the guess was read from)
def read_me(store, ans: dict = None) -> dict:
    """`ans`: only what he typed so far - his, kept. -> about(store), with what is still being written."""
    _answer(store, ans or {})
    if _saved(store).get('done'): return about(store)
    ds, here = _drafts(store), sorted(str(x.get('id') or x.get('address') or '').lower() for x in sources(store))
    with _LOCK:
        if ds['you']['state'] == 'running': return about(store)
        g = _saved(store).get('guess') or {}; fresh = bool(g) and bool(set(here) - set(g.get('read') or [])); ask = fresh or not g
        now = {d: job_state(store, d)['state'] for d in DRAFTS}
        docs = [d for d in DRAFTS if ds[d]['state'] == 'none' and now[d] == 'none' or ask and now[d] == 'failed'
                or fresh and now[d] != 'running' and HIS not in (store.get_doc(d) or '')]
        if ask: ds['you'].update(state='running', why='')
    def go():
        out = {}
        try:
            # ...from his Sent folder and the first mail in, not the whole mailbox (the owner, 2026-12-31: "the about you page took 3 minutes"). The systems he
            # works in are read off who writes to him, so they are asked for again once all of it is in
            # ...and HIS OWN LAST FEW MAILS FIRST: they hold how he signs, and with it his name, title and organisation (the owner, 2026-12-31: "It spins for 4 minutes")
            from . import histgen, responder
            if last := histgen.newest_sent(store) if ask else []:
                with _LOCK: ds['you']['so_far'] = {'signature': responder.learn_signature(store, sent=last)}
                out = suggest_about(store, sent=last)
                if out.get('error'): last = []
                else:
                    with _LOCK: ds['you']['so_far'] = out
            if not last: _await_first_read(store, some=True)
            whole = first_read_done(store) and not last
            if not last: out = suggest_about(store)
            if not out.get('error'): _keep(store, guess={**out, 'read': here})
            if docs: learn(store, {}, docs=docs, replace_edits=False)
            if not whole:
                _await_first_read(store); more = suggest_about(store)
                if not more.get('error'): out = {**more, **{k: v for k, v in out.items() if v and k != 'systems'}}; out.pop('error', None); _keep(store, guess={**out, 'read': here})
        except Exception as e: out = {'error': str(e)[:240]}
        # ...last, once the drafts say they are being written: read before that, the page saw nothing under way and stopped looking
        finally:
            with _LOCK: ds['you'].update(state='failed' if out.get('error') else 'ready', why=out.get('error') or '')
    if ask: threading.Thread(target=go, daemon=True, name='setup-read').start()
    elif docs: learn(store, {}, docs=docs, replace_edits=False)
    return about(store)


def about_evidence(store, sent: list = None) -> str:
    """What the prefill reads: the owner's address, the ENDS of their sent mail (the signature), and who writes in - by name - with
    the start of what they wrote. Counts and subject lines alone gave "exact job title not shown in the mail" (2026-10-16)."""
    from . import histgen
    from .channels import _body
    if sent is None: sent = histgen.sent_mail(store, histgen.DAYS)[0]
    # each section is cut to its own size: one 16K cut after 39K of sent-mail endings left the vendors unread (2026-10-16)
    ends = ['\n'.join(l[:160] for l in histgen.cut_quoted(_body(m)).strip().splitlines()[-8:])[-320:] for m in sent[-SIG_MAILS:]]
    from collections import Counter
    from .routing import subject_topic
    window = [m for m in histgen._db_window(store, histgen.DAYS) if m.get('Status') != 'context']
    own = (store.owner().get('owner_email') or '').rsplit('@', 1)[-1].lower()
    # WHO WRITES IN, over the whole window: a vendor's own mail is the surest sign its product is one they work in
    doms, said = Counter(), {}
    for m in window:
        d = (m.get('FromEmail') or '').rsplit('@', 1)[-1].lower()
        if d and d != own: doms[d] += 1; said.setdefault(d, (m.get('FromName') or '', (m.get('Subject') or '')[:60]))
    writers = [f'  {d}: {n} mails - {said[d][0]} "{said[d][1]}"' for d, n in doms.most_common(SYS_DOMAINS)]
    tops = Counter(t for t in (subject_topic(m.get('Subject') or '') for m in window) if t)
    topics = [f'  "{k}": {n}' for k, n in tops.most_common(SYS_TOPICS) if n > 1]
    got = [f"- {m.get('FromName') or ''} <{m.get('FromEmail') or ''}> \"{(m.get('Subject') or '')[:70]}\": "
           f"{' '.join(str(m.get('BodyText') or '').split())[:240]}" for m in window[-IN_MAILS:]]
    if not any(ends) and not got: raise RuntimeError('no mail read yet')
    cut = lambda head, lines, n: (head + '\n' + '\n'.join(lines))[:n] if lines else ''
    return '\n\n'.join(x for x in (f"THE OWNER'S ADDRESS: {store.owner().get('owner_email') or '(unknown)'}",
                                   cut('ENDS OF MAIL THE OWNER SENT (their signature is usually here):', ['\n---\n'.join(e for e in ends if e)] if any(ends) else [], 4000),
                                   cut('WHO WRITES IN, besides their own organisation (domain: mails - a sender "a subject"):', writers, 5000),
                                   cut('SUBJECTS THAT RETURN (subject: mails):', topics, 3000),
                                   cut('THE NEWEST MAIL THEY RECEIVED (sender, subject: how it starts):', got, 4000)) if x)


def suggest_about(store, sent: list = None) -> dict:
    """The mail's own answer to name, organisation, title and systems - {'error'} when it cannot, and the questions still work. `sent`: from these alone."""
    from . import llm as llm_mod
    try:
        ans = llm_mod.ask_json(llm_mod.build_llm(store, job='summary'), ABOUT_SYSTEM, f"SYSTEMS OFFERED: {', '.join(_offered())}\n\n{about_evidence(store, sent)}",
                               want=ABOUT_WANT, max_tokens=1200)
        d = ans.data if isinstance(ans.data, dict) else None
        if not d: return {'error': f"couldn't read a suggestion from your mail ({ans.error or 'no answer'})"}
        from .responder import learn_signature
        try: sig = learn_signature(store, sent=sent)
        except Exception: sig = ''
        return {**{k: str(d.get(k) or '').strip() for k in ('name', 'org', 'role')}, 'signature': sig,
                'systems': list(dict.fromkeys(str(x).strip() for x in (d.get('systems') or []) if str(x).strip()))[:12]}
    except Exception as e: return {'error': str(e)[:240]}


def _block(doc: str, title: str, key: str, body: str, before: str = '') -> str:
    """A section the setup owns, between markers: replaced in place when it is there, added (before `before`) when it is not -
    the owner's own lines outside the markers always survive."""
    start, end = f'<!-- {key}:start -->', f'<!-- {key}:end -->'
    blk = f'{start}\n{body}\n{end}'
    if start in doc and end in doc: return doc[:doc.index(start)] + blk + doc[doc.index(end) + len(end):]
    head = f'## {title}'
    if head in doc:
        at = doc.index(head)
        i = doc.index('\n', at) + 1 if '\n' in doc[at:] else len(doc)
        rest = re.sub(r'^- \(Write it here[^\n]*\n?', '', doc[i:].lstrip('\n'))        # the template's own placeholder line
        return doc[:i] + blk + '\n\n' + rest
    sec = f'{head}\n{blk}\n\n'
    i = doc.find(before) if before else -1
    return doc[:i] + sec + doc[i:] if i >= 0 else doc.rstrip() + '\n\n' + sec


def _keep(store, **kv):
    with _KEPT: store.set_setting(ABOUT_KEY, json.dumps({**_saved(store), **kv}), 'owner')       # ...the mail's read and what he typed both write here


def _answer(store, ans: dict):
    """What he typed, kept as it is said and where each is read: the name everywhere, title and organisation where About you keeps them. Only what `ans`
    names - None is a box he never touched - and one he emptied is his answer too: the mail's guess does not come back over it."""
    from . import store as store_mod
    a = {k: str(ans[k]).strip() for k in ('name', 'org', 'role', 'signature') if ans.get(k) is not None}
    if ans.get('systems') is not None: a['systems'] = list(dict.fromkeys(str(x).strip() for x in ans['systems'] if str(x).strip()))
    # ...and again when the name is unchanged but the docs still name the template: a name saved some other way never reached them
    if a.get('name') and (a['name'] != store.owner()['owner'] or store_mod.docs_hold_template_owner(store)):
        store_mod.set_owner(store, a['name'], None, 'owner')
    # ...the signature as he checked it: the one block under every email (responder.signed)
    for k, name in (('org', 'owner_company'), ('role', 'owner_title'), ('signature', 'email_signature')):
        if k in a and a[k] != (store.get_setting(name) or ''): store.set_setting(name, a[k], 'owner')
    if a: _keep(store, **a)


# THE DRAFTS BEING WRITTEN, per store (a test's store is not the app's): JOB.md, STYLE.md and SOUL.md, each its own setup screen that
# waits on it and shows what came back. STYLE.md was written silently behind the job and its failure only logged (the owner,
# 2026-10-20: "make it visible here"). One queue, one at a time, in this order - who you are reads the job written before it.
DRAFTS = ('job', 'workstreams', 'style', 'soul')
# ...and WHAT YOU WORK ON (the owner, 2026-11-01: a one-screen "Here's what I think you work on" at first setup): six months of the mail
# grouped into workstreams (wsboot.propose), its text the proposals as JSON - the screen renames, marks personal, or leaves one out.
# It sits under the job description, on the one page he answers (read_me)
# ...kept by the store ITSELF, and gone with it: keyed by id(store), a store made where a dead one had been read that one's drafts - a new
# home's job "failed" before anything had asked for it
_JOB, _LOCK, _KEPT = weakref.WeakKeyDictionary(), threading.Lock(), threading.Lock()


def _drafts(store) -> dict:
    return _JOB.setdefault(store, {**{d: {'state': 'none', 'why': '', 'again': False} for d in DRAFTS}, 'you': {'state': 'none', 'why': ''}, '_q': [], '_on': 0})


def learn(store, ans: dict, wait: bool = False, docs=DRAFTS, *, replace_edits=True):
    """Who they are saved, then each of `docs` written from the mail with that in hand - a minute or two each, off the request. Asked
    again while one is written (Back, a new title, a mailbox added), it is written once more when it ends, with the newest answers."""
    _answer(store, ans)
    ds = _drafts(store)
    with _LOCK:
        for d in (d for d in DRAFTS if d in docs):
            if not replace_edits and d != 'workstreams' and HIS in (store.get_doc(d) or ''): continue
            ds[d].pop('edited', None)                                    # Write it again permits a new draft
            if d in ds['_q']: continue                                   # waiting its turn: it reads the newest answers anyway
            if ds[d]['state'] == 'running': ds[d]['again'] = True
            else: ds[d].update(state='running', why='', again=False); ds['_q'].append(d)
        # SIDE BY SIDE (2026-12-22: setup stood on "being written" for half an hour - four drafts one after another, each behind a slow AI)
        n = max(0, 1 - ds['_on'] if wait else min(LANES - ds['_on'], len(ds['_q']))); ds['_on'] += n
    def go():
        from . import histgen
        while True:
            with _LOCK:
                # ...but who you are reads the job, so it is taken once that is written: by the lane that wrote it, which looks again as it ends
                d = next((d for d in ds['_q'] if d != 'soul' or ds['job']['state'] != 'running'), None)
                if d is None: ds['_on'] -= 1; return
                ds['_q'].remove(d)
            st = ds[d]
            # ...how he writes is read from his Sent folder alone: the others wait for what he received
            # ...and his job from the first of it: his Sent folder says most of that
            if d != 'style':
                try: _await_first_read(store, some=d in ('job', 'soul'))
                except Exception: logger.warning('Setup could not check sync status. Using available history.')

            def write(st_store, name, body, actor):
                with _LOCK:
                    if not st.get('edited'):
                        histgen.put_learned(st_store, name, body, actor)

            why, empty = '', False
            try:
                if d == 'workstreams': _propose(store)
                else: histgen.generate(store, d, write=write)
            except _NoWorkstreams as e:
                empty, why = True, str(e)
            except histgen.NoSentExamples as e:
                logger.info(f'setup: {d} found nothing to learn from')
                empty = bool(_mailboxes(store))
                why = f'{e} Or write this yourself, or leave it blank.' if empty else str(e)
            except Exception as e:
                logger.info(f'setup: {d} not learned from the mail - {e}'); why = _unread(store, e)
            with _LOCK:
                if st.pop('edited', False): why = ''
                if st['again']:
                    st.update(state='running', again=False); ds['_q'].append(d)
                else:
                    st.update(state=('empty' if empty else 'failed') if why else 'ready', why=why)
    if wait and n: go()
    elif not wait:
        for _ in range(n): threading.Thread(target=go, daemon=True, name='setup-learn').start()


# THE DRAFTS START ONCE THE FIRST READ IS IN (2026-11-20): written before it, "What you work on" failed in red ("your mail did not show
# separate workstreams yet") while that read was still running - a failure said before anything had failed. Until then each draft is
# running, and the page says only that. The wait ends when every source card has been read through or has failed, or after FIRST_WAIT - two
# minutes, then they are written from what is in so far: at fifteen a big mailbox held the page, with nothing on it to press
FIRST_WAIT, FIRST_TICK, LANES = 2 * 60, 3.0, 3


def first_read_done(store) -> bool:
    """Every source card switched on has been read through once - or says why it could not be (LastError on its card)."""
    from . import channels
    cards = [c for c in store.list_connectors() if c.get('Active') and c['Type'] in source_types()]
    return all(c.get('LastError') or not channels.reads_back(store, c) for c in cards)


def _some_read(store) -> bool:
    "Enough has come in to say who he is and who writes to him: IN_MAILS received."
    since = (datetime.now() - timedelta(days=90)).strftime('%Y-%m-%d %H:%M:%S')
    return sum(m.get('Status') != 'context' for m in store.scan_messages(since=since, include_body=False)) >= IN_MAILS


def _await_first_read(store, some: bool = False):
    t0 = time.monotonic()
    while not first_read_done(store) and not (some and _some_read(store)) and time.monotonic() - t0 < FIRST_WAIT: time.sleep(FIRST_TICK)


# A MAILBOX CONNECTED BUT NOT READ is not "connect a mailbox" (the setup sweep, 2026-10-28): histgen finds no history until the first sync
# lands, and the screen told an owner who had just connected one to go and connect one. Past the wait above, its read did not land: why,
# and where it is fixed
FIRST_READ = "Your mail has not been read yet - its card on Connections says why. Fix it there, then press Write it again."


def _unread(store, e) -> str:
    why = str(e)[:240]
    if 'connect a mailbox' not in why: return why
    try:
        if not (boxes := sources(store)): return why
        if not first_read_done(store) or _mail_why(store): return FIRST_READ
        return f"no mail to learn it from came back from {' and '.join(b['address'] for b in boxes[:3])}"
    except Exception: return why


class _NoWorkstreams(RuntimeError):
    pass


def _propose(store):
    from . import wsboot
    from .llm import build_llm
    llm = build_llm(store, job='summary')
    if not llm:
        from . import words
        raise RuntimeError(f"no active AI connector - set one up under {words.name('ai')}")
    if not wsboot.propose(store, llm) and not wsboot.proposals(store):
        raise _NoWorkstreams('Your mail did not show separate workstreams yet.')


def workstreams_page(store) -> dict:
    """About you's list of what you work on - {state, why, text}: the kept ones ticked, any the mail proposed and nobody answered
    unticked, as the setup screen's rows. Running or failed while setup's grouping is."""
    from . import workstreams as W, wsboot
    st = (_JOB.get(store) or {}).get('workstreams') or {}
    if st.get('state') in ('running', 'failed', 'empty'): return {'state': st['state'], 'why': st.get('why') or '', 'text': ''}
    # ...each profile with what is its own, once there are two (the owner, 2026-11-26): its accounts and what was learned under it
    own = lambda w: {'accounts': W.accounts(store, w['slug']), 'memories': W.memories(store, w['slug'])} if W.shown(store) else {}
    rows = [{'slug': w['slug'], 'name': w['name'], 'about': w['about'], 'personal': w['personal'], 'section': _sec(W.section(store, w['slug'])), 'kept': True,
             **own(w)} for w in W.streams(store)]
    rows += [{**{k: p[k] for k in ('slug', 'name', 'about', 'personal', 'section')}, 'kept': False, 'keep': False} for p in wsboot.proposals(store)]
    return {'state': 'ready' if rows else 'none', 'why': '', 'text': json.dumps(rows) if rows else ''}


def answer_workstreams(store, items: list, actor: str = 'owner') -> dict:
    """About you's answer, only the rows changed: kept, renamed, Personal as setup's screen (wsboot.confirm) - but a kept one unticked
    here is put back among the unanswered, never deleted, so ticking it again brings it back with everything it was placed by."""
    from . import workstreams as W, wsboot
    xs = {w['slug']: w for w in W.streams(store, True)}
    got = [i for i in items or [] if isinstance(i, dict) and i.get('slug') in xs]
    put_by = {i['slug'] for i in got if i.get('keep') is False and xs[i['slug']]['status'] != 'proposed'}
    if put_by: W.save(store, [{**w, 'status': 'proposed'} if w['slug'] in put_by else w for w in W.streams(store, True)], actor)
    wsboot.confirm(store, [i for i in got if i['slug'] not in put_by], actor)
    return workstreams_page(store)


# a kept one's section as JOB.md has it, under its "### name" heading - the row already shows the name in its box
def _sec(s: str) -> str: return re.sub(r'^### [^\n]*\n?', '', s or '').strip()


def _ws_text(store) -> str:
    """The workstreams screen's draft: the proposals and the ones already kept, as JSON [{slug, name, about, personal, section, kept}]."""
    from . import workstreams as W, wsboot
    rows = [{**{k: p[k] for k in ('slug', 'name', 'about', 'personal', 'section')}, 'kept': False} for p in wsboot.proposals(store)]
    rows += [{'slug': w['slug'], 'name': w['name'], 'about': w['about'], 'personal': w['personal'], 'section': _sec(W.section(store, w['slug'])), 'kept': True}
             for w in W.streams(store)]
    return json.dumps(rows) if rows else ''


def job_state(store, name: str = 'job') -> dict:
    """{state: none|running|ready|failed, why, text} - one draft as its setup screen shows it."""
    st = (_JOB.get(store) or {}).get(name) or {}
    if st.get('state') in ('running', 'failed', 'empty'): return {'state': st['state'], 'why': st.get('why') or '', 'text': ''}
    text = _ws_text(store) if name == 'workstreams' else learned_job(store, name)
    answered = name != 'workstreams' and HIS in (store.get_doc(name) or '')
    return {'state': 'ready' if text or answered else 'none', 'why': '', 'text': text}


def drafts(store) -> dict:
    """Every draft's state: {job, workstreams, style, soul}."""
    return {d: job_state(store, d) for d in DRAFTS}


HIS = 'corrected by you at setup'        # ...on a draft he changed: another source connected writes the others again, never this one
def accept(store, name: str, text: str | None) -> dict:
    """A draft as the owner left it at setup, into its doc's learned block - only when they changed it: the one written stays as it is."""
    from . import histgen
    if name not in DRAFTS: raise ValueError(f'no setup draft called {name}')
    if name == 'workstreams':           # the screen's answer: [{slug, name, personal, keep}] - kept ones go live, their sections into JOB.md
        from . import wsboot
        try: items = json.loads(text or '[]') or []
        except ValueError: raise ValueError('the workstreams answer is not a list')
        wsboot.confirm(store, [i for i in items if isinstance(i, dict)], 'owner')
        return job_state(store, name)
    if text is None: return job_state(store, name)
    said = text.strip()
    with _LOCK:
        st = _drafts(store)[name]
        if st['state'] == 'running': st.update(edited=True, again=False)
        elif st['state'] == 'failed': st.update(state='ready', why='')
        doc = store.get_doc(name) or ''
        if said != learned_job(store, name) or (not said and HIS not in doc):
            histgen.put_learned(store, name, _his(store, said), 'owner')
    return job_state(store, name)


def save_about(store, ans: dict) -> dict:
    """LOOKS RIGHT: every answer his from now on - the systems into SOUL.md; title and organisation into JOB.md; the job description as he left it into
    JOB.md's learned block; the name everywhere."""
    said = ans.get('job')
    # Compare before the name moves, which can rewrite names in the draft.
    changed_job = said is not None and (not said.strip() or said.strip() != learned_job(store))
    _answer(store, ans)
    a = about(store)
    soul = store.get_doc('soul') or ''
    systems = '\n'.join(f'- {x}' for x in a['systems']) or '_(none named yet)_'
    store.save_doc('soul', _block(soul, 'Systems I work in', 'systems', systems + '\n\nThe software the work happens in - a mail about '
                                  'one of these is about real work, even when Taskuary has no connection to it.', '## Connected systems'), 'owner')
    lines = [f'- **My role:** {a["role"]}' if a['role'] else '', f'- **My organisation:** {a["org"]}' if a['org'] else '']
    with _LOCK:
        job = _block(store.get_doc('job') or '## The job\n', 'The job', 'about', '\n'.join(l for l in lines if l) or '_(skipped at setup)_')
        store.save_doc('job', job, 'owner')
    if changed_job: accept(store, 'job', said)
    for d in ('style', 'soul'):
        if ans.get(d) is not None: accept(store, d, ans[d])
    store.set_setting(ABOUT_KEY, json.dumps({**{k: a[k] for k in ('name', 'org', 'role', 'systems')}, 'done': True}), 'owner')
    return about(store)


def unfinished(store) -> str:
    """Why setup cannot finish yet, in a sentence - '' when it can. The AI and the mail come first: About your work saved from the
    rail closed setup on a day with no AI and no mailbox, under "Setup complete" (the non-coder audit, 2026-10-17). One already
    finished and reopened to change something can always go back to its day."""
    if dismissed(store): return ''
    st = state(store)
    return {'ai': 'Pick an AI that works first - setup finishes once it is sorting what comes in.',
            'email': 'Connect your main source first - your email, chat or task system; setup finishes once your work is coming in.'}.get(st['step'], '') or (
        '' if not st['wall'] or st['wall'].get('walled') else 'Keep your passwords safe first - press Set up on that step. Your AI starts working for you once it is done.')


def finish(store):
    """The owner pressed Finish setup (or walked into the tasks): the canvas is the day from now on, until Setup reopens it. A pick
    that failed on the way is done with too - it stood over "Your AI is X" on the Advisor's line long after (2026-10-17)."""
    set_dismissed(store, True); store.set_setting(FIX, '', 'owner')


def settle_existing(store):
    """Once, at start: an install that was already working before the finish button existed is finished; a new one is not."""
    if dismissed(store) or store.get_setting(DISMISSED) is not None: return
    store.set_setting(DISMISSED, '1' if state(store).get('step') == 'done' else '0', 'system')


ABOUT_OFFERED = 'first_run_about_offered'

def offer_about(store):
    """Once, at start: an install settled as finished before About your work existed never saw the questions - setup reopens on
    them once (the owner, 2026-10-16: "on startup i still don't see ... the survey questions")."""
    if store.get_setting(ABOUT_OFFERED) is not None or _saved(store).get('done'): return
    store.set_setting(ABOUT_OFFERED, '1', 'system')
    if dismissed(store): set_dismissed(store, False, 'upgrade')


# THE MORNING DIGEST ON THE FIRST DAY (the owner, 2026-10-15: "on first startup it should show the full card ... run morning digest -
# say running in not yet processed"): a fresh install no longer gets the report (store.RETIRED_SEEDS, 2026-09-23), so the opener had
# nothing to say about it. Finishing setup makes it - once: deleted later it stays deleted, the sentinel the old seed kept - and writes
# the first one as soon as the mail is sorted; until then the opener says it waits for that (since.digest's `waiting`).
DIGEST_SEEDED, DIGEST_WAIT = 'digest_report_seeded', 600       # seconds the first digest waits on the mail before it writes anyway
_DIGEST_QUEUED = set()


def ensure_digest(store):
    """The Morning digest report's id - made here when this install never had one, None when its owner deleted it."""
    from .digest import PROMPT
    from .reports import is_digest
    cfg = lambda s: (lambda t: json.loads(t) if t else {})(s.get('ConfigJson') or '')
    sid = next((s['SourceId'] for s in store.list_sources() if s.get('Channel') == 'report' and is_digest(cfg(s))), None)
    if sid or store.get_setting(DIGEST_SEEDED) is not None: return sid
    # Owner 'template', as the seed wrote it: the prompt heal keeps an unedited prompt current (store.RETIRED_SEEDS names this row)
    sid = store.save_source({'Channel': 'report', 'Address': 'Morning digest', 'Owner': 'template', 'Active': 1,
                             'ConfigJson': json.dumps({'type': 'digest', 'title': 'Morning digest', 'days': 1, 'daily_at': '08:00',
                                                       'on_startup': True, 'once_per_day': True, 'ai_prompt': PROMPT})}, 'template')
    store.set_setting(DIGEST_SEEDED, '1', 'template')
    return sid


def first_digest(store, run, wait: float = DIGEST_WAIT, tick: float = 2.0):
    """Finish setup: today's digest, written in the background once the mail is read and sorted. `run(src)` is the one road a
    report runs on (server: reports.run_one); nothing is started when one was written today or the report was deleted."""
    import time
    from datetime import datetime
    from . import welcome
    sid = ensure_digest(store)
    if not sid or sid in _DIGEST_QUEUED: return sid
    last = next((r for r in store.report_runs(sid, 5) if not r.get('failed') and r.get('messageId')), None)
    if last and str(last.get('at') or '')[:10] == datetime.now().strftime('%Y-%m-%d'): return sid
    _DIGEST_QUEUED.add(sid)
    def go():
        try:
            end = time.time() + wait
            while time.time() < end and (welcome.mail_reading() or _sorting(store)): time.sleep(tick)
            run(store.get_source(sid))
        except Exception as e: logger.warning(f'setup: the first Morning digest did not run - {e}')
        finally: _DIGEST_QUEUED.discard(sid)
    threading.Thread(target=go, daemon=True).start()
    return sid


def digest_waiting(store, sid) -> int | None:
    """Queued by Finish and not running yet: how many mails it waits on (0 = about to write); None when it is not queued."""
    from . import reports
    return _sorting(store) if sid in _DIGEST_QUEUED and sid not in reports._RUNNING else None
