"""THE GATE: ONE CHECK POINT EVERY ROAD CALLS; WHAT WAITS IS presspolicy.py, THE ONE RULEBOOK (the owner, 2026-11-30).

The owner's rule: the agent does everything it can. Only destruction, money, a dangerous act, and what ships or speaks for him wait for his
press - one action card - and his saved secrets and Taskuary's own data are never an agent's. presspolicy.TABLE says each kind and decide()
is the only place an outcome comes from; this module carries every road to it:
  - check() is the ONE check point: a CLI's PreToolUse hook (hooks.browser), the ACP road (tool_call) and the
    `agent-browser` / `agent-desktop` launcher first on every task session's PATH (main -> /api/agent/gate -> judge) all call it.
  - presspolicy.answer() is the standing answer every held step meets before a card is filed: trusted, or already approved on this task.
WHERE CODE CAN KNOW THE ACT IT DECIDES (the owner, 2026-11-23): a push, a publish, a mail from a script, a web write, a delete outside the
agent's folder, a read outside the task's folders - by each tool's own grammar (shellgate, readgate) - is held by code, whatever the agent
thinks. A BROWSER OR DESKTOP PRESS is the one place code cannot tell what a click does: there a SEPARATE guard model (llm job 'judge', never
the working agent) reads the page as fenced data, once per control per page, cached (browsergate.judge), and plain facts decide first where
they can - typing and filling a form's fields send nothing, a password box the agent typed makes a form an account's, his saved name and
the email he named are covered by his ask.

The readers of each road's grammar stay where they are (shellgate: the shell's; browsergate: the browser's and the page's; agentdesktop:
the desktop's; readgate: paths), and so do the runners of a pressed card (perform); none of them decides on its own.
"""
import collections, json, os, re, shlex, sys, time
from pathlib import Path
from loguru import logger

from . import presspolicy as pp
# WHAT WAITS IS presspolicy.TABLE - the one rulebook (the owner, 2026-11-30). brief() says it to the agent on each road, written from it.
def _whys(kinds) -> str: xs = [pp.why(k).split(', and')[0].removeprefix('it ') for k in kinds]; return ', '.join(xs[:-1]) + ' or ' + xs[-1]


def brief(road: str) -> str:
    "What the agent is told about the hold on this road ('browser', 'desktop') - written from the rulebook, never prose of its own."
    if road == 'browser':
        return (f'A press that {_whys(("pay", "post", "delete_outside"))} is refused with "held for the owner" and stands as one card in this chat: running the command '
                'for that button is what raises the card, his press on it runs it. A sign-up or trial, a form '
                '- his own details in it too - or a search runs. ')
    if road != 'desktop': raise KeyError(road)
    return (f'A PRESS THAT {_whys(("pay", "post", "delete_outside")).upper()} is HELD for the owner: running the command for it raises his action card, '
            'he presses it in the app. ')


def deny(why: str) -> dict:
    "The check point's no, in the PreToolUse hook's own shape (every road reads it so)."
    return {'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': why}}
def reason(out: dict) -> str: return ((out or {}).get('hookSpecificOutput') or {}).get('permissionDecisionReason') or ''


# A HELD CALL HIS PRESS DID IS ANSWERED NO, WITH WHAT CAME OF IT (hooks.pressed, _settled): the CLI then flags the call an error, and the chat drew
# a push that went as a failed step. Its answer opens with Taskuary's own marker, so the step's state is read from what came of his press
# (press_state, at chatlog.step - the one place a step's state is written, every road): done, or failed where the act failed
PRESS_DID, PRESS_FAILED = 'Not run by you - ', 'It failed:'
def press_did(step: str, said: str, failed: bool = False) -> str:
    "The answer to a held call `step` (its command, or 'That step') his press did: what came of it, `failed` where the act failed."
    return f"{PRESS_DID}{step} was the owner's card, and Taskuary did it at his press. {PRESS_FAILED if failed else 'What came of it:'}\n{said}"
def granted_did(step: str, cwd: str, got: dict) -> str:
    """The answer to a call Taskuary ran as him under his yes for a system on this task (systemaccess.automatic's `got`): the same marker, so its
    step reads done or failed as it went, and what each command came to by the one sentence a pressed command's end is said in (shellgate.came_of) -
    whole as its run kept it, and where the rest is when any of it is left out."""
    from . import serve
    from .shellgate import came_of
    came = [r.get('said') if r.get('execution') in ('skipped', 'queued') else came_of(cwd, r.get('exit'), r.get('said'), serve.OUT, r.get('left') or 0, r.get('log') or '')
            for r in got.get('results') or []]
    return (f"{PRESS_DID}{step} only reads a system the owner approved for this task, so Taskuary ran it as him without asking. "
            f"{'What came of it:' if got.get('ok') else PRESS_FAILED}\n" + '\n'.join(map(str, came)))
def press_state(text) -> str | None:
    "A step answered with press_did: 'failed' or 'completed' as its act went - None for any other answer."
    if (i := str(text or '').find(PRESS_DID)) < 0: return None
    return 'failed' if PRESS_FAILED in str(text)[i:] else 'completed'


# ── THE ONE CHECK POINT ──────────────────────────────────────────────────────────────────────────────────────────────────
def check(store, tid: int, sid: str, cmd: str = '', cwd: str = '', shell: str = 'Bash', about: str = '', argv: list = None,
          paths: list = None, run: bool = False, brain=None, write: bool = False, replaces: bool = False, waits: bool = False, steps: tuple = None,
          launched: bool = False, call_id: str = '') -> dict:
    """{} lets the call run; else it is held (its card filed on the task) or refused, said in permissionDecisionReason. Every road calls this:
      - before a shell line runs (a hook, ACP, the API agent): what it does by the shell's grammar - a step out of this computer, a delete
        outside its folder - and what it reads outside the task's folders (`paths`: a file tool's own paths instead of a line);
      - `run`: where an `agent-browser` / `agent-desktop` command runs (the launcher, the API agent's browser): its press, judged on the page
        or the app it lands on - never before, when the line's earlier commands have not yet moved the page.
    `steps`: the call as a road already read it (judged) - never read twice. `launched`: one call its launcher makes as it runs (shellgate.git_run,
    host_run) - judged here, on its real words, and never deferred again."""
    from . import agentdesktop, browsergate, shellgate
    if run:
        if browsergate.names(cmd, agentdesktop.EXE): return agentdesktop.check(store, tid, sid, cmd, brain)
        return browsergate.check(store, tid, sid, cmd, brain, cwd)
    no, reads, out_, acts = steps or judged(store, tid, cmd, cwd, paths, write, replaces, launched, shell)
    if no: return deny(no)
    return shellgate.check(store, tid, sid, cmd, shell, cwd, about=about, reads=[*reads, *out_], argv=argv, waits=waits, steps=acts, call_id=call_id)


def judged(store, tid, cmd: str = '', cwd: str = '', paths: list = None, write: bool = False, replaces: bool = False, launched: bool = False, shell: str = '') -> tuple:
    """THE GATE'S SEQUENCE, WRITTEN ONCE - every road's call is read by it, once: (no, reads, outside, acts). `no`: why it never runs (the
    browser's own debugging door, a path behind the wall) - else what it reads outside the task's folders, what it asks to run outside its
    sandbox, and its steps by the shell's grammar. Whether those wait for his press is presspolicy's to say (check; the ACP answer)."""
    from . import browsergate, outgoing, readgate, sandbox, shellgate
    if cmd and (no := browsergate.devtools(cmd)): return no, [], [], []
    reads, never = readgate.judge(store, tid, paths, cwd, write, replaces=replaces) if paths is not None else readgate.of_command(store, tid, cmd, cwd)
    if never: return wall(never, instead(never)), [], [], []
    step = re.sub(r'(?<!\\)\\\r?\n', ' ', cmd) if shell == 'Bash' else cmd          # ...a line Bash continues is one line: `push origin \\` + `main` pushes main
    return '', reads, outside(tid, cmd, cwd), [*([] if launched else outgoing.acts(store, tid, cmd, cwd)), *shellgate.acts(step, cwd, **shellgate.its(store, tid), gated=not launched and sandbox.on(),
                                                                    bare_git=not launched and os.name == 'nt' and shell == 'Bash')] if cmd else []


# ── A COMMAND ITS SANDBOX REFUSED (agents.sandbox_fact: no network, no port, none of his sign-in - read off the sandbox's own error codes) is
# remembered on its task; the same command asked again - outside the sandbox - is his one card (presspolicy 'outside_sandbox'), and his press
# runs it by the one runner (shellgate.perform -> serve.run): a server stays up for the task, its link on the card ─────────────────────────
_SANDBOXED: dict = collections.defaultdict(set)
def _line(cmd) -> str: return ' '.join(str(cmd or '').split())
def sandboxed(tid, cmd) -> None:
    "This task's command `cmd` (a call's line, as tool_of reads it) met its sandbox's own refusal."
    if str(tid or '').isdigit() and (c := _line(cmd)): _SANDBOXED[str(tid)].add(c)
def outside(tid, cmd, at: str = '') -> list:
    "The act of running `cmd` outside the sandbox that refused it on this task - [] for any other command."
    if not (c := _line(cmd)) or c not in _SANDBOXED.get(str(tid or ''), ()): return []
    return [pp.act('outside_sandbox', f'run `{c[:120]}` outside the sandbox', tool=(c.split() or ['?'])[0], key=f'outside|{at}|{c}')]


def judge(store, tid: int, sid: str, cmd: str, cwd: str = '', brain=None) -> str:
    """check() where a session's own `agent-browser` / `agent-desktop` runs (main -> /api/agent/gate), as words: '' runs it, else why it
    waits. The browser comes up here, at the agent's first navigate, never before it has an address (browserview.on_demand)."""
    from . import agentdesktop, browsergate, browserview
    if not browsergate.names(cmd, agentdesktop.EXE):
        # ...and A START THAT FAILED IS SAID AT THE STEP, with why: run on, the open waited out agent-browser's own attach to a Chrome
        # that was never there, and failed in its words, not why
        try: browserview.began(sid, browsergate.moves(cmd)); browserview.FAILED.pop(str(sid), None); browserview.on_demand(sid, cmd)
        except Exception as e: logger.warning(f'the browser for {sid} did not start on its first page - {e}')
        if (why := browserview.FAILED.get(str(sid))): return wall(f'the browser did not start - {why}', 'Run it again to try once more.')
    out = check(store, tid, sid, cmd, cwd, run=True, brain=brain)
    return (reason(out) or HELD_SAID) if out else ''


HELD_SAID = 'Taskuary held this for the owner'
# ...AND A REFUSAL THAT RAISES NO CARD SAYS SO (walk 13: a click refused as a payment was told "held this for the owner" - the agent said
# "Taskuary held that click as a payment ... please don't press it" over no card, and the step read "waits for your yes"): only a card held
NOT_RUN_SAID = 'Taskuary did not run this, and no card was raised for it'


# ── THE THREE ANSWERS A GATE GIVES (the owner, 2026-11-30: "we can't have these design flaws. why are there dead ends?" - a script asked out
# of Codex's sandbox was refused, and the agent ended on "I couldn't verify" with nothing for him to press) ─────────────────────────────
# Every step a gate answers is one of three, as presspolicy.decide says: (a) run; (b) press - his one card (shellgate.check, browsergate's and
# agentdesktop's held press, proposals.queue); (c) never - a wall no yes moves - Taskuary's own data and
# sign-ins, another profile's, a stranger's task, a page's password, a step that cannot be read as asked. (c) is said by wall() alone, and
# wall() will not write a no without the way on: a no that ends there is a dead end (tests/test_no_dead_end_gates.py finds every one).
def wall(why: str, instead: str) -> str:
    "(c): what the agent is told of a step no yes of his could let run - why, and what it can do instead."
    if not str(instead or '').strip(): raise ValueError(f'a no with no way on is a dead end: {why}')
    return f"{NOT_RUN_SAID}: {str(why).strip().rstrip('. ')}. {str(instead).strip()}"
NEVER_INSTEAD = pp.way_on('secret')
def instead(never: str) -> str:
    "The way on for a step the read gate walled (readgate.judge's `never`, its rule's why): the path's own where it has one (readgate.Holds), else that rule's."
    return getattr(never, 'instead', '') or pp.instead(never) or NEVER_INSTEAD


def unjudged(why: str = '') -> str:
    "What a step is told when the gate had no answer for it (hooks.GATE_WAIT): it did not run - a gate that cannot answer holds."
    return wall(f"Taskuary could not judge it{f' ({why})' if why else ''}, so nothing was done", 'Run it again.')


# ── THE ONE RULE every held step meets is presspolicy.answer (trusted, approved before); what he decided is written by remember ──────
DECIDED, remember = pp.DECIDED, pp.remember


def target(a: dict, cwd: str = '') -> tuple:
    "(repo, branch) a push goes to - ('', '') for a step that is not one; '' for either part not known."
    if a.get('refs') is None: return '', ''
    try: return _target(a, cwd)
    except Exception as e:
        logger.debug(f'gate: where a push goes was not read - {e}')
        return '', ''


def _target(a: dict, cwd: str) -> tuple:
    from . import landing, shellgate
    at, to = shellgate.folder(cwd, a.get('to') or ''), str(a.get('to') or '')
    repo = shellgate.repo_of(at) if to in ('',) or to.startswith('@') else to if to != '?' else ''
    refs = [r for r in a['refs'] if r]
    if len(refs) > 1: return '', ''  # one branch cannot represent an entire set of destinations
    dst = refs[0].lstrip('+').split(':')[-1] if refs else ''
    if dst in ('', 'HEAD', '@') and at: dst = landing.head_branch(at)
    return repo, dst.removeprefix('refs/').removeprefix('heads/')


def key(a: dict, cwd: str = '', line: str = '') -> str:
    """What makes two steps the same decision: a road's own key where it names one; a push by its repo and branch (where it lands is the
    act - the same push again ships what is new); any other step by the exact line he was shown, in its folder (red team round 7: his yes
    to `amount=5` stood for `amount=5000`, another PR number, another recipient on the same target)."""
    if a.get('key'): return str(a['key'])
    if a.get('refs') is not None:
        repo, br = target(a, cwd)
        return f'push|{repo.lower()}|{br}' if repo and br else ''
    return f"{a.get('what') or ''}|{str(a.get('to') or '').lower()}" + (f'|{cwd}|{line}' if line else '')


def keys(todo: list, cwd: str = '', line: str = '') -> list:
    "One key per step - [] when any step has none (it cannot be matched, so it is asked). `line`: the command the steps were read from."
    ks = [key(a, cwd, line) for a in todo]
    return ks if all(ks) else []


SCRIPTS = frozenset('.py .ps1 .psm1 .sh .bash .cmd .bat .js .mjs .cjs .ts .rb .pl .sql .r'.split())
def scripts(cmd: str, cwd: str = '') -> list:
    "The script files a line runs, and the ones beside them they name (an import, a file read by its name) - what a yes to the line was a yes to."
    import re
    from pathlib import Path
    # ...asked of os.path: a word longer than a file name may be raises from Path.is_dir on a Mac (the full suite, 2026-12-28)
    toks = [(a or b or c).strip() for a, b, c in re.findall(r'"([^"]+)"|\'([^\']+)\'|([^\s;&|()<>]+)', str(cmd or ''))]
    def at(base, t):
        try: return (Path(base or '.') / t).resolve()
        except (OSError, ValueError): return None
    here = [Path(cwd or '.'), *(d for t in toks if (d := at(cwd, t)) and os.path.isdir(d))]
    # ...a module named by its dots is its file (python -m a.b, python -c "from a.b import run"): judged unseen, its yes was to a name (2026-12-29)
    mods = [m.replace('.', '/') for m in re.findall(r'(?:\bfrom|\bimport|\s-m)\s+([A-Za-z_][\w.]*)', str(cmd or ''))]
    toks += [f for m in mods for f in (f'{m}.py', f'{m}/__init__.py', f'{m}/__main__.py')]
    todo, seen = [p for t in toks for b in here if (p := at(b, t)) and p.suffix.lower() in SCRIPTS and os.path.isfile(p)], {}
    while todo and len(seen) < 200:
        if (p := todo.pop(0)) in seen: continue
        try: seen[p] = p.read_text(encoding='utf-8', errors='replace')
        except OSError: seen[p] = ''
        named = set(re.findall(r'\w[\w-]*', seen[p]))
        try: todo += [q for q in p.parent.iterdir() if q.suffix.lower() in SCRIPTS and q.stem in named and q not in seen]
        except OSError: pass
    return list(seen.items())            # ...what the line names first, then what those name


AS_HIM, AS_HIM_FILES = 'as him|', 'as him, scripts|'
def as_him_keys(cmd: str, cwd: str = '') -> list:
    """What his yes to a line run AS HIM is remembered by (the owner, 2026-12-22: "it keeps asking the same approval" - its run failed, the agent
    ran it again, and it was a new card each time): the line in its folder, and what its scripts held - one line can run anything once they change."""
    import hashlib
    held = hashlib.sha256(json.dumps([[str(p), t] for p, t in sorted(scripts(cmd, cwd))]).encode()).hexdigest()
    return [f'{AS_HIM}{cwd}|{cmd}', f'{AS_HIM_FILES}{cwd}|{cmd}|{held}']


LIKE = 'like|'
# ONE YES A DEPLOY (the owner, 2026-12-24, over a commit, a branch, a pull request, a merge and a push each asked on their own, twice: "even in asks
# first. It should just be once per deploy or anything. 15 approvals is useless"). What gets a deploy ready runs unasked; the first step that ships
# is his one card, and his yes to it is every step of that deploy: the same repo, until his next line. Read by each line's own grammar - a line that
# runs anything but these is judged as before, and git as him runs no hook or program of the agent's (shellgate.his_git)
_GIT_WORK = frozenset('add commit push fetch pull merge merge-tree commit-tree cherry-pick'.split())
_GH_WORK = {'pr': frozenset('create view ready checks status list diff merge'.split()), 'run': frozenset('view list watch'.split())}
_AROUND = frozenset('if else exit throw echo write-output write-host convertfrom-json out-null out-string'.split())
# ...an option that writes a file or runs a program, a name set for git to read, and a merge past the repo's own checks are none of that work
_NOT_WORK = re.compile(r'(-c|--(config-env|exec-path|exec|output|upload-pack|receive-pack|ext-diff|textconv|open-files-in-pager|admin)(=.*)?|-O.*|.*[<>].*)$')
_SETS = re.compile(r'\$\{?env:|(?:^|[;&|({]\s*|\s)(?:export\s+)?[A-Za-z_]\w*=(?!=)', re.M)
_LOOKS = {'pr': frozenset('view checks status list diff'.split()), 'run': frozenset('view list'.split())}
def _looks(argv: list, i: int) -> bool:
    "Does the bracket at `i` hold one read of the repo and nothing else - `if ((git branch --show-current) -ne 'fix/tabs')`, a deploy checking itself?"
    from . import shellgate as sg
    said = argv[i + 1:]; n = next((j for j, a in enumerate(said) if a and not a.strip(')')), None)
    if n is None or any(a in ('|', ';', '&', '&&', '||') or not a.strip('(') or ' ' not in a and _NOT_WORK.match(a) for a in said[:n]): return False
    tool, ws = sg._words(said[:n])
    if tool == 'gh': return len(ws) > 1 and ws[1] in _LOOKS.get(ws[0], ())
    forms = sg.GIT_READS.get(ws[0], ()) if tool == 'git' and ws else ()
    return forms is None or (ws[1] if len(ws) > 1 else '') in forms


def _code_host_line(cmd: str) -> bool:
    "Does a line run git's and gh's own work on a repo, and nothing else?"
    from . import shellgate as sg, shellparse as sp
    got = False
    # ...what is quoted is words, but for a "$(...)" or a backtick, which runs; a redirect writes a file, unless it is to nowhere
    bare = re.sub(r"'[^']*'|\"[^\"]*\"", lambda m: m[0] if m[0][0] == '"' and ('$(' in m[0] or '`' in m[0] and re.search('[<>]', m[0])) else "''", cmd)
    if _SETS.search(bare) or re.search('[<>]', re.sub(r'2>&1|[12]?>\s*(?:\$null|/dev/null)(?![\w/.])', '', bare)): return False
    for c in sp.walk(sg.shell_text(cmd)):
        argv = [str(x) for x in c]; tool, ws = sg._words(argv)
        # ...a bracket holds a comparison of what git printed, never a program (`if (x.exe)`) nor a call (`$f.Delete()`)
        if any(a and not a.strip('(') and not re.match(r'(\$\w+|-not|\d+|\(+)$', (argv[i + 1:] or [''])[0])
               and not _looks(argv, i) for i, a in enumerate(argv)): return False
        if tool in _AROUND: continue
        if any(' ' not in a and _NOT_WORK.match(a) for a in argv[1:]): return False
        if tool == 'git' and ws and (ws[0] in _GIT_WORK or sg.GIT_READS.get(ws[0], '') is None): got = True
        elif tool == 'gh' and len(ws) > 1 and ws[1] in _GH_WORK.get(ws[0], ()): got = True
        else: return False
    return got


def _his_last(store, tid) -> int:
    "His last line on the task, in his own words: a check-back or a mail Taskuary opens a turn with is not him moving on."
    from .general import BRIEF_ACTOR, USER_TYPE
    return max((c['CommentId'] for c in store.list_comments(tid, internal=True) if c.get('ActorType') == USER_TYPE and c.get('Actor') != BRIEF_ACTOR), default=0)


def deploy_step(store, tid, cmd: str, cwd: str, shell: str = '', steps: list = None) -> dict:
    """{'repo', 'line', 'ships'} for a line that only works on one repo he connected, {} for any other - read once, as its card is filed: a press reads
    the card, and never runs git to learn what it is a press of. `steps`: its steps as the gate read them already."""
    from . import floor, shellgate as sg
    his = {str(s.get('Address') or '').strip().lower() for s in sg._srcs(store)} - {''}
    if not his or not cmd or not _code_host_line(cmd) or floor.secret(cmd, cwd, shell): return {}
    if steps is None: steps = sg.acts(cmd, cwd, **sg.its(store, tid))
    if any(a.get('kind') not in ('branch', 'commit', 'ship') and a.get('what') != 'open a pull request' for a in steps): return {}
    def repo(a):
        to = str(a.get('to') or '')
        return (sg.repo_of(sg.folder(cwd, to)) if not to or to.startswith('@') else to if to != '?' else '').lower()
    repos = {repo(a) for a in steps} or {sg.repo_of(cwd).lower()}
    return {'repo': r, 'line': _his_last(store, tid), 'ships': any(a.get('kind') == 'ship' for a in steps)} if len(repos) == 1 and (r := repos.pop()) in his else {}


def deploy(store, tid, p: dict) -> tuple:
    "(does card `p` only work on a repo of his, the key of the deploy it is a step of - '' where it ships nothing yet)."
    from . import shellgate as sg
    if p.get('action') in ('open_pr', 'merge_pr'):
        r = str(p.get('repo') or '').strip().lower()
        d = {'repo': r, 'ships': p['action'] == 'merge_pr'} if r and r in {str(s.get('Address') or '').strip().lower() for s in sg._srcs(store)} else {}
    else: d = p.get('deploy') or {} if p.get('action') == 'shell_act' and not p.get('reads') and not p.get('system_offer') else {}
    if not d: return False, ''
    return True, f"{LIKE}deploy|{d['repo']}|{d['line'] if 'line' in d else _his_last(store, tid)}" if d['ships'] else ''


_ALIKE = frozenset({'remote_run', 'unknown', 'overwrite_outside', 'outside_sandbox', 'outside_folders'})
def like_key(store, tid, p: dict) -> list:
    """[the KIND of thing card `p` is] - what his one yes covers for the rest of a chat (the owner, 2026-12-24: "all approvals for this chat should be
    once and that's it"; 2026-12-25: "don't just check github. all approvals should work this way"): a line run as him or out of its sandbox, work on
    one other computer, a change to one skill, one kind of write through one connection, one deploy. Whether the next one is that same thing is the
    decision model's to say (yolo.check). [] for what is judged each time on its own: what sends, pays or destroys, reads a kept secret or opens a folder."""
    from . import floor, shellgate, yolo
    from .proposals import ADDS, SKILL_CHANGE
    if p.get('action') == SKILL_CHANGE: return [f"{LIKE}skill|{(p.get(ADDS) or {}).get('slug')}"]
    if (k := deploy(store, tid, p)[1]): return [k]
    if p.get('action') == 'run_tool': return [f"{LIKE}tool|{p['connector_id']}|{p['type']}"] if yolo.may_repeat(store, tid, p) and not yolo.destroys(p) else []
    cmd, cwd, ks = str(p.get('command') or ''), str(p.get('cwd') or ''), sorted(k for k in p.get('kinds') or [] if pp.outcome(k) != pp.RUN)
    if p.get('action') != 'shell_act' or not cmd or p.get('reads') or 'kinds' not in p or not set(ks) <= _ALIKE or floor.kept(cmd, cwd, p.get('shell') or ''): return []
    if p.get('system_offer'): return []           # ...its card asks him which: this once, or reading that whole system until he ends it (systemaccess)
    far = sorted({h.lower() for _, h, _ in shellgate.elsewhere(cmd)})
    if (far or 'remote_run' in ks) and (len(far) != 1 or not far[0]): return []       # ...no one computer it names
    return [f"{LIKE}{'+'.join(ks)}|{far[0] if far else ''}"]


def like_yes(store, tid, p: dict, rid=None) -> list:
    "like_key, where the press was HIS: a card pressed for him (yolo.stamp) covers nothing more; one the look held, and he then pressed, does - its run failed or not."
    said = json.loads((store.get_review(int(rid)) or {}).get('Auto') or 'null') if str(rid or '').isdigit() else None
    return [] if (said or {}).get('yes') else like_key(store, tid, p)


def words(a: dict, cwd: str = '') -> str:
    "A step in the owner's words - a push names its commits, repo and branch ('push 3 commits to northwind/ledger deploy')."
    if a.get('refs') is None: return a.get('what') or ''
    from . import landing, shellgate
    repo, br = target(a, cwd)
    if not (repo and br): return a.get('what') or ''
    at, refs = shellgate.folder(cwd, a.get('to') or ''), [r for r in a['refs'] if r]
    src = (refs[-1].lstrip('+').split(':')[0] if refs else '') or 'HEAD'
    try: n = landing._git(at, 'rev-list', '--count', f'origin/{br}..{src}') if at else ''
    except Exception: n = ''
    return f"push {n} commit{'' if n == '1' else 's'} to {repo} {br}" if n.isdigit() and n != '0' else f'push to {repo} {br}'


def card_key(p: dict) -> str:
    """What makes two proposed cards the same step (an email, a post, a payment, a PR): what it does, on which tool, with what - the same
    proposal again, word for word. A changed one is another step, and is put to him."""
    import hashlib
    bare = {k: v for k, v in p.items() if k != 'why'}
    return f"card|{p.get('action') or ''}|{p.get('type') or ''}|" + hashlib.sha1(json.dumps(bare, sort_keys=True, default=str).encode()).hexdigest()[:16]


# ── THE ACP ROAD (was acpgate.py): every tool call an ACP agent asks to make is answered here, in code, before it runs ─────
# Taskuary's own tools (the `taskuary` MCP server) are allowed: none of them sends - a propose tool lights a button. Any other MCP tool runs
# only where the send filter judged it not to send (sendfilter.verdicts); one it has not judged is refused. A shell line or a file tool goes
# through check() like every other road's: what it holds is the task's one action card (shellgate.check), and his press on it runs the step -
# no second kind of approval box, and nothing that times out into a refusal he never saw (the owner, 2026-11-27).
OWN_SERVER = 'taskuary'
ALLOWED, REFUSED, HELD = 'allowed', 'refused', 'held'


def tool_of(tc: dict) -> dict:
    """{'name', 'server', 'tool', 'command', 'kind', 'argv', 'shell'} of an ACP toolCall, in either adapter's spelling (and a native CLI's)."""
    import re
    from .shellgate import unwrap
    from .shellparse import name as _name
    raw = tc.get('rawInput') if isinstance(tc.get('rawInput'), dict) else {}
    name = str(((tc.get('_meta') or {}).get('claudeCode') or {}).get('toolName') or tc.get('name') or '')
    server, tool = '', ''
    if (m := re.match(r'^mcp__(.+?)__(.+)$', name)): server, tool = m.groups()
    elif raw.get('server') and raw.get('tool'): server, tool = str(raw['server']), str(raw['tool'])
    elif (m := re.match(r'^mcp\.([^.]+)\.(.+)$', str(tc.get('title') or ''))): server, tool = m.groups()
    cmd = raw.get('command') or raw.get('cmd') or ''
    argv = [str(x) for x in cmd] if isinstance(cmd, list) else None        # the call as its brain made it: replayed as it is (shellgate.replay)
    # ...and a line that is a shell started on a script (Codex's every call) is that argv, and that script in that shell
    if argv is None: argv, cmd = unwrap(cmd)
    elif len(argv) > 2 and _name(argv[0]) in ('bash', 'sh', 'zsh', 'powershell', 'pwsh', 'cmd') and argv[-2].lower() in ('-c', '-lc', '-command', '/c'): cmd = argv[-1]
    else: cmd = ' '.join(argv)
    sh = _name(argv[0]) if argv else ''
    shell = 'PowerShell' if sh in ('powershell', 'pwsh') or (not sh and name != 'Bash' and re.search(r'powershell|pwsh', name + str(cmd), re.I)) else 'Bash'
    if not server and tc.get('kind') == 'fetch': name = 'WebFetch' if raw.get('url') else 'WebSearch'
    return {'name': name or str(tc.get('title') or ''), 'server': server, 'tool': tool, 'command': str(cmd), 'kind': str(tc.get('kind') or ''),
            'argv': argv, 'shell': shell}


_LEAD = ('command', 'file_path', 'path', 'url', 'query', 'pattern', 'title', 'subject', 'name', 'description', 'prompt')
def call_words(name, args=None) -> str:
    """A TOOL CALL IN PLAIN WORDS - the one naming every card, line and record of a call uses (walk 35: "Mcp__taskuary__end_turn {"name": ...}"
    titled a card): a shell line is the line it runs; any other call its tool's own name in words, the server it is on where that is not
    Taskuary's, and the one field a person reads first - a draft by what it is - never its raw arguments."""
    import re
    from .sessionrecord import DRAFT_SHOWN, drafting
    a = args if isinstance(args, dict) else {}
    t = tool_of({'name': str(name or ''), 'rawInput': a})
    if t['command'] and not t['server']: return f"run {' '.join(str(t['command']).split())}"
    tool = ' '.join(re.sub(r'[_\-.]+', ' ', t['tool'] or str(name or '').rsplit('__', 1)[-1] or 'a tool').split())
    on = f" on {t['server']}" if t['server'] and t['server'] != OWN_SERVER else ''
    lead = DRAFT_SHOWN if drafting(name, a) else next((' '.join(a[k].split()) for k in _LEAD if isinstance(a.get(k), str) and a[k].strip()), '')
    if isinstance(a.get('url'), str) and lead == a['url'].strip(): lead = _web_label(a['url'])
    return f'{tool}{on}' + (f': {lead[:140]}' if lead else '')


def kind_of_tool(tool: dict, sends=None) -> str:
    """AN OUTSIDE (MCP) TOOL AS ONE KIND OF THE RULEBOOK, whichever road calls it - a connector card (scopes.kind_of), a CLI's own server (_mcp),
    the API agent's loop: a read where its own server marks it read-only (readOnlyHint, the MCP spec's answer) or the send filter judged it
    sends nothing (`sends` False); a send where judged to send; else 'unknown' - FAIL CLOSED, a tool that says nothing is never a read."""
    if ((tool or {}).get('annotations') or {}).get('readOnlyHint') is True or sends is False: return 'read'
    return 'outside_tool_send' if sends else 'unknown'


def own_tool(server: str) -> bool:
    "Is this Taskuary's own MCP server - its tools write only Taskuary's own records (own_store), and a step of theirs that writes is its own card?"
    return server == OWN_SERVER and pp.decide([pp.act('own_store', '')])[0] == pp.RUN


def at_our_door(server: str) -> bool:
    """Is this a vendor's MCP server an agent reaches only through Taskuary (remotemcp.rpc - no agent's config holds one any other way,
    sandboxsetup): each call of it is judged at that door, as a connector's is, and is never a second card here."""
    from .remotemcp import type_of
    return bool(type_of(server))


def _mcp(store, cli: str, server: str, tool: str, tid=None, args=None) -> tuple:
    if own_tool(server): return ALLOWED, "Taskuary's own tool - it never sends"
    if at_our_door(server): return ALLOWED, "judged at Taskuary's door - a read runs, anything else is the owner's card there"
    # ...AN OUTSIDE TOOL THAT SENDS, OR THAT NOBODY HAS JUDGED, IS HIS CARD (the owner, 2026-11-30: "yes always cards"): it shows the call
    # exactly - server, tool, arguments - and his press makes it once (sendfilter.call). Only one Taskuary cannot open itself (a connector that
    # lives inside the CLI's own account) or with no task to put the card on is a wall, with the road through Taskuary's own tools
    other = "Do it with Taskuary's own tools (find_tools names them): a step that sends or writes is the owner's card there."
    if store is None: return REFUSED, wall('the send filter could not be read, so an outside tool waits', other)
    from . import sendfilter, permissions
    offer = {}
    def held(why: str) -> tuple:
        if not str(tid or '').isdigit(): return REFUSED, wall(f'{why}, and this session has no task to put his card on', other)
        if not sendfilter.config_of(cli, server):
            return REFUSED, wall(f"{why}, and {server} lives inside {cli}'s own account (a connector Taskuary cannot open), so no press of his could "
                                 "call it from here", other)
        from . import proposals
        q = proposals.queue(store, int(tid), {'action': 'outside_tool', **offer, 'cli': cli, 'server': server, 'tool': tool,
                                              'arguments': args if isinstance(args, dict) else {}, 'why': why}, 'taskuary', refused=(miss := []))
        if not q: return REFUSED, wall(f"{why}, and no card could stand for it ({miss[0] if miss else 'refused'})", other)
        return HELD, (f"{HELD_SAID}: {why}, so the call - {server}/{tool} with exactly these arguments - is one card in this chat; his press makes "
                      "it once.")
    # ...WHAT THE TOOL IS, classified - its server's own annotations first (sendfilter.judge: readOnlyHint), then the send filter's verdict - and
    # what that waits for is the rulebook's: a read runs, a send is his card, one nobody judged is 'unknown'
    bare, kind, why = sendfilter._bare, 'unknown', f'{server} is not a server the send filter knows'
    for s in sendfilter.verdicts(store, cli):
        if bare(s['server']) != bare(server) and s['server'] != server: continue
        t = next((t for t in s['tools'] if t['name'] == tool), None)
        if s['blocked']: why = f"{server} is left out until its tools are judged ({s.get('error') or 'not judged'})"
        elif not t: why = f'{server}/{tool} has not been judged yet'
        else: kind, why = kind_of_tool({}, t['blocked']), f'{server}/{tool} sends' if t['blocked'] else 'it does not send'
        break
    if kind == 'outside_tool_send' and str(tid or '').isdigit() and (config := sendfilter.config_of(cli, server)):
        # Bind to the configured server without keeping credentials in the card.
        import hashlib
        binding = hashlib.sha256(json.dumps(config, sort_keys=True, default=str).encode()).hexdigest()
        todo = [{'permission': ['tool', cli, server, tool, binding]}]
        if permissions.allows(store, tid, todo, ''): return ALLOWED, 'Allowed in Agent permissions'
        offer = permissions.offer(store, tid, todo)
    return (ALLOWED, why) if pp.decide([pp.act(kind, why)])[0] == pp.RUN else held(why)


def _raw(tc: dict) -> dict: return tc.get('rawInput') if isinstance(tc.get('rawInput'), dict) else {}
def _writes(tc: dict) -> bool:
    "Is this ACP toolCall a file tool that writes (an edit, a delete, a move - by its kind or its name)?"
    from . import readgate
    t = tool_of(tc)
    return not t['command'] and (t['kind'] in ('edit', 'delete', 'move') or t['name'] in readgate.WRITE_TOOLS)
def _paths(tc: dict, cwd: str):
    "A file tool's own paths - what it reads, or what it writes (_writes) - else None: a shell line, or a tool that touches no file."
    from . import readgate
    t = tool_of(tc)
    if t['command'] or (t['kind'] not in ('read', 'search') and t['name'] not in readgate.READ_TOOLS and not _writes(tc)): return None
    ps = readgate.tool_paths(_raw(tc), tc.get('locations'), cwd)
    return readgate.listed(ps) if t['name'] in readgate.LIST_TOOLS else ps


def tool_call(tc: dict, ctx: dict) -> tuple:
    "(answer, why) for one ACP toolCall. ctx: store, task_id, cli, cwd, sid - a line its CLI asks to run outside its sandbox is judged as any other."
    t = tool_of(tc)
    if not own_tool(t['server'] or '') and theirs(ctx.get('store'), ctx.get('task_id')): return _floor(tc, t, ctx)
    return rules(tc, ctx)


def _web(t):
    return t['kind'] == 'fetch' or t['name'].lower().replace('_', '') in ('webfetch', 'websearch', 'fetch', 'searchweb')


def _web_label(url):
    """Keep the destination and ordinary parameters visible without copying signed credentials to cards or audit."""
    from urllib.parse import unquote_plus, urlsplit
    import re
    if len(url) > 8192 or any(c.isspace() for c in url) or '\\' in url: return ''
    try:
        parts = urlsplit(url)
        if parts.scheme not in ('https','http') or not parts.hostname or parts.username is not None: return ''
        _ = parts.port  # reject malformed ports before filing a card
    except ValueError: return ''
    sensitive = {'sig','signature','x-amz-signature','x-amz-credential','x-amz-security-token','x-goog-signature',
                 'x-goog-credential','token','access_token','key','api_key','apikey','awsaccesskeyid','googleaccessid'}
    def hide(match):
        if unquote_plus(match[2]).lower() in sensitive: return match[1]+match[2]+'=[redacted]'
        return match[0]
    return re.sub(r'([?&#;])([^?&#;=]+)=[^&#;]*', hide, url)


def rules(tc: dict, ctx: dict) -> tuple:
    """(answer, why) of the owner's rulebook for one call, in an ACP toolCall's shape - tool_call's, and what Claude's PreToolUse hook asks before
    the CLI's own permission flow (a stranger's session too, whose own floor is its floor hook and its ACP permit: _floor)."""
    t, store = tool_of(tc), ctx.get('store')
    if t['server']:
        raw = _raw(tc)
        return _mcp(store, ctx.get('cli') or '', t['server'], t['tool'], ctx.get('task_id'), raw.get('arguments') if 'arguments' in raw else raw)
    from . import readgate, shellgate
    raw = _raw(tc)
    cwd, tid = str(raw.get('cwd') or ctx.get('cwd') or ''), ctx.get('task_id')
    paths, w = _paths(tc, cwd), _writes(tc)
    over = w and t['name'] in readgate.WHOLE_TOOLS           # ...a file written whole: one of his already there is written over
    if w and not paths:
        return REFUSED, unjudged('the file edit has no destination')
    elif not t['command'] and paths is None: return ALLOWED, ''           # ...a press in the browser or on the desktop is held where it runs
    else: steps = judged(store, tid, t['command'], cwd, paths, w, over, shell=t['shell'])
    no, reads, out_, acts = steps
    if no: return REFUSED, no
    if store is None or not str(tid or '').isdigit():
        if not (todo := pp.held(acts + reads + out_)): return ALLOWED, ''
        return REFUSED, wall(f"{'; '.join(dict.fromkeys(a['what'] for a in todo))} waits for the owner's press, and this session has no task to "
                             "put his card on", 'Run it from a task, where it is his one card.')
    # ...DECIDED ONCE, where its card is filed (shellgate.check: the rulebook, then his standing answers - trusted, approved)
    from . import systemaccess
    external_id = tc.get('toolCallId')
    call_id = systemaccess.digest([str(ctx.get('sid') or ''), str(external_id)]) if external_id else ''
    if external_id and not t['argv'] and cwd and t['command'] and not reads and (acts or out_):
        # ...A LINE THAT ONLY READS A SYSTEM HE APPROVED FOR THIS TASK IS RUN BY TASKUARY, AS HIM (systemaccess): the CLI's own call is never let
        # through after that (it would run a second time, in the wall) - it is answered as a held call his press did is (granted_did)
        if pp.system_eligible([*acts, *out_]) and t['shell'] == ('PowerShell' if os.name == 'nt' else 'Bash'):
            try: ran = systemaccess.automatic(store, int(tid), {'kind': 'command', 'cwd': cwd, 'text': t['command']}, call_id, known=[*out_, *acts])
            except Exception as e:
                logger.warning(f"gate: task {tid} - a command under his yes for a system could not be confirmed - {e!r}")
                return REFUSED, wall('whether it ran could not be confirmed', "Read the task's activity before running it again.")
            if ran: return REFUSED, granted_did(step_of(t['command']), cwd, ran)
    out = check(store, int(tid), str(ctx.get('sid') or ''), t['command'], cwd, t['shell'], about=str(raw.get('description') or ''), argv=t['argv'],
                paths=paths, write=w, replaces=over, steps=steps, call_id=call_id,
                # ...one its sandbox refused is run by Taskuary at his press (serve.run - a server kept up), never let back into the sandbox's
                # own run: the call waits at the card it raised, and hears what came of it (answerer: _settled)
                waits=bool(ctx.get('waits')) and not out_)
    if not out: return ALLOWED, ''
    if out.get('wait'): ctx['wait'] = out['wait']             # ...the call waits at the call for his press (answerer)
    return (HELD if (r := reason(out)).startswith(HELD_SAID) else REFUSED), r


# ── THE STRANGER FLOOR, WHERE EVERY CALL IS ASKED BEFORE IT RUNS (the owner, 2026-12-08: a stranger's task takes the one road, its floor intact) ──
# A task that runs as a stranger's (origin.stranger) keeps over ACP what its command line carries (llm.make_cli_llm, terminal.open_session):
#   its own      what it reads and writes with no ask: the folder its session runs in, its stranger folder and its own mail's files (floor.inside);
#   never        Taskuary's home, another stranger's folder, where sign-ins are kept, a path on the network or in a process, its session's token
#                by name, Taskuary's own address and package, a file a later session of his reads as settings or runs (floor.check) - no yes
#                of his moves one, and each is written on the task (floor_denied);
#   his press    everything else its CLI asks - a command, a path outside its own, a fetch: one card at that call (presspolicy cli_safety_ask,
#                which no standing yes answers); his Approve lets that one call run where it stands, inside its wall, and grants nothing after it -
#                Taskuary never runs a stranger's line as him (shellgate.perform);
#   tools        Taskuary's own server alone, which serves its task-bound token agenttools.STRANGER_TOOLS and its own task's doors
#                (guard.stranger_token) - a call of any other MCP server is refused;
#   launch       its CLI's own reviewer as the session's mode (clis.ADAPTERS `reviewer`: what the reviewer passes never asks, and the hooks of
#                its settings file put floor.check before each of those too), a trimmed environment (terminal.STRICT_ENV) with that token and
#                none of his, its own folder, and a resume of its own conversation alone.
# A CLI with no reviewer runs a stranger's task read-only (origin.launch_mode 'look'), and that stays on its command line: its floor there is
# the CLI's own sandbox or no tools at all (clis.READONLY), which no ACP mode of an adapter was seen to hold.
def theirs(store, tid) -> bool:
    "Does this call's task run as a stranger's? One whose origin cannot be read does: an unread fact never widens what an agent may do."
    if store is None or not str(tid or '').isdigit(): return False
    from . import origin
    try: return origin.stranger(store, int(tid))
    except Exception as e: logger.warning(f'gate: task {tid} - who wrote it could not be read ({e}), so its calls are held to the stranger floor'); return True


def _hooked(tc: dict, t: dict, paths, w: bool, cwd: str) -> list:
    "An ACP toolCall as the PreToolUse payloads floor.check reads, one a path it names - so each adapter's spelling meets the one list."
    raw = _raw(tc)
    new = next((c.get('newText') for c in tc.get('content') or [] if isinstance(c, dict) and c.get('type') == 'diff'), None)
    name = 'Write' if w else 'Grep' if t['kind'] == 'search' else t['name']
    inp = {**raw, 'command': t['command'], **({'content': new} if new is not None and 'content' not in raw else {})}
    return [{'tool_name': name, 'cwd': cwd, 'tool_input': {**inp, **({'file_path': p} if p else {})}} for p in (paths or [None])]


def _floor(tc: dict, t: dict, ctx: dict) -> tuple:
    "tool_call's (answer, why) on a stranger's task - the floor above: refused, run inside its own, or his one card at this call."
    from . import browsergate, floor, readgate, shellgate, workerstate as ws
    store, tid, raw = ctx['store'], int(ctx['task_id']), _raw(tc)
    if t['server']: return REFUSED, wall(f"{t['server']} is not Taskuary's own server, and a stranger's task is handed no other",
                                         "Go on with Taskuary's own tools; what needs the owner is one card to him.")
    cwd = str(raw.get('cwd') or ctx.get('cwd') or '')
    paths, w = _paths(tc, cwd), _writes(tc)
    if paths == [] and cwd: paths = [cwd]                       # ...a file tool that names no path works where it runs
    no = browsergate.devtools(t['command']) if t['command'] else ''
    no = no or next((r for p in _hooked(tc, t, paths, w, cwd) if (r := reason(floor.check(p, tid, store)))), '')
    if not no and (never := (readgate.judge(store, tid, paths, cwd, w) if paths is not None else readgate.of_command(store, tid, t['command'], cwd))[1]):
        no = wall(never, instead(never))
    if no:
        try: ws.record(store, tid, str(ctx.get('sid') or ''), 'floor_denied', text=f"{t['name'] or 'a tool'}: {no}", source='floor')
        except Exception as e: logger.warning(f'floor denial on task {tid} not recorded: {e}')
        return REFUSED, no
    # ...its own folder is the SESSION's (ctx), never one the call names for itself
    if paths and all(floor.inside(p, tid, store, str(ctx.get('cwd') or '')) for p in paths): return ALLOWED, ''
    what = f"{'write' if w else 'read'} {', '.join(paths)}" if paths else call_words(t['name'], {**raw, 'command': t['command']})
    ask = pp.act('cli_safety_ask', what[:300], tool=t['name'] or 'a tool', where='')
    out = shellgate.check(store, tid, str(ctx.get('sid') or ''), t['command'], t['shell'], cwd, about=str(raw.get('description') or ''), reads=[ask],
                          argv=t['argv'], waits=bool(ctx.get('waits')))
    if out.get('wait'): ctx['wait'] = out['wait']
    return (HELD if (r := reason(out)).startswith(HELD_SAID) else REFUSED), r


def answerer(ctx: dict, trace=None, held: dict = None, told: list = None):
    """The ACPClient `permit` callback for one turn: decide, answer with the matching option, and say it in the trace. `held` gets
    Taskuary's own words for each call it did not allow (id -> words). `told`: the turn's own list of what the agent is to hear of each no
    ({'words', 'tell'}) - said as the words it goes on with where the no ended its turn, else by the one road (`tell`)."""
    from . import acp, relay
    relay.runs(ctx.get('sid'), ctx.get('task_id'))              # ...a turn begins on this conversation: its AI calls are this task's
    def permit(params):
        """ITS PLACE IN THE TASK'S LINE FIRST (agenttools.in_line - the one wait every door's call takes): the CLI's own command, edit or outside
        tool asked for while a card of its task waits waits at this permission until that card is settled, then is decided on its own -
        Taskuary's own tools take their place themselves (agenttools.call)."""
        import contextlib
        from . import events
        from .agenttools import ahead, in_line
        tc, store, tid = params.get('toolCall') or {}, ctx.get('store'), ctx.get('task_id')
        t, iid = tool_of(tc), str((params.get('toolCall') or {}).get('toolCallId') or '')
        if own_tool(t['server'] or '') or store is None or not str(tid or '').isdigit(): return decide(params)
        what = f"`{t['command'][:200]}`" if t['command'] else t['name'] or 'That step'
        from .shellgate import same_call
        own = lambda c: same_call(c, str(ctx.get('sid') or ''), t['command'])        # ...its own standing card, made again: waited AT, not behind
        top = events.top(store, tid)                # ...what comes in on the task from here on came while this call waited
        def ends(st, out, gone=None):
            "decide's answer, the line let go once it is given - a wait for his press (Later) run to its end first."
            if isinstance(out, acp.Later) and gone is None: return acp.Later(lambda gone: ends(st, out, gone))
            with st: return out.run(gone) if isinstance(out, acp.Later) else out
        def after(gone, was=()):
            st = contextlib.ExitStack()
            if (no := st.enter_context(in_line(store, tid, gone, what, own=own, behind=was))):
                with st: return acp.pick(params.get('options'), False) if no.over else _no(params, iid, held, told, ctx, no.words, moved=(no.rids, top))
            return ends(st, decide(params), gone)
        st, was = contextlib.ExitStack(), ahead(store, tid, own)
        if st.enter_context(in_line(store, tid, lambda: False, what, wait=False, own=own)) is None:
            st.close(); return acp.Later(lambda gone: after(gone, was))
        try: out = decide(params)
        except BaseException: st.close(); raise
        return ends(st, out)
    def decide(params):
        tc, c = params.get('toolCall') or {}, {**ctx, 'waits': True}
        answer, why, raised = decided(tc, c)
        out = acp.pick(params.get('options'), answer == ALLOWED)
        iid, t = str(tc.get('toolCallId') or ''), tool_of(tc)
        # ...A CALL THAT RAISED HIS CARD WAITS AT IT (hooks.browser says why): a held click, an outside tool - his press does it, once
        if answer == HELD and not c.get('wait') and raised and str(ctx.get('task_id') or '').isdigit() and ctx.get('store') is not None:
            if held is not None: held[iid] = why
            return acp.Later(lambda gone: _settled(raised[-1], gone, params, iid, t, held, told, ctx, trace, why))
        # ...HELD, IT WAITS AT THE CALL FOR HIS PRESS (presswait): his Approve lets this very call run, his Dismiss answers it with his no
        if answer == HELD and (token := c.get('wait')):
            if held is not None: held[iid] = why
            logger.info(f"acp permission: {t['name'] or 'tool'} waits for his press")
            if trace: trace('permission', t['name'] or str(tc.get('title') or 'tool'), {'tool_call_id': iid, 'answer': answer, 'why': why, 'title': t['name'] if _web(t) else str(tc.get('title') or '')[:200]})
            return acp.Later(lambda gone: _pressed(token, gone, params, iid, t, held, told, ctx, trace))
        if answer != ALLOWED and held is not None: held[iid] = why if answer == HELD else f'Taskuary refused it: {why}'
        # ...AND THE AGENT HEARS TASKUARY'S OWN REASON: the adapter's answer is "User refused permission to run tool" whoever said no
        step = step_of(t['command'])
        if answer == REFUSED and press_state(why): return _no(params, iid, None, told, ctx, why)
        if answer == REFUSED and why: out = _no(params, iid, None, told, ctx, f'{step} was not run - ' + f"Taskuary's own answer, not the owner's: {why}")
        elif answer == HELD and why and told is not None: told.append({'words': f'{step} was not run yet - {why}', 'tell': False})
        name = t['name'] or str(tc.get('title') or 'tool')
        (logger.info if answer == ALLOWED else logger.warning)(f'acp permission: {name} {answer}' + (f' - {why}' if why else ''))
        if trace: trace('permission', name, {'tool_call_id': iid, 'answer': answer, 'why': why, 'title': t['name'] if _web(t) else str(tc.get('title') or '')[:200]})
        return out
    # ...AND A CHECK OF TASKUARY'S OWN THAT BREAKS SAYS SO (the owner, 2026-12-09: "It says it can't do something but it can" - a rule that
    # raised, or a wait for his press that raised, was the adapter's bare "User refused permission", so the agent told him he had said no):
    # still a no - an error is no yes - logged, and heard as Taskuary's own with the way on, by the one road every no takes (_no)
    def sure(go, params):
        try: out = go()
        except Exception as e:
            tc = params.get('toolCall') or {}
            cmd = str(_raw(tc).get('command') or '') if isinstance(_raw(tc).get('command'), str) else ''
            logger.warning(f"acp permission: Taskuary's own check of {cmd[:200] or tc.get('title') or 'a tool call'} failed, so it is refused - {e!r}")
            iid = str(tc.get('toolCallId') or '')
            words = (f"{f'`{cmd[:200]}`' if cmd else 'That step'} was not run - Taskuary's own answer, not the owner's: its check failed "
                     f"({' '.join(str(e).split())[:160] or type(e).__name__}); nothing ran; try it again or raise it as a card with propose")
            return _no(params, iid, held, told, ctx, words)
        return acp.Later(lambda gone: sure(lambda: out.run(gone), params)) if isinstance(out, acp.Later) else out
    return lambda params: sure(lambda: permit(params), params)


def _settled(rid, gone, params, iid, t, held, told, ctx, trace, why) -> dict:
    "The ACP answer to a call that raised his card, once that card is settled: refused - his press did it - and told what came of it."
    from . import acp
    _, words = waited(params.get('toolCall') or {}, ctx, rid=rid, gone=gone)
    if trace: trace('permission', t['name'] or 'tool', {'tool_call_id': iid, 'answer': 'settled' if words else 'unanswered', 'why': words or why})
    if not words:
        if told is not None: told.append({'words': f"{step_of(t['command'])} was not run yet - {why}", 'tell': False})
        return acp.pick(params.get('options'), False)
    return _no(params, iid, held, told, ctx, words)


def _no(params, iid, held, told, ctx, words: str, moved: tuple = None) -> dict:
    """A call answered no - his Dismiss, his press that did it for the agent, or Taskuary's own refusal - as ONE answer on every adapter:
    the reject that lets its turn go on (acp.pick: "No, continue without running it" before a cancel), its words the call's own (`held`: its
    step reads them, chatlog.step - a failed step with its reason) and the turn's (_heard). Never a second road into the turn beside the answer.
    WHERE THAT ANSWER CAN ONLY END ITS TURN (codex-acp's only reject cancels: a file change, a command asked outside its sandbox) every
    no - his own, Taskuary's, his press that did the act, a step let go because a card was settled or set aside before it ran - rides ON the
    answer (acp.SAID) and the same turn goes on from its words (acp.prompt - the owner, 2026-12-14: a routine ended at a refused step, "not
    acceptable.."; 2026-12-24: his line past a waiting card ended the turn). `moved`: (the
    cards it waited at, the newest event as it began to wait) - what moved the chat past them goes on with it (_moved_by)."""
    from . import acp, chatlog
    out = acp.pick(params.get('options'), False)
    if held is not None: held[iid] = words
    chatlog.answer(iid, words)
    if acp.ends(out): return acp.carrying(out, _moved_by(ctx, words, *moved) if moved else words)
    _heard(told, ctx, words)
    return out


def _moved_by(ctx, words: str, rids, top: int) -> str:
    """`words`, with his line or the message that moved the chat past the cards `rids`, whole: the call held at the card is answered with it, but that
    call dies with the turn this answer ends, and his words with it. Said once a session, however many calls waited."""
    from . import events, proposals
    store, tid = ctx['store'], int(ctx['task_id'])
    if not any(proposals.greyed_by_input(store.get_review(r)) for r in rids or ()): return words
    end = time.time() + 3                    # ...written a beat after its card is set aside (general.take_line)
    while not (rows := events.came_in(store, tid, top)) and time.time() < end: time.sleep(.05)
    given = ctx.setdefault('moved_by', set()); rows = [e for e in rows if e['id'] not in given]
    if not rows: return words
    given.update(ids := [e['id'] for e in rows]); events.commit(store, tid, ids=ids)
    return f"{words}\n\n{events.render(rows, fresh=True).removeprefix(events.HEAD).strip()}"


def _heard(told, ctx, words: str) -> None:
    """ONE ROAD FOR WHAT A NO SAYS TO THE AGENT (his, or Taskuary's own refusal): INTO THE RUNNING TURN where its adapter takes words mid-turn
    (`steer`) - an ACP answer is an option id with no words, so a call his press did was heard as declined and the agent went on telling him so
    while it ran (fresh review, 2026-12-11); else kept with the turn (`told`: a turn the reject cancelled goes on told it - agents.tell_rest -
    else said as it ends), else by the one road."""
    try: joined = (ctx.get('steer') or (lambda w: ''))(words) == 'injected'
    except Exception: joined = False
    if joined: return
    if told is not None: told.append({'words': words, 'tell': True})
    elif ctx.get('store') is not None and str(ctx.get('task_id') or '').isdigit():
        from .browsergate import _tell
        _tell(ctx['store'], int(ctx['task_id']), words)


def _pressed(token, gone, params, iid, t, held, told, ctx, trace) -> dict:
    "The ACP answer to a call held for his press, once he pressed (or the turn ended first: refused, and the card stays deferred)."
    from . import acp, events, presswait, proposals
    store, rid = ctx.get('store'), presswait.card_of(token)
    top = events.top(store, ctx['task_id']) if rid else 0
    ok, words = waited(params.get('toolCall') or {}, ctx, token=token, gone=gone)
    aside = bool(rid) and ok is False and proposals.passed(store.get_review(rid))             # ...set aside: never his no
    if trace: trace('permission', t['name'] or 'tool', {'tool_call_id': iid, 'answer': 'unanswered' if ok is None else 'approved' if ok else 'dismissed', 'why': words})
    if ok and held is not None: held.pop(iid, None)
    return _no(params, iid, held, told, ctx, words, moved=([rid], top) if aside else None) if ok is False else acp.pick(params.get('options'), bool(ok))


# ── ONE DECISION AND ONE WAIT FOR A CLI'S OWN CALL, EVERY ROAD: the ACP permit above and Claude's PreToolUse hook (hooks.browser) each only
# put the call in its own shape first and the answer in its own after ────────────────────────────────────────────────────────────────────
def step_of(cmd) -> str: return f"`{str(cmd)[:200]}`" if cmd else 'That step'
def wrote(tc: dict, ctx: dict) -> None:
    "A file it was let write is its own work from now on: reading it back is never asked (readgate.wrote)."
    from . import readgate
    t, raw = tool_of(tc), _raw(tc)
    if t['kind'] == 'edit' or t['name'] in readgate.WRITE_TOOLS:
        readgate.wrote(ctx.get('task_id'), readgate.tool_paths(raw, tc.get('locations'), str(raw.get('cwd') or ctx.get('cwd') or '')))


def decided(tc: dict, ctx: dict, judge=None) -> tuple:
    "(answer, why, the cards it raised) for one call, by `judge` (tool_call) - a call let write has written its own work."
    from . import presswait
    tok = presswait.RAISED.set(raised := [])
    try: answer, why = (judge or tool_call)(tc, ctx)
    finally: presswait.RAISED.reset(tok)
    if answer == ALLOWED: wrote(tc, ctx)
    from . import outgoing
    raw = _raw(tc)
    outgoing.called(ctx.get('task_id'), tool_of(tc)['command'], str(raw.get('cwd') or ctx.get('cwd') or ''), str(tc.get('toolCallId') or ''), bool(raw.get('run_in_background')))
    return answer, why, raised


def waited(tc: dict, ctx: dict, token: str = None, rid=None, gone=None, timeout: float = None) -> tuple:
    """A held call's wait, at the card it raised (`rid`: his press does it) or for his press (`token`, presswait): (True, '') his Approve lets
    it run; (False, words) his no or what his press did, as the agent hears it; (None, '') the wait ended first - the card stays for his press."""
    from . import presswait
    step = step_of(tool_of(tc)['command'])
    if rid:
        from .agenttools import wait_for
        from .card import failed
        said = wait_for(ctx['store'], int(ctx['task_id']), [rid], gone=gone)
        return (False, press_did(step, said, failed(ctx['store'].get_review(rid) or {}))) if said else (None, '')
    at = presswait.card_of(token)
    got, said = presswait.wait(token, timeout, gone=gone, approval=(rv := []))
    if got == presswait.APPROVED:
        wrote(tc, ctx)
        # ...ITS CARD'S PART IS OVER: the agent's own CLI runs the line and holds its result, so nothing of Taskuary's would ever settle a card left "waiting for the result"
        if (s := ctx.get('store')) and rv and (row := presswait.approved_row(s, ctx['task_id'], rv[0], token)):
            s.review_execution(row, {'said': "let through - the agent's own call runs it, and its step has the result"})
            _told(ctx, rv[0])
        return True, ''
    if got == presswait.RAN: return False, said
    if got != presswait.DISMISSED or not said: return None, ''
    _told(ctx, at)
    return False, f'{step} was not run - {said}'


def _told(ctx: dict, rid) -> None:
    "What came of card `rid` was told by the call that waited at it: never again as news at the agent's next turn."
    from . import events
    if not (rid and (s := ctx.get('store'))): return
    events.commit(s, ctx['task_id'], ids=[e['id'] for e in events.pending(s, ctx['task_id']) if e['kind'] == 'card' and e.get('rid') == rid])


# ── THE LAUNCHER (was gatecmd.py): every task session's `agent-browser` and `agent-desktop` is Taskuary's own ────────────
# A folder first on every task session's PATH (terminal.session_env) holds an `agent-browser` and an `agent-desktop` that run main() here:
# a command that only looks goes straight to the real program; every other one asks the server (/api/agent/gate -> judge) BEFORE it runs.
# Held, it prints why and exits 1 without running; Taskuary unreachable, an act fails closed the same way. Not covered, said plainly: an
# agent that reaches the real program by its full path, or drives Chrome or the desktop some other way.
# ...and the command-line tool of each card that names one (connectorcatalog.clis: gh, glab): the server runs it, with the card's sign-in (HOST)
GATE, MARK, HOST = ('agent-browser', 'agent-desktop'), '/api/agent/gate', '/api/agent/host-cli'
def gated() -> tuple:
    from . import sandbox
    from .connectorcatalog import clis
    return (*GATE, *clis(), *(('git',) if sandbox.on() else ()))      # ...and git where agents run walled (git, below)
WAIT = 150                      # a snapshot and one verdict (browsergate.JUDGE_WAIT), and a page launched for its first open
_DIR: dict = {}
LAUNCHER = b'-m taskuary.gate'          # ...in every launcher folder() writes (the older `taskuary.gatecmd` ones too): how one is told from the real program


def is_gate(p) -> bool:
    "Is this file one of the launchers folder() writes - never the real program."
    try:
        with open(p, 'rb') as f:
            head = f.read(400)
            f.seek(max(0, os.fstat(f.fileno()).st_size - 1500))
            return LAUNCHER in head or LAUNCHER in f.read()
    except OSError: return False


def exe_of(d, n: str) -> bytes:
    """THE WINDOWS LAUNCHER, A PROGRAM AND NOT A .cmd: cmd.exe reads a batch file's line before the file does, so a `|` or `&` inside an argument
    PowerShell passed unquoted (gh's own --jq '{a:[.b[]|{c}]}') ended the command there - "'{c' is not recognized" (11 tasks in two weeks, found
    2026-12-28). pip's own script launcher (launcher/, distlib's): the interpreter's line and a zip it runs, its arguments untouched. Packaged,
    the interpreter is Taskuary.exe, which runs a module only by -m (desktop.as_module)."""
    import io, platform, zipfile
    stub = Path(__file__).parent / 'launcher' / ('t64-arm.exe' if platform.machine().upper() == 'ARM64' else 't64.exe')
    root, at = str(Path(__file__).resolve().parent.parent), str(d)
    line = f'"{sys.executable}"' + (f' -m taskuary.gate "{at}" {n}' if getattr(sys, 'frozen', False) else '')
    z, info = io.BytesIO(), zipfile.ZipInfo('__main__.py', (2026, 1, 1, 0, 0, 0))      # ...one date, so the same launcher is the same bytes
    with zipfile.ZipFile(z, 'w') as f:
        f.writestr(info, f"import os, sys\nsys.path.insert(0, {root!r})\nos.environ['PYTHONPATH'] = {root!r} + os.pathsep + os.environ.get('PYTHONPATH', '')\n"
                         f"from taskuary import gate     # {LAUNCHER.decode()}\nsys.exit(gate.main([{at!r}, {n!r}, *sys.argv[1:]]))\n")
    return stub.read_bytes() + f'#!{line}\r\n'.encode() + z.getvalue()


def folder() -> str:
    """The folder put first on a task session's PATH: one launcher per gated program, each running main() with this interpreter and this
    server's own code, naming its own folder so the real program is found past it. '' where it could not be written."""
    if 'd' in _DIR: return _DIR['d']
    from . import config
    d, py = config.home() / 'bin' / 'gate', sys.executable
    root = str(Path(__file__).resolve().parent.parent)
    try:
        d.mkdir(parents=True, exist_ok=True)
        for n in gated():
            _write(d / f'{n}.cmd', f'@set "PYTHONPATH={root};%PYTHONPATH%"\r\n@"{py}" -m taskuary.gate "%~dp0." {n} %*\r\n')
            if os.name == 'nt': _write(d / f'{n}.exe', exe_of(d, n))
            _write(d / n, f'#!/bin/sh\nPYTHONPATH="{root.replace(chr(92), "/")}:$PYTHONPATH" exec "{py.replace(chr(92), "/")}" -m taskuary.gate '
                          f'"$(dirname "$0")" {n} "$@"\n', 0o755)
        _DIR['d'] = str(d)
    except OSError as e:
        logger.warning(f'the browser and desktop hold could not be put on the agents\' PATH - {e}'); _DIR['d'] = ''
    return _DIR['d']


def bash_env() -> dict:
    """GIT BASH PUTS ITS OWN git FIRST (found 2027-01-01: 9 tasks in two weeks met "could not read Username" - Git's bin\\bash.exe sets /mingw64/bin before the
    PATH it is given, so Claude's `git fetch` never reached the launcher and had no sign-in; PowerShell keeps the order). A function bash itself
    carries in its environment is found before any PATH. {} where git is not ours to run."""
    if os.name != 'nt' or not (d := folder()) or 'git' not in gated(): return {}
    return {'BASH_FUNC_git%%': '() { "' + os.path.join(d, 'git.exe').replace(chr(92), '/') + '" "$@"; }'}


def _write(p, text, mode: int = None):
    b = text if isinstance(text, bytes) else text.encode('utf-8')
    try:
        if p.read_bytes() == b: return
    except OSError: pass
    p.write_bytes(b)
    if mode: os.chmod(p, mode)


def _same(a: str, b: str) -> bool: return os.path.normcase(os.path.realpath(a or '.')) == os.path.normcase(os.path.realpath(b or '.'))


def real(name: str, gate: str) -> str:
    "The real program behind `name`, looked up on a PATH without the gate's folder (os.environ's is cut, so what it runs is cut too)."
    os.environ['PATH'] = os.pathsep.join(p for p in os.environ.get('PATH', '').split(os.pathsep) if p and not _same(p, gate))
    if name == 'agent-browser':
        from . import browserview
        return browserview.program()
    if name not in GATE:
        import shutil
        return shutil.which(name) or ''
    from . import agentdesktop
    return agentdesktop.path()


def asks(name: str, cmd: str) -> tuple:
    "(is it a press to judge, must the server see it at all): a look runs untouched; an open goes by the server, which brings the page up."
    from . import agentdesktop, browsergate
    if name == agentdesktop.EXE: return (bool(agentdesktop.acts(cmd)),) * 2
    # ...a refusal is an act: Taskuary unreachable, it fails closed - and so is an address that carries a query, which only the server can
    # judge against where this session has been (browsergate.sends; red team round 6: unasked, such an open ran)
    act = bool(browsergate.acts(cmd, ()) or browsergate.refused(cmd))
    return act, act or bool(browsergate.opens(cmd))




def shell_refused() -> str:
    "What an agent's shell line of agent-browser is answered (main): the tool that drives this task's browser - one answer's shape (agenttools.answer)."
    from .agenttools import answer
    return answer(not_done="agent-browser is not run from a shell here - nothing was done; this task's browser is Taskuary's `browser` tool",
                  next='call browser with the act (open, read, fill, click, press, upload, signup, screenshot) and its ref, fields or url')


def ask(name: str, args: list) -> str:
    "'' runs the command; else why it was not run - asked of the server this session belongs to."
    cmd = shlex.join([name, *args])
    act, call = asks(name, cmd)
    if not call: return ''
    try: return str(post(cmd).get('why') or '')
    except Exception as e:
        if not act: return ''
        return wall(f'it could not be asked whether this press may run ({str(e)[:120]}), so nothing was done', 'Run it again to ask again.')


def post(cmd: str, wait: float = WAIT, mark: str = MARK, **more) -> dict:
    "The server's answer on one line of this session's (/api/agent/gate, or `mark`)."
    from . import config, hooks
    env, srv = os.environ, config.load()['server']
    body = json.dumps({'task': env.get('TASKUARY_TASK') or '', 'sid': env.get('TASKUARY_SID') or '', 'cmd': cmd, 'cwd': os.getcwd(), **more}).encode()
    hdr = {'Content-Type': 'application/json', **({'X-Taskuary-Token': srv['token']} if srv.get('token') else {})}
    import urllib.request
    req = urllib.request.Request((env.get('TASKUARY_URL') or hooks.base_url()) + mark, body, hdr)
    with urllib.request.urlopen(req, timeout=wait) as r: return json.load(r)


def host(name: str, args: list) -> int | None:
    """A card's CLI from an agent's shell: the server judges the line and runs it with the card's sign-in (shellgate.host_run) - what it said,
    here; None where the server says the line is his own client's (a database client with no card, or naming a server of its own): it runs here."""
    from .hooks import PRESS_WAIT               # ...held at his card, it waits there as every call of an agent does (shellgate._AtCard)
    try: r = post(shlex.join([name, *args]), PRESS_WAIT, HOST, argv=[name, *args])
    except Exception as e: print(f'{name} was not run - Taskuary could not be asked ({str(e)[:160]})', file=sys.stderr); return 1
    if r.get('own'): return None
    for k, f in (('out', sys.stdout), ('err', sys.stderr)):
        if r.get(k): f.write(r[k]); f.flush()
    return int(r.get('rc') or 0)


# ...GIT, AS gh IS (shellgate.git_run): a walled agent's network verb goes to the server for that ONE call, with the folder it runs in - judged there and
# run as him, with the sign-in of the host he connected; every other verb, and every git outside the wall, is the real git's own, run here
NET = ('clone', 'fetch', 'pull', 'ls-remote', 'push')
_GLOBAL = frozenset({'-C', '-c', '--git-dir', '--work-tree', '--namespace', '--config-env'})
def verb_at(a: list) -> int:
    "Where git's verb stands in argv `a` - its own options before it skipped; len(a) where it names none."
    i = 1
    while i < len(a) and a[i].startswith('-'): i += 2 if a[i] in _GLOBAL else 1
    return i


def git(gate: str, args: list) -> int:
    a = ['git', *args]
    i = verb_at(a)
    rc = host('git', args) if os.environ.get('TASKUARY_WALLED') == '1' and i < len(a) and a[i] in NET else None
    if rc is not None and (rc or a[i] != 'pull'): return rc
    if rc == 0:             # ...a pull fetched as him: its merge, or its rebase, is the wall's own
        rebase = any(t in ('-r', '--rebase') or t.startswith('--rebase=') for t in a[i + 1:]) and '--no-rebase' not in a
        args = [*args[:i - 1], 'rebase' if rebase else 'merge', *(['--ff-only'] if '--ff-only' in a and not rebase else []), 'FETCH_HEAD']
    if not (exe := real('git', gate)): print('git is not installed on this computer.', file=sys.stderr); return 127
    from . import spawn
    return spawn.run([exe, *args], stdin=sys.stdin, stdout=sys.stdout, stderr=sys.stderr).returncode


def main(argv: list = None) -> int:
    gate, name, *args = sys.argv[1:] if argv is None else argv
    if args and args[0].lower() == str(Path(gate) / f'{name}.exe').lower(): args = args[1:]     # ...packaged, the launcher names itself first (exe_of)
    # ...ITS OWN LINES IN UTF-8, as the program's beside them are: Windows wrote them in the console's code page, so a "€3.60" the page named came
    # to the agent - and to his step row - as "?3.60" in the middle of agent-browser's own UTF-8 (walk 11)
    for f in (sys.stdout, sys.stderr):
        try: f.reconfigure(encoding='utf-8', errors='replace')
        except (AttributeError, ValueError): pass
    # THE BROWSER IS TASKUARY'S `browser` TOOL, never a shell's (the owner, 2026-11-29, after walk 27: PowerShell ate a bare @e10, agent-browser
    # answered `fill "12-3456789"` "Done", and a form went without three of its fields): an agent's shell line is answered with the tool, run never
    if name == 'agent-browser': print(shell_refused(), file=sys.stderr); return 1
    if name == 'git': return git(gate, args)
    if name not in GATE and (rc := host(name, args)) is not None: return rc
    exe = real(name, gate)
    if not exe: print(f'{name} is not installed on this computer.', file=sys.stderr); return 127
    why = ask(name, args) if name in GATE else ''
    if why: print(why, file=sys.stderr); return 1
    from . import spawn
    # ...its output handed on by name: started with no console, a real program behind a .cmd wrote nothing to handles it only inherited
    return spawn.run([exe, *args], stdin=sys.stdin, stdout=sys.stdout, stderr=sys.stderr).returncode


if __name__ == '__main__': sys.exit(main())
