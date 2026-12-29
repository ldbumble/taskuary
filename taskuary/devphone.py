"""THE PHONE INTO THE RUNNING CODING AGENTS (the owner, 2026-11-06: "the phone should be able to connect not to all tasks but developer
mode and send messages directly into running agents remotely").

Three tools the Assistant has in the owner's private phone chat, and only there, and only with Developer mode on - with it off they do
not exist: not in the prompt, not callable.
  coding_agents         every coding agent live now: its task, repo, branch, state, files changed and last line
  tell_agent(task)      his line for that agent, asked back in the chat - it goes as he typed it, and only on his pick
  land(task, how?)      the landing question asked back in the chat - its answers are picks, and only the owner's pick lands anything

They are look-ups run in the turn, so the Assistant answers with what they say. The phone still speaks only while the owner talks there:
nothing here sends a line on its own - no pings about tasks, agents finishing or notes between agents.
"""
from .timewords import plural
import contextlib, threading

from .store import task_ref, TYPED_REF

KINDS = ('coding_agents', 'tell_agent', 'land')
_ON = threading.local()                      # armed for one phone turn (remote_assistant.respond), on the thread that runs it
LAND_ACT = 'land'


@contextlib.contextmanager
def armed(store):
    from . import agents
    _ON.on, _ON.choices = agents.developer_mode(store), []
    try: yield
    finally: _ON.on, _ON.choices = False, []


def live() -> bool:
    from . import concierge
    return bool(getattr(_ON, 'on', False)) and concierge.DELIVERY.get() == concierge.PHONE


def runs(kind: str) -> bool: return kind in KINDS and live()


def valid(kind: str, p: dict) -> str:
    miss = {'tell_agent': ('task',), 'land': ('task',)}.get(kind, ())
    gone = [k for k in miss if not str((p or {}).get(k) or (p or {}).get('ref' if k == 'task' else '') or '').strip()]
    return f"{kind} needs {', '.join(gone)}" if gone else ''


def block() -> str:
    "What the phone's Assistant is told it can do with the coding agents - '' off the phone or with Developer mode off."
    if not live(): return ''
    return ('THE CODING AGENTS, FROM HERE (Developer mode): coding_agents {} lists every coding agent live now - task, repo, branch, state, '
            'files changed, last line; tell_agent {"task": "TQ-0123"} offers the owner\'s line, as they typed it, for that agent - it comes up '
            'as a choice under your line and only the owner\'s pick sends it; land {"task": "TQ-0123"} asks how its branch lands - the answers come up as choices under your line and only the '
            'owner\'s pick lands it.\n\n')


def _tid(p: dict) -> int:
    m = TYPED_REF.fullmatch(str((p or {}).get('task') or (p or {}).get('ref') or '').strip())
    if not m: raise LookupError('name the task as TQ-0123 - coding_agents lists them')
    return int(m.group(1))


def rows(store) -> list:
    "Each live coding agent, as the phone describes it."
    from . import landing, peers, terminal as term, waitroom
    out = []
    for t in peers._cli_sessions():
        st = waitroom.state(store, t.task_id)[0]
        r = landing.record(store, t.task_id)
        try: files = len(t.files())
        except Exception: files = 0
        try: last = next((l.strip() for l in reversed(term.asking_lines(t.sid, 3)) if l.strip()), '')
        except Exception: last = ''
        out.append({'tid': t.task_id, 'ref': task_ref(t.task_id), 'title': (store.get_task(t.task_id) or {}).get('Title') or '',
                    'repo': peers.repo_label(t.cwd), 'branch': r.get('branch') or landing.head_branch(t.cwd) or '',
                    'state': {'parked': 'idle at its prompt', 'asking': 'asking you'}.get(st, st), 'files': files, 'last': last[:160]})
    return out


def agents_text(store) -> str:
    rs = rows(store)
    if not rs: return 'No coding agent is running right now.'
    return '\n'.join(f"{r['ref']} {r['title'][:60]} - {r['repo'] or 'no repo'} on {r['branch'] or '?'}, {r['state']}, "
                     f"{plural(r['files'], 'file')} changed" + (f" - last: {r['last']}" if r['last'] else '') for r in rs)


def run(store, tid: int) -> str:
    "The run on a task now: a coding agent's by its live session ('' for none), a chat's by where its conversation began (general.new_run) - its session comes and goes as it idles."
    from . import general, workerstate
    if general.handles(store.get_task(tid) or {}): return f"r{(general.run_row(store, tid) or {}).get('CommentId') or 0}"
    return getattr(workerstate._live(tid), 'sid', '')
def tell(store, p: dict) -> str:
    "His line for the agent on that task, asked back here as a pick (remote_assistant.tell_pick) - delivers nothing itself, however often it is called."
    from . import concierge, peers, remote_assistant, terminal as term
    tid, turn = _tid(p), concierge._TURN.get() or {}
    if not any(t.task_id == tid for t in peers._cli_sessions()):
        return f"No coding agent is running on {task_ref(tid)} - nothing was sent. coding_agents lists the ones that are."
    if (why := term.stranger_now(store, tid)): return f'Nothing was sent to the agent on {task_ref(tid)}: {why}.'
    pick = remote_assistant.tell_pick(store, tid, str(turn.get('typed') or '').strip(), turn.get('files'), run(store, tid), dev=True)
    _ON.choices = [c for c in getattr(_ON, 'choices', None) or [] if c != pick] + [pick]
    return f'Nothing is sent yet. Their line is under your answer as "{pick[0]}"; it goes as they typed it, on their pick.'


def gone(store, act: dict) -> str:
    "Why a pick `tell` offered goes to nobody by now: it was for that run (`sid`, '' for none live), a `dev` one in Developer mode - '' while both stand. Asked again as it is delivered."
    if act.get('dev') and not live(): return 'Developer mode is off - nothing was sent.'
    ref = task_ref(int(act['tid']))
    return '' if run(store, int(act['tid'])) == act.get('sid') else f'That run on {ref} has ended - nothing was sent.' if act.get('sid') != '' else f'Another run started on {ref} - nothing was sent.'


def land(store, p: dict) -> str:
    """The landing question, asked back here: what the branch is and changed, and the answers as picks (take). Lands nothing itself."""
    from . import landing
    tid = _tid(p)
    s = landing.state(store, tid)
    if not s: return f'{task_ref(tid)} has no branch Taskuary saw it start from - nothing to land.'
    if not s['ask']: return f"{task_ref(tid)}: {s['line']}"
    prop = s.get('proposal') or {}
    _ON.choices = [(f"{a['label']} {task_ref(tid)}", {'t': LAND_ACT, 'tid': tid, 'how': a['how'], 'shown': s['shown']}) for a in s['answers']]
    return (f"{task_ref(tid)}: {s['line']}" + (f" The agent proposes {landing.HOW.get(prop['how'], prop['how'])}" + (f" - {prop['why']}" if prop.get('why') else '') + '.' if prop.get('how') else '')
            + ' The answers are under your line; ask the owner which - it lands only on their pick.')


def take() -> list:
    "The landing picks this turn raised, for the message's choices (remote_assistant.respond) - spent once taken."
    got, _ON.choices = list(getattr(_ON, 'choices', None) or []), []
    return got


def read(store, kind: str, p: dict) -> str:
    try:
        if kind == 'coding_agents': return agents_text(store)
        if kind == 'tell_agent': return tell(store, p)
        if kind == 'land': return land(store, p)
    except LookupError as e: return str(e)
    return f'{kind} is not a tool here'


def typed(question: str, offered: list, acts: dict) -> dict | None:
    """A landing answer TYPED instead of tapped ("merge commit") while the question is up: the same pick, when it names exactly one."""
    said = ' '.join(str(question or '').lower().split()).strip(' .!')
    hits = [acts[w] for w in offered if (acts.get(w) or {}).get('t') == LAND_ACT and said in (w.lower(), w.lower().rsplit(' tq-', 1)[0])]
    return hits[0] if len(hits) == 1 else None


def picked(store, act: dict, actor: str = 'owner') -> str:
    "The owner's pick of a landing answer, on the phone: carried out, and said."
    from . import landing
    if not live(): return 'Developer mode is off - nothing landed.'
    try: out = landing.land(store, int(act['tid']), str(act.get('how') or ''), actor, act.get('shown') or '-')        # ...'-': a pick kept from before they named it
    except (landing.Refused, ValueError, RuntimeError) as e: return f'Nothing landed - {e}'
    return out['says']
