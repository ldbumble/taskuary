"""Build a task skill. The selected subscription CLI handles native delegation."""
import json
from pathlib import Path
import subprocess
import tempfile

ROLES = ('product-strategist', 'skeptic', 'first-time-user', 'ui-designer', 'ux-researcher', 'architect', 'engineer', 'qa-engineer', 'security-reviewer', 'final-reviewer')
NEED = 'Agent Swarms needs Claude Code or Codex signed in with a subscription. No API will be substituted.'


def choose(options, want='', model=''):
    candidates = [o for o in options if o.get('type') == 'cli' and o.get('cmd') in ('claude', 'codex')
                  and o.get('ready', True) and not o.get('signed_out') and o['pick'].startswith('cli:') and not o['pick'].startswith('cli:card-')]
    option = next((o for o in candidates if want and o['pick'] == want), None)
    if not option: raise ValueError(NEED)
    models = [m if isinstance(m, str) else m['id'] for m in option.get('models') or []]
    if model and model not in models: raise ValueError('Choose an available subscription model.')
    return option['pick'], model or option.get('model') or ''



def lead(store):
    "(pick, model) of the subscription that leads a team nobody picked an AI for: the one hard work runs on where it can lead, else any that can. None with none."
    from . import brainroute, general
    opts, hard = general.brain_options(store), brainroute.by_level(store).get('hard') or {}
    # ...on that AI's newest, the first its own list names: the card's saved model was the newest the day it was saved (TQ-1768 ran on Opus 5.5 with 5.6 out)
    top = lambda o: next((m if isinstance(m, str) else m['id'] for m in o.get('models') or []), '')
    for want, model in ((hard.get('pick'), hard.get('model')), *((o['pick'], top(o)) for o in opts)):
        try: return choose(opts, want, model or '')
        except ValueError: continue
    return None


def perspectives():
    from .skills import parse
    root = Path(__file__).with_name('swarm_skills')
    return [parse((root / key / 'SKILL.md').read_text(encoding='utf-8'), key) for key in ROLES]


# A FACTORY'S SKILL IS THE ONE RECORD OF WHAT IT WAS GIVEN (the owner, 2027-01-01: "how do i see which contsraints/profiles teh agent put on the factory?"): written under
# these headings, told to its lead and read back for the page (charter), so what he sees is what it works by
_HEADS = {'aim': '# The goal', 'done': '# Success', 'constraints': '# Never trade away', 'moves': '# First moves', 'team': '# Team'}


def charter(task) -> dict:
    "{aim, done, constraints, moves, team: [{name, does}]} of a task's swarm, as its lead was given it - {} for a swarm that was given none."
    out, at = {}, ''
    for l in str((task or {}).get('SwarmSkill') or '').splitlines():
        if l.startswith('# '): at = next((k for k, h in _HEADS.items() if l.strip() == h), ''); continue
        if not at or not l.strip(): continue
        if at in ('aim', 'done'): out[at] = f"{out[at]}\n{l}" if at in out else l
        elif l.startswith('- '): out.setdefault(at, []).append(dict(zip(('name', 'does'), l[2:].split(': ', 1))) if at == 'team' else l[2:])
    return out if set(out) - {'done'} or out.get('done') not in (None, _ASKED) else {}


_ASKED = 'Use the outcome in the original request.'


def skill(vision='', interview=False, roles=(), save=False, job=None):
    if set(roles) - set(ROLES): raise ValueError('Unknown swarm perspective.')
    job = job or {}; team, ls = job.get('team') or [], lambda k, rows: [_HEADS[k], *(f'- {r}' for r in rows)] if rows else []
    selected = [p for p in perspectives() if not roles or p['name'] in roles]
    parts = ['---', 'name: task-swarm', 'description: Coordinate independent work for this task.', '---',
             *([_HEADS['aim'], job['aim']] if job.get('aim') else []), _HEADS['done'], job.get('done') or vision.strip() or _ASKED,
             *ls('constraints', job.get('constraints')), *ls('moves', job.get('moves')), *ls('team', [f"{t['name']}: {t['does']}" + (f" Uses {t['uses']}." if t.get('uses') else '') + (f" On a {t['model']} model." if t.get('model') else '') for t in team]),
             '# Before delegation']
    if interview:
        parts.append('Interview the owner first using ask_owner. Ask one short group of questions about missing '
                     'success criteria, audience or constraints. Offer a recommended answer. Wait for the reply '
                     'before delegating or acting. Use answers already given. Never repeat a completed interview.')
    parts.append('Turn the request and any answers into a short working skill with observable acceptance checks, '
                 'constraints and relevant assignments. Keep the original scope. Clarify genuine blockers only.')
    if save:
        parts.append('Before delegation, use find_tools to locate add_skill and save a NEW reusable SKILL.md via '
                     'its text argument. Carry the agreed success criteria from the interview and original vision into '
                     'the saved skill and every relevant assignment. Preserve exact numeric targets, units, failure '
                     'conditions and recovery actions as defaults. Replace private identifiers with inputs. Check '
                     'each criterion against the skill text before saving. Include the selected perspectives, '
                     'success checks and subscription-only delegation. Never overwrite a skill or save twice. '
                     'If saving fails, report that and keep working from the task skill.')
    else:
        parts.append('Keep this skill local to the task.')
    parts += ['# Native delegation',
              'Use the selected CLI native subagents for independent work. Use the same subscription and '
              'respect existing tool permissions and approval requirements. Never launch another CLI or use '
              'an API as a substitute. If delegation is unavailable, tell the owner and pause.',
              # ...a team the Advisor designed with the job (lookout.team) is where its lead starts, never a cage
              'Start from the team above, and change it where the work shows a better one.' + (' The goal stands until the owner ends it: a move handed over, the next is yours to choose, '
              'and check_back is how you carry on later.' if job.get('aim') else '') if team else
              'Cover every selected perspective, combining compatible roles.' if roles else
              'Choose only useful perspectives. Adapt them to the domain and skip irrelevant roles.',
              # ...said here or never done: Codex's own rules let its lead set a helper's model only where a skill asks for it, so all ran on the lead's (TQ-1760, 2027-01-01)
              'Set each agent\'s model and reasoning effort to fit its assignment, without asking: a lighter, faster model to '
              'gather, read and count, the strongest available to judge, design and check. '
              'Give each agent a concrete question and the evidence it needs. Keep reviewers independent of '
              'the proposed answer. Only the lead may take external actions. Assign each edit to one writer. '
              'Reconcile disagreements using evidence. Report actual checks, remaining gaps and which agents ran.']
    return '\n'.join(parts + ([] if team else [p['body'] for p in selected]))


def _call(argv, env, cwd, cancel, family):
    from . import spawn
    if cancel.is_set(): raise InterruptedError()
    command = ['login', 'status'] if family == 'codex' else ['auth', 'status', '--json']
    p = spawn.agent([*argv, *command], cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for _ in range(30):
            if cancel.is_set(): raise InterruptedError()
            try: raw, err = p.communicate(timeout=.5)
            except subprocess.TimeoutExpired: continue
            if p.returncode: raise ValueError(NEED)
            if family == 'codex': return {'chatgpt': b'Logged in using ChatGPT' in (raw + (err or b''))}
            return json.loads(raw)
        raise TimeoutError(NEED)
    finally:
        if p.poll() is None:
            spawn.end(p)
            try: p.wait(timeout=2)
            except subprocess.TimeoutExpired: p.kill()


def verified(store, pick, cancel):
    """Check the account inside the same OS wall used for the task. Never expose auth output."""
    from . import agents
    if not pick.startswith('cli:') or pick.startswith('cli:card-'): raise ValueError(NEED)
    conn = dict(agents.connection_brains(store)).get(pick[4:]) or {}
    family = agents.cli_of(conn)
    if family not in ('claude', 'codex'): raise ValueError(NEED)
    argv = agents._resolve_cmd(conn['cmd'])
    env = agents.spawn_env(conn)
    forbidden = ('ANTHROPIC_', 'CLAUDE_CODE_USE_') if family == 'claude' else ('OPENAI_', 'CODEX_API_KEY')
    if any(v for k, v in env.items() if k.upper().startswith(forbidden)): raise ValueError(NEED)
    with tempfile.TemporaryDirectory(dir=agents._ahead_cwd(), ignore_cleanup_errors=True) as cwd:
        auth = _call(argv, env, cwd, cancel, family=family)
    if family == 'codex':
        if not auth.get('chatgpt'): raise ValueError(NEED)
    elif not (auth.get('loggedIn') and auth.get('authMethod') == 'claude.ai'
              and auth.get('apiProvider') == 'firstParty' and auth.get('subscriptionType')):
        raise ValueError(NEED)
    return family, argv, env


def prepare(session, cancel):
    from . import origin, redact
    store, tid = session.store, session.task_id
    if session.pick != session.swarm or origin.stranger(store, tid): raise ValueError(NEED)
    family, _, _ = verified(store, session.pick, cancel)
    task = store.get_task(tid)
    phase = ('Start with the skill below.' if not task.get('SwarmStarted') else
             'Continue from the conversation and any interview answers. Do not restart completed steps or repeat side effects.')
    native = ('Use Claude Code subagents or a native Workflow when useful.' if family == 'claude'
              else 'Use Codex native subagents. Delegate independent subtasks explicitly and wait for the results.')
    return f"{phase} {native}\n{redact.scrub(task.get('SwarmSkill') or skill())}"
