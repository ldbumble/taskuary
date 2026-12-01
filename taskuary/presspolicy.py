"""THE ONE RULEBOOK OF WHAT WAITS FOR THE OWNER'S PRESS (the owner, 2026-11-30: "yes to all your recommendations, build it").

His words, the whole of it: "i don't want to have to hit approve on every time agent wants to do something. create a new branch i don't care
about. ONly destruction like deleting something or paying something online or running something dangerous" - and what speaks for him or ships
(a connector's send, a post, a push to the default branch, a merge, a release) stays his one card (locked rule 9).

Every road reads a step its own way - shellgate a shell line by each tool's grammar, readgate a path, egress a host let out of a sandbox,
browsergate / agentdesktop a click (a guard model only CLASSIFIES it into KINDS), sendfilter / an MCP tool's annotations an outside tool, a
connector's executor (scopes) - and hands its steps here as acts: dicts with a `kind` from TABLE below. decide() is the only place an outcome
comes from (tests/test_presspolicy.py pins it; the AST check there fails the build when a gate decides on its own):
  run   - it runs, nothing drawn;
  press - one card for his press; the call WAITS for it like Claude CLI's own permission prompt (presswait), and his Approve runs it;
  never - a wall no yes moves: said with why and the way on (gate.wall), never a dead end.
The strictest act of a call decides (never > press > run). A standing answer (answer()) can move press to run - a repo he trusts to act on its
own, the same exact step he approved earlier on this task, a routine step he set to always run - or to his no (dismissed since his last line);
it never moves never. A CLI's own safety ask is at least press: it is always his, never answered by Taskuary.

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
    'delete_local_task': Rule(RUN, '', ''),                     # a delete inside the task's own folders or the temp folder
    'network_listed':    Rule(RUN, '', ''),                     # a site on the allowlist (egress.allowed), a read of the web
    'own_store':         Rule(RUN, '', ''),                     # Taskuary's own records, written by its own tools (rule 9)
    'private_fill':      Rule(RUN, '', ''),                     # his own phone or address typed into a form (#4) - only paying waits
    # ── waits for his press: destruction, money's road, what speaks for him or ships, and what is dangerous ─────────────────────────
    'delete_outside':    Rule(PRESS, "it deletes or cancels something of yours, and that can't be undone", _ASK),
    'overwrite_outside': Rule(PRESS, "it writes over a file of yours outside this task's folders", _ASK),
    'destroy_repo':      Rule(PRESS, 'it throws away work in a repository', _ASK),     # a force-push, reset --hard, clean -f, branch -D, a remote delete
    'destroy_data':      Rule(PRESS, 'it deletes data in a database', _ASK),               # DROP, DELETE, TRUNCATE
    'write_data':        Rule(PRESS, 'it changes data in a database', _ASK),               # INSERT, UPDATE, CREATE, EXEC - a SELECT is a read
    'ship':              Rule(PRESS, 'it ships your work (the default branch, a merge, a release or a package)', _ASK),    # (#2)
    'post':              Rule(PRESS, 'it speaks for you to other people', _ASK),         # a pull request opened, a comment, an issue, a mail (#3)
    'send_connector':    Rule(PRESS, 'it writes or sends through one of your connections', _ASK),     # locked rule 9
    'outside_tool_send': Rule(PRESS, 'it sends or writes through an outside tool', _ASK),
    'network_unlisted':  Rule(PRESS, 'it sends data to a site off your allowlist', _ASK),
    'dangerous_system':  Rule(PRESS, 'it changes your system or what runs on it', _ASK),  # settings a later session runs, services, a disk
    'cli_safety_ask':    Rule(PRESS, "the agent's own program asks before it does this", _ASK),
    'unknown':           Rule(PRESS, 'what it reaches or changes cannot be read until it runs', _ASK),
    'outside_folders':   Rule(PRESS, "it works outside this task's folders, and you keep agents in them (This computer, under Connections)", _ASK),
    # ── never, even on his yes - each with the way on ───────────────────────────────────────────────────────────────────────────
    'pay':               Rule(NEVER, 'a payment is his to make himself',             # (#5)
                             
                              'Call hand_over with that page: he pays there himself, and you are told when he is done.'),
    'own_data':          Rule(NEVER, "Taskuary's own data and settings are never read or changed by an agent - not even with the owner's yes",
                              "Go on with the task from what it holds; what only the owner has is one question to him in the task."),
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
# A press that is the agent's own program asking can never be answered run by anything here (one-way: tests pin it)
FLOOR = {'cli_safety_ask': PRESS}


# ── THIS COMPUTER (the owner, 2026-12-01: "we should have card for local machine where you can turn off so it can't access ... but on by
# default"): one switch, on by default - agents may read anything on this computer and work in their task's folders. Off, they stay in their
# task's own folders: a read or a write outside them is his card (outside_folders). Secrets stay never, and what destroys, sends, pays or ships
# waits, either way.
THIS_COMPUTER = 'agents_this_computer'


def this_computer(store) -> bool:
    try: v = store.get_setting(THIS_COMPUTER) if store is not None else None
    except Exception: v = None
    return str(v if v is not None else '1').strip().lower() not in ('0', 'false', 'off', 'no')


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


def wall_of(acts) -> tuple:
    "(why, way on) of a call decide() walled - its first never act's."
    o, top = decide(acts)
    if o != NEVER: return '', ''
    r = rule(top[0].get('kind'))
    return r.why, r.way_on


# ── STANDING ANSWERS: what he already said moves press to run, or to his no - never a never ───────────────────────────────────────
DECIDED = 'act_decided'
DISMISSED = 'The owner dismissed this same step'      # ...his no, said as his: never "Taskuary's own answer"


def _rows(store, tid: int) -> list:
    out = []
    for r in store._rows("SELECT Detail FROM audit WHERE EntityType='task' AND EntityId IN (?,?) AND Action=? ORDER BY Id", (int(tid), str(tid), DECIDED)):
        try: out.append(json.loads(r.get('Detail') or '{}'))
        except (TypeError, ValueError): pass
    return out


def answer(store, tid: int, todo: list, cwd: str = '', big: bool = False, line: str = '') -> tuple:
    """(how, words) for steps decide() holds: ('trusted' | 'approved', a line for the task) runs them; ('dismissed', words for the agent)
    refuses them as his no; ('', '') - put them to him as one card. `big`: a card an agent proposes (an email, a post, a payment, a PR -
    proposals.queue) stays a card whatever he approved before or a connection allows; only his no is read for it. A never act, or the
    agent's own program asking, is never answered here."""
    from . import gate, shellgate
    if not todo: return 'approved', ''
    if any(outcome(a.get('kind')) == NEVER for a in todo): return '', ''
    floor = any(a.get('kind') in FLOOR for a in todo)
    if not big and not floor and (repo := shellgate.trusted(store, cwd, todo)):
        return 'trusted', f"The agent went on to {'; '.join(dict.fromkeys(gate.words(a, cwd) for a in todo))} on {repo} - a repo you trust to act on its own."
    ks = gate.keys(todo, cwd, line)
    if not ks: return '', ''
    rows, turn = _rows(store, tid), shellgate.turn_of(store, tid)
    yes = {k for r in rows if r.get('answer') == 'approved' for k in r.get('keys') or []}
    no = {k for r in rows if r.get('answer') == 'dismissed' and int(r.get('turn') or 0) >= turn for k in r.get('keys') or []}
    what = '; '.join(dict.fromkeys(gate.words(a, cwd) for a in todo))
    if set(ks) & no: return 'dismissed', (f"{DISMISSED} ({what}) on an earlier card since he last wrote - it was NOT run, "
                                          "and it is not put to him again until he writes.")
    if big or floor: return '', ''
    if all(granted(store, tid, a) for a in todo): return 'allowed', ''
    if set(ks) <= yes: return 'approved', f"The agent went on to {what} - you approved the same earlier in this task."
    return '', ''


def remember(store, tid: int, ks: list, said: str) -> None:
    "Write down his decision on these steps: 'approved' or 'dismissed' - where answer() reads it."
    if not ks or not str(tid or '').isdigit(): return
    from .shellgate import turn_of
    try: store.audit('task', int(tid), DECIDED, 'owner', 'human', {'keys': list(ks), 'answer': said, 'turn': turn_of(store, int(tid))})
    except Exception as e: logger.warning(f'presspolicy: task {tid} - his {said} was not written down - {e}')


# ── A TOOL ALLOWED TO A SERVER FOR THIS TASK (the owner, 2026-12-01: "same approval twice?" over four identical sqlcmd cards in one turn - "it
# can't ask for permission 100 times"): his "Allow <tool> to this server for this task" approves the run and lets later runs of that tool
# reaching that one server - the act a road marked with its `aim` (egress.held) - run unpressed in that task alone. What the run DOES is
# its own act beside it (a write, a delete, a statement it cannot read) and is never covered; a step whose server cannot be read carries no
# aim. Kept on the task's record, listed in Settings -> Agent permissions with Remove, and over when the task closes.
GRANTABLE = frozenset({'network_unlisted', 'unknown'})     # ...an unknown step only where its road read the tool and named its aim (egress)
ANY = '*'                                                   # ...an aim whose sites cannot be read: that tool, any site, this task
ALLOWS, ALLOWS_GONE = 'act_allowed', 'act_allowed_removed'


def aim(a: dict) -> tuple:
    "(tool, server) a step reaches, where its road read both and its kind is one a grant can cover - else ()."
    m = a.get('aim') if isinstance(a, dict) and a.get('kind') in GRANTABLE else None
    return (str(m.get('tool') or '').lower(), str(m.get('server') or '').lower()) if isinstance(m, dict) and m.get('tool') and m.get('server') else ()


def aim_of(todo) -> dict:
    "The one {tool, server} a grant on this card would cover for EVERY one of its steps - {} where any step is not covered by it."
    ms = {aim(a) for a in todo or ()}
    return {'tool': next(iter(ms))[0], 'server': next(iter(ms))[1]} if len(ms) == 1 and () not in ms else {}


def allows(store, tid) -> list:
    "[(tool, server)] allowed on task `tid` now - none once it is closed, and none made before a reopen: a grant ends with the task."
    if not str(tid or '').isdigit() or store is None: return []
    t = store.get_task(int(tid)) or {}
    if not t or t.get('Status') in ('done', 'dropped'): return []
    out = {}
    for r in store._rows("SELECT Action, Detail FROM audit WHERE EntityType='task' AND EntityId IN (?,?) AND Action IN (?,?,'reopened') ORDER BY Id",
                         (int(tid), str(tid), ALLOWS, ALLOWS_GONE)):
        if r.get('Action') == 'reopened': out = {}; continue
        try: d = json.loads(r.get('Detail') or '{}')
        except (TypeError, ValueError): continue
        k = (str(d.get('tool') or '').lower(), str(d.get('server') or '').lower())
        if r.get('Action') == ALLOWS: out[k] = d.get('at') or ''
        else: out.pop(k, None)
    return list(out)


def granted(store, tid, a: dict) -> bool: return bool(m := aim(a)) and bool({m, (m[0], ANY)} & set(allows(store, tid)))


def allow(store, tid: int, m: dict, actor: str = 'owner') -> bool:
    "His press: this tool to this server runs unpressed in task `tid` from now on."
    if not (k := aim({'kind': 'network_unlisted', 'aim': m})) or not str(tid or '').isdigit(): return False
    from datetime import datetime
    store.audit('task', int(tid), ALLOWS, actor, 'human', {'tool': k[0], 'server': k[1], 'at': datetime.now().strftime('%Y-%m-%d %H:%M')})
    return True


def disallow(store, key: dict, actor: str = 'owner') -> bool:
    "Takes one back: that tool's next run to that server waits for his press again."
    tid, k = str((key or {}).get('task') or ''), (str((key or {}).get('tool') or '').lower(), str((key or {}).get('server') or '').lower())
    if k not in allows(store, tid): return False
    store.audit('task', int(tid), ALLOWS_GONE, actor, 'human', {'tool': k[0], 'server': k[1]})
    return True


def allow_list(store) -> list:
    "[{kind: 'task_allow', key, label, via}] - every tool he allowed to a server on a task still open, for Settings -> Agent permissions."
    tids = [r['EntityId'] for r in store._rows("SELECT DISTINCT EntityId FROM audit WHERE EntityType='task' AND Action=?", (ALLOWS,))]
    return [{'kind': 'task_allow', 'key': {'task': int(t), 'tool': tool, 'server': srv}, 'label': f'{tool} to {srv}' if srv != ANY else f'{tool}, wherever it reaches', 'via': f'TQ-{int(t):04d} only'}
            for t in dict.fromkeys(int(x) for x in tids if str(x).isdigit()) for tool, srv in allows(store, t)]
