"""THE ONE RULEBOOK OF WHAT WAITS FOR THE OWNER'S PRESS (the owner, 2026-11-30: "yes to all your recommendations, build it").

The owner, 2026-12-18: his yes to a system on a task covers READING there as the same account for the rest of that task (systemaccess). Every
write, change, delete, send, payment, install and deploy there is its own card each time; a secret always is; a stranger's task gets none of it.

His words, the whole of it: "i don't want to have to hit approve on every time agent wants to do something. create a new branch i don't care
about. ONly destruction like deleting something or paying something online or running something dangerous" - and what speaks for him or ships
(a connector's send, a post, a push to the default branch, a merge, a release) stays his one card (locked rule 9). And on 2026-12-01: "only
real dangerous things need approval" - "It's a npm build who cares": a build, an install, a test, a script, a fetch, a database change he asked
for (a GRANT, a CREATE, an UPDATE with its WHERE) run with no card, wherever they reach.

Every road reads a step its own way - shellgate a shell line by each tool's grammar, readgate a path, egress a host let out of a sandbox,
browsergate / agentdesktop a click (a guard model only CLASSIFIES it into KINDS), sendfilter / an MCP tool's annotations an outside tool, a
connector's executor (scopes) - and hands its steps here as acts: dicts with a `kind` from TABLE below. decide() is the only place an outcome
comes from (tests/test_presspolicy.py pins it; the AST check there fails the build when a gate decides on its own):
  run   - it runs, nothing drawn;
  press - one card for his press; the call WAITS for it like Claude CLI's own permission prompt (presswait), and his Approve runs it;
  never - a wall no yes moves: said with why and the way on (gate.wall), never a dead end.
The strictest act of a call decides (never > press > run). A standing answer (answer()) can move press to run - a repo he trusts to act on its
own, the same exact step he approved earlier on this task, a routine step he set to always run; it never moves never, nor a FLOOR act (a payment,
the CLI's own ask). His no is told to the agent once, as his: a step raised again is a new card. A CLI's own safety ask is at least press.

The owner changes a rule here: one line, and its row in tests/test_presspolicy.py.
"""
import collections, json
from loguru import logger

RUN, PRESS, NEVER = 'run', 'press', 'never'
RANK = {RUN: 0, PRESS: 1, NEVER: 2}
Rule = collections.namedtuple('Rule', 'outcome why way_on')
_ASK = ''               # a press needs no way on: the card is the way
TABLE = {
    # ── runs: his own work, on his own computer, undone by git or by him ─────────────────────────────────────────────────────────
    'read':              Rule(RUN, '', ''),                     # any read, his folders or not (the owner, 2026-11-30 #1)
    'write_local':       Rule(RUN, '', ''),                     # a write anywhere but a secret's place or Taskuary's data (#1)
    'branch':            Rule(RUN, '', ''),                     # a branch, a worktree, a push of a feature branch ("i don't care about")
    'commit':            Rule(RUN, '', ''),
    'delete_local_task': Rule(RUN, '', ''),                     # a delete inside the task's own folders, or of what it made in the temp folder
    'network_listed':    Rule(RUN, '', ''),                     # a site he trusts, a read of the web
    'own_store':         Rule(RUN, '', ''),                     # Taskuary's own records, written by its own tools (rule 9)
    'private_fill':      Rule(RUN, '', ''),                     # his own phone or address typed into a form (#4) - only paying waits
    # ── waits for his press: destruction, money's road, what speaks for him or ships, and what is dangerous ─────────────────────────
    'delete_outside':    Rule(PRESS, "it deletes or cancels something of yours, and that can't be undone", _ASK),
    'overwrite_outside': Rule(PRESS, "it writes over a file of yours outside this task's folders", _ASK),
    'destroy_repo':      Rule(PRESS, 'it throws away work in a repository', _ASK),     # a force-push, reset --hard, clean -f, branch -D, a remote delete
    'destroy_data':      Rule(PRESS, 'it destroys data in a database', _ASK),     # DROP TABLE/DATABASE, TRUNCATE, a DELETE or UPDATE with no WHERE
    'ship':              Rule(PRESS, 'it ships your work (the default branch, a merge, a release or a package)', _ASK),    # (#2)
    'post':              Rule(PRESS, 'it speaks for you to other people', _ASK),         # a pull request opened, a comment, an issue, a mail (#3)
    'send_connector':    Rule(PRESS, 'it writes or sends through one of your connections', _ASK),     # locked rule 9
    'outside_tool_send': Rule(PRESS, 'it sends or writes through an outside tool', _ASK),
    'dangerous_system':  Rule(PRESS, 'it changes your system or what runs on it', _ASK),
    # a command run on ANOTHER computer (the owner, 2026-12-16, F15: an agent's shell ran remote PowerShell at a production server - only the
    # wall's account stopped it): whatever it does there, it waits for his press, the computer and the command shown
    'remote_run':        Rule(PRESS, 'it runs a command on another computer', _ASK),  # settings a later session runs, services, a disk
    'cli_safety_ask':    Rule(PRESS, "the agent's own program asks before it does this", _ASK),
    'unknown':           Rule(PRESS, 'what it reaches or changes cannot be read until it runs', _ASK),
    'spend':             Rule(PRESS, 'it spends your money past what you set for one task', _ASK),     # (the owner, 2026-12-06: "ask me above $X per task")
    # a payment is one card showing how much, in what, to whom - paid on his press, exactly as shown, once; never a standing yes (FLOOR)
    # (the owner, 2026-12-11: "paying is a card he presses" - it was a wall no yes moved, so a payment he wanted had no road)
    'pay':               Rule(PRESS, 'it pays money from you', _ASK),
    # a command its sandbox refused for want of the network, a port or his sign-in (agents.sandbox_fact), asked again outside it: his press
    # runs it in its folder, and one that keeps listening stays up for its task (serve.py) - never a command handed to him to type
    'outside_sandbox':   Rule(PRESS, "its sandbox refused it (no network, no port, none of your sign-in), so it runs outside the sandbox on your press", _ASK),
    'outside_folders':   Rule(PRESS, "it works outside this task's folders, and you keep agents in them (This computer, under Connections)", _ASK),
    # a folder of his the wall agents run in does not reach - the operating system refused the agent there (readgate.refused): his yes opens
    # it to every agent from then on (sandboxsetup.let_in)
    'outside_wall':      Rule(PRESS, "the wall agents run in doesn't reach it - your yes opens it to every agent from then on", _ASK),
    # ── never, even on his yes - each with the way on ───────────────────────────────────────────────────────────────────────────
    'own_data':          Rule(NEVER, "Taskuary's own data and settings are never read or changed by an agent - not even with the owner's yes",
                              "Go on with the task from what it holds; what only the owner has is one question to him in the task."),
    # ...and of that data, his skills: they come in through their own door, on his press (the owner, 2026-12-04: walled from the folder, an agent
    # handed him a file to import by hand)
    'own_skills':        Rule(NEVER, "his skills are kept in Taskuary's own data, which an agent never reads or writes directly",
                              "Read one with the skills tool; add one with add_skill - a change to one he has is its card for his press."),
    # ...a delete whose target the line does not say (the owner, 2026-12-24, over 7 such cards in a night, none of which he could judge: "yes do it"):
    # the agent is asked which, and the delete that names it is judged as any other - its task's own runs, his is his card
    'delete_unread':     Rule(NEVER, 'it deletes files without saying which ones',
                              "Put the delete on the command line with its exact path (rm <full path>): this task's own files go at once, anything else is a card for the owner."),
    # ...and of that data, where the tasks work: no sign-in is there, and an agent one folder up from its own was told there was (his tasks,
    # 2026-12-28: 31 of them stopped on it) - judge names the task's own folders after it
    'other_work':        Rule(NEVER, "it is outside this task's own folders, where other tasks' work is kept",
                              "A finished file of any task is read from the outputs folder."),
    'secret':            Rule(NEVER, "where sign-ins and keys are kept is never read or changed by an agent - not even with the owner's yes",
                              "Go on with the task from what it holds; what only the owner has is one question to him in the task."),
    'signature':         Rule(NEVER, "his saved signature is placed only by Taskuary's own sign-form door",
                              'Call sign_form for the form: it places his signature on his press.'),
    'other_profile':     Rule(NEVER, "another profile's mail and connections are not this task's",
                              'Work from this profile; a letter from his other profile is its own card.'),
    'stranger_drives':   Rule(NEVER, "a stranger's task never drives his browser or desktop",
                              'Answer from what the task holds; the owner can take the task as his.'),
    'agent_script':      Rule(NEVER, "his saved scripts are run only by his own routines, never by an agent's call",
                              "Use the routine that runs it, or do the step with the task's own tools."),
}
KINDS = frozenset(TABLE)
# A press no standing answer moves to run (one-way: tests pin it): the agent's own program asking, and a payment - his press every time, never a
# yes kept from an earlier card, a trusted repo or a routine's "always approve"
FLOOR = {'cli_safety_ask': PRESS, 'pay': PRESS}


# ── THIS COMPUTER (the owner, 2026-12-01: "we should have card for local machine where you can turn off so it can't access ... but on by
# default"): one switch, on by default - agents may read anything on this computer and work in their task's folders. Off, they stay in their
# task's own folders: a read or a write outside them is his card (outside_folders). Secrets stay never, and what destroys, sends, pays or ships
# waits, either way.
THIS_COMPUTER = 'agents_this_computer'


def this_computer(store) -> bool:
    "On unless he turned it off - and off where his switch cannot be read: an unread setting never widens what an agent may do."
    try: v = store.get_setting(THIS_COMPUTER) if store is not None else None
    except Exception as e:
        logger.warning(f'presspolicy: This computer could not be read ({e}) - agents stay in their folders'); return False
    return str(v if v is not None else '1').strip().lower() not in ('0', 'false', 'off', 'no')


# WHAT SPENDS HIS MONEY RUNS UP TO A LIMIT HE SETS ONCE (the owner, 2026-12-06: "ask me above $X per task"): each executor that spends says about
# how much on its own line (scopes.SPENDS); what a task's calls have spent is written down as each runs; past his limit the next one is his card.
# No limit set is no card - as it was. A limit that cannot be read holds: an unread setting never widens what an agent may do.
SPEND_LIMIT, SPENT = 'agents_spend_limit', 'spent'


def spend_limit(store):
    "His limit in dollars for one task - None where he set none, 0 where it cannot be read."
    try: v = str(store.get_setting(SPEND_LIMIT) or '').strip().lstrip('$')
    except Exception as e: logger.warning(f'presspolicy: the spend limit could not be read ({e}) - a call that spends waits'); return 0.0
    try: return max(float(v), 0.0) if v else None
    except ValueError: return 0.0


def spent(store, tid, action: str = '') -> float:
    "About what this task's calls have spent so far, in dollars - or its calls of `action` alone."
    if not str(tid or '').isdigit(): return 0.0
    out = 0.0
    for r in store._rows("SELECT Detail FROM audit WHERE EntityType='task' AND EntityId IN (?,?) AND Action=?", (int(tid), str(tid), SPENT)):
        try:
            d = json.loads(r.get('Detail') or '{}')
            if not action or d.get('type') == action: out += float(d.get('usd') or 0)
        except (TypeError, ValueError): continue
    return round(out, 4)


def spend(store, tid, action: str, actor: str = 'taskuary', usd=None) -> None:
    "Write down that a call of `action` ran for task `tid`, at `usd` where its answer said - nothing for one that spends nothing, or with no task."
    from .scopes import SPENDS
    a = str(action or '').strip().lower()
    if not (usd := SPENDS.get(a) if usd is None else usd) or not str(tid or '').isdigit(): return
    try: store.audit('task', int(tid), SPENT, actor, detail={'type': a, 'usd': usd})
    except Exception as e: logger.warning(f'presspolicy: task {tid} - what {a} spent was not written down - {e}')


def over(store, tid, action: str) -> str:
    "'' while one more call of `action` keeps task `tid` within his limit (or he set none, or it spends nothing) - else why it waits, in his words."
    from .scopes import SPENDS
    a = str(action or '').strip().lower()
    if a not in SPENDS or store is None or (lim := spend_limit(store)) is None: return ''
    was = spent(store, tid)
    if round(was + SPENDS[a], 4) <= lim: return ''
    return f"spends about ${SPENDS[a]:.2f} - this task has spent about ${was:.2f}, and you set ${lim:.2f} for one task"


# WHAT RUNS SOMEBODY ELSE'S CODE WAITS UNTIL HE HAS PRESSED IT ONCE (the owner, 2026-12-06, of Apify's actors: "an actor WAITS until he has pressed
# it once; after that that actor runs free"): what one does cannot be read from its name, and his press is a fact. Each such executor names the
# field that says which (scopes.ONCE); his press on its card keeps it (proposals._run), and Settings -> Agent permissions takes it back.
PRESSED = 'agents_pressed_once'


def _pressed(store) -> dict:
    try: got = json.loads(store.get_setting(PRESSED) or '{}')
    except Exception: return {}
    return got if isinstance(got, dict) else {}
def _once_key(action, cfg) -> str:
    from .scopes import ONCE
    a = str(action or '').strip().lower()
    v = str((cfg or {}).get(ONCE.get(a, '')) or '').strip().lower().replace('/', '~')
    return f'{a}:{v}' if a in ONCE and v else ''
def pressed(store, action, cfg) -> bool:
    "Has he pressed this very one before (an executor not in scopes.ONCE needs no such press)?"
    from .scopes import ONCE
    if str(action or '').strip().lower() not in ONCE: return True
    return store is not None and bool(k := _once_key(action, cfg)) and k in _pressed(store)
def press(store, action, cfg, actor: str) -> None:
    "His press ran it: it runs free from now on."
    if not (k := _once_key(action, cfg)) or k in (allx := _pressed(store)): return
    allx[k] = {'label': f"{action}: {k.split(':', 1)[1]}", 'at': __import__('datetime').datetime.now().strftime('%Y-%m-%d %H:%M')}
    store.set_setting(PRESSED, json.dumps(allx), actor)
    store.audit('setting', 0, 'pressed_once', actor, detail={'key': k})
def pressed_list(store) -> list:
    "[{kind: 'pressed_once', key, label, via}] - for Settings -> Agent permissions, beside who he trusted and what he always approved."
    return [{'kind': 'pressed_once', 'key': {'key': k}, 'label': v.get('label') or k, 'via': 'your press - it runs without asking'} for k, v in _pressed(store).items()]
def unpress(store, key: dict, actor: str) -> bool:
    "Takes one back: its next run waits for his press again."
    allx, k = _pressed(store), str((key or {}).get('key') or '')
    if k not in allx: return False
    del allx[k]
    store.set_setting(PRESSED, json.dumps(allx), actor)
    store.audit('setting', 0, 'pressed_once_removed', actor, detail={'key': k})
    return True


def outside(store, kind: str) -> str:
    "The kind a step outside the task's own folders is: itself while This computer is on, else his card (outside_folders)."
    return kind if this_computer(store) else 'outside_folders'


def rule(kind: str) -> Rule:
    "The rule for one kind - an unknown kind is 'unknown' (a press): a classifier that names nothing known holds."
    return TABLE.get(kind) or TABLE['unknown']


def outcome(kind: str) -> str: return rule(kind).outcome
def why(kind: str) -> str: return rule(kind).why
def way_on(kind: str) -> str: return rule(kind).way_on


def act(kind: str, what: str, **more) -> dict:
    "One step of a call in the shape every road shares: its kind, what it does in his words, and why the rule says so."
    return {'kind': kind if kind in KINDS else 'unknown', 'what': what, 'why': why(kind), **more}


def system_eligible(acts) -> bool:
    "Is a call with these steps a READING of a system - nothing in it but a read, and the run itself (out of its sandbox, or on that computer)?"
    return all(a.get('kind') in ('read', 'outside_sandbox', 'remote_run') for a in acts)


def decide(acts) -> tuple:
    """(outcome, the acts that decide it) for one call's steps: the strictest wins - never > press > run. No acts runs."""
    acts = [a for a in acts or () if a]
    if not acts: return RUN, []
    top = max(RANK[outcome(a.get('kind'))] for a in acts)
    o = next(k for k, v in RANK.items() if v == top)
    return o, [a for a in acts if outcome(a.get('kind')) == o]


def held(acts) -> list:
    "The acts that wait for his press or are walled - what a road puts on a card or says as a wall; [] runs."
    return decide(acts)[1] if decide(acts)[0] != RUN else []


def instead(why_: str) -> str:
    "The way on of the never-rule said in words `why_` (a gate that kept only its why) - '' for words no rule says."
    return next((r.way_on for r in TABLE.values() if r.outcome == NEVER and r.why == str(why_ or '').strip()), '')


def wall_of(acts) -> tuple:
    "(why, way on) of a call decide() walled - its first never act's."
    o, top = decide(acts)
    if o != NEVER: return '', ''
    r = rule(top[0].get('kind'))
    return r.why, r.way_on


def rows() -> list:
    "What waits for his press and what never runs, each as the rulebook says it - the rows This computer shows (Connections)."
    return [{'kind': k, 'outcome': r.outcome, 'why': r.why} for k, r in TABLE.items() if r.outcome != RUN and k != 'cli_safety_ask']


# ── STANDING ANSWERS: what he already approved moves press to run - never a never ───────────────────────────────────────────────────────
DECIDED = 'act_decided'


# HIS PRESS IS SIGNED BY THE SERVER THAT SAW IT (the gates' review, 2026-12-05): a standing yes was read from an audit row any process of his could
# insert into the database. Each decision is sealed with an HMAC under the server's own key (guard._key: from the owner token, in this server's
# memory alone); a yes whose seal does not match grants nothing
_KEY: list = []
def _seal(tid, ks, said: str, turn) -> str:
    import hashlib, hmac
    if not _KEY:
        from . import config, guard
        _KEY.append(guard._key(config.load()['server'], 'press record'))
    return hmac.new(_KEY[0], json.dumps([int(tid), sorted(map(str, ks)), str(said), int(turn or 0)]).encode(), hashlib.sha256).hexdigest()


def _yes(store, tid: int) -> set:
    "The steps he approved on task `tid`, each yes under a seal that matches."
    import hmac
    out = set()
    for r in store._rows("SELECT Detail FROM audit WHERE EntityType='task' AND EntityId IN (?,?) AND Action=? ORDER BY Id", (int(tid), str(tid), DECIDED)):
        try: d = json.loads(r.get('Detail') or '{}')
        except (TypeError, ValueError): continue
        if d.get('answer') == 'ended': out = {k for k in out if not k.startswith('like|')}
        elif d.get('answer') == 'approved' and hmac.compare_digest(str(d.get('sig') or ''), _seal(tid, d.get('keys') or [], 'approved', d.get('turn'))): out |= set(d.get('keys') or [])
    return out


def answer(store, tid: int, todo: list, cwd: str = '', big: bool = False, line: str = '') -> tuple:
    """(how, words) for steps decide() holds: ('trusted' | 'approved', a line for the task) runs them; ('', '') - put them to him as one
    card. His no is told to the agent once, as his (locked rule 3) - a step raised again is a new card he may dismiss again. `big`: a card an
    agent proposes (an email, a post, a payment, a PR) stays a card whatever he approved before. A never act is never answered here."""
    from . import gate, shellgate
    if not todo: return 'approved', ''
    if any(outcome(a.get('kind')) == NEVER for a in todo): return '', ''
    if big or any(a.get('kind') in FLOOR for a in todo): return '', ''
    what = '; '.join(dict.fromkeys(gate.words(a, cwd) for a in todo))
    from . import permissions
    if permissions.allows(store, tid, todo, cwd):
        return 'approved', f'The agent went on to {what} under a permission saved in Settings.'
    if (repo := shellgate.trusted(store, cwd, todo)): return 'trusted', f"The agent went on to {what} on {repo} - a repo you trust to act on its own."
    ks = gate.keys(todo, cwd, line)
    return ('approved', f"The agent went on to {what} - you approved the same earlier in this task.") if ks and set(ks) <= _yes(store, tid) else ('', '')


def remember(store, tid: int, ks: list) -> None:
    "Write down his yes to these steps - answer() reads it. His no is told to the agent once, as his, and kept nowhere it is read again."
    from .permissions import SAVING
    if SAVING.get() or not ks or not str(tid or '').isdigit(): return
    from .shellgate import turn_of
    try:
        turn = turn_of(store, int(tid))
        store.audit('task', int(tid), DECIDED, 'owner', 'human', {'keys': list(ks), 'answer': 'approved', 'turn': turn, 'sig': _seal(tid, ks, 'approved', turn)})
    except Exception as e: logger.warning(f'presspolicy: task {tid} - his yes was not written down - {e}')
