"""SKILLS LEARN THEMSELVES FROM THE WORK (the owner, 2026-12-03: "part of the memory of tasks should be to self improve the skills that the user
uses and gives feedback" ... "do it without asking user like what they call dreaming or automated memory? its basically just codifying what the
agent does anyway. Can have [a] skill update [note] on bottom if user wants to see it"; "skill learning also does new skills correct?" - yes).

The one road a skill is written by a model. It runs where the memory learns (learning.reflect_if_due, on its clock, with its brain): each task
closed since the last pass (the outcome ledger's one close door, store.update_task) is read once - what the agent did, what he said and changed
on its cards, what he turned down - with his skills, and the model decides: rewrite the skill the task used, file a new one for a kind of work
that will come again, or nothing. What it writes is Taskuary's own store (locked rule 9): no card, no press, and its agent is never woken.

What he sees is one quiet line at the foot of that task's chat - "Updated the skill <name> from your corrections" or "Saved a new skill
<name>" - with the change a press away (the review card's own `change` field) and Undo: the old words, kept on that line, put back as they
were; a new skill deleted (skills.delete - recoverable like any delete). A task with no agent work on it is never put to the model."""
import json, re, time
from loguru import logger
from . import aiusage, card, chatlog, shipped, skills

SYSTEM = shipped.prompt('skill-learn')
AFTER = 'skill_learn_after'          # the outcome ledger's Id of the last task.closed this pass read
BATCH, FIT, LINE, EARLIER = 8, 12000, 600, 60      # ...EARLIER: his other finished tasks a new skill must show its kind of work repeats in
AGENT, HIS = ('agent', 'assistant_agent'), ('human', 'assistant_user')
UPDATED, NEW = 'Updated the skill {} from your corrections', 'Saved a new skill {}'


def _cut(s, n=LINE) -> str:
    s = ' '.join(str(s or '').split())
    return s if len(s) <= n else s[:n - 1] + '…'


def material(store, tid: int) -> str:
    """What the task's work was, as facts for the model: the agent's words, his lines, and each card's draft beside what he did with it -
    '' where no agent worked it (nothing to learn, and no model is asked)."""
    cs = store.list_comments(int(tid)) or []
    if not any(c.get('ActorType') in AGENT for c in cs): return ''
    out = [f"TASK: {_cut((store.get_task(int(tid)) or {}).get('Title'), 200)}"]
    for c in cs:
        if c.get('ActorType') in AGENT: out.append(f"AGENT: {_cut(c.get('Body'))}")
        elif c.get('ActorType') in HIS: out.append(f"HE SAID: {_cut(c.get('Body'))}")
    for r in store._rows('SELECT * FROM review WHERE TaskId=? ORDER BY ReviewId', (int(tid),)):
        draft, final, st = r.get('DraftText') or '', r.get('FinalText') or '', r.get('Status') or ''
        line = f"CARD rv{r['ReviewId']} [{st}] THE AGENT DRAFTED: {_cut(draft)}"
        if final and ' '.join(final.split()) != ' '.join(draft.split()): line += f"\n  HE CHANGED IT TO: {_cut(final)}"
        if (n := card.note(r)) and st in ('rejected', 'edited', 'approved'): line += f"\n  HIS NOTE: {_cut(n, 200)}"
        out.append(line)
    return '\n'.join(out)[-FIT:]


def _answer(raw) -> dict:
    t = str(raw or '').strip().removeprefix('```json').removeprefix('```').removesuffix('```').strip()
    m = re.search(r'\{.*\}', t, re.S)
    try: o = json.loads(m.group(0)) if m else {}
    except ValueError: return {}
    return o if isinstance(o, dict) else {}


@aiusage.named('memory.learn')
def learn(store, tid: int, llm, facts: str = None, key: str = None) -> dict | None:
    """One task -> at most one skill written, and its line at the foot of the task's chat. {'skill', 'new', 'key'} or None."""
    facts = material(store, tid) if facts is None else facts
    if not facts: return None
    task = store.get_task(int(tid)) or {}
    have = skills.offered(store, profile=skills.profile_of(store, task))
    used = skills.of_task(task)
    page = skills.read(used) if used and any(b['slug'] == used for b in have) else None
    # ...a NEW skill only for work that repeats (the owner, 2026-12-04: "not every chat has to be turned into a skill. Only ones that are
    # there multiple times"): his other finished tasks are facts, and a new skill must name the earlier ones of its kind - checked below
    ago = store._rows("SELECT TaskId, Title FROM task WHERE Status IN ('done','dropped') AND TaskId<>? ORDER BY TaskId DESC LIMIT ?", (int(tid), EARLIER))
    user = ("HIS SKILLS:\n" + ('\n'.join(skills.line(b) for b in have) or '(none yet)')
            + (f"\n\nTHE SKILL THIS TASK WAS WORKED FROM ({used}):\n{page}" if page else '')
            + "\n\nHIS EARLIER FINISHED TASKS:\n" + ('\n'.join(f"#{r['TaskId']} {_cut(r['Title'], 120)}" for r in ago) or '(none)')
            + f"\n\nTHE TASK'S WORK:\n{facts}")
    a = _answer(llm(SYSTEM, user, max_tokens=1500))
    text = str(a.get('text') or '').strip()
    if not text: return None
    name = str(a.get('skill') or '').strip()
    known = {b['slug'] for b in have}
    slug = skills.key(name) if skills.key(name) in known else skills.free(skills.filed_as(name or 'new', text))
    was = skills.read(slug) if slug in known else None
    if was is None and not ({int(x) for x in re.findall(r'\d+', json.dumps(a.get('like') or []))} & {r['TaskId'] for r in ago}):
        logger.info(f'skills: no new skill from task {tid} - no earlier task of its kind'); return None
    try: skills.check(text)
    except ValueError as e: logger.info(f'skills: nothing learned from task {tid} - {e}'); return None
    if was is not None and ' '.join(was.split()) == ' '.join(skills.named(text, slug).split()): return None
    slug = skills.write(slug, text)
    now = skills.read(slug) or text
    k = key or f'n:skill:{tid}:{int(time.time() * 1000)}'
    chatlog.put(store, int(tid), 'note', k, {'at': time.time(), 'text': (NEW if was is None else UPDATED).format(slug),
                                              'skill': slug, 'was': was, 'now': now, 'why': _cut(a.get('why'), 300)}, src='skill-learn')
    store.audit('skill', 0, 'learned', 'memory', 'system', {'skill': slug, 'task': int(tid), 'new': was is None, 'line': k})
    return {'skill': slug, 'new': was is None, 'key': k}


def run(store, llm=None) -> list:
    """The pass: each task closed since the last one, read once. The first pass only marks where it starts - the history before it is not
    learned over again. The skills written, as [{'skill', 'new', 'key'}]."""
    if store.get_setting('playbooks_enabled', '1') != '1': return []
    top = (store._one("SELECT MAX(Id) n FROM outcome WHERE Kind='task.closed'") or {}).get('n') or 0
    after = store.get_setting(AFTER)
    if after in (None, ''):
        store.set_setting(AFTER, str(top), 'skills'); return []
    out = []
    for r in store._rows("SELECT Id, TargetId FROM outcome WHERE Kind='task.closed' AND TargetKind='task' AND Id>? ORDER BY Id LIMIT ?", (int(after), BATCH)):
        try:
            from .handbook import from_stranger
            t = store.get_task(r['TargetId']) or {}
            # ...a task opened again since is not over: its next close is read; a stranger's task carries nothing of his to learn from
            if t.get('Status') in ('done', 'dropped') and not from_stranger(store, r['TargetId']) and (facts := material(store, r['TargetId'])):
                if llm is None:
                    from .llm import build_llm
                    llm = build_llm(store, job='memory')
                if llm is None: break                    # ...no brain: the mark stays, and the next pass with one reads them
                if (got := learn(store, r['TargetId'], llm, facts, key=f"n:skill:out{r['Id']}")): out.append(got)
        except Exception as e: logger.warning(f"skills: task {r['TargetId']} not learned from - {e}")
        store.set_setting(AFTER, str(r['Id']), 'skills')
    return out


def undo(store, tid: int, key: str) -> dict:
    """His Undo on the line: the skill as it was before (its old words put back), or a new one deleted. Plain code, once; the line says it.
    {'ok': True} or {'ok': False, 'why': ...}."""
    x = chatlog.get(store, int(tid), str(key))
    if not x or x.get('kind') != 'note' or not x.get('skill'): return {'ok': False, 'why': 'there is no skill change on this line'}
    if x.get('undone'): return {'ok': True, 'already': True}
    slug, cur = x['skill'], skills.read(x['skill'])
    # ...never over his own words: a skill changed since this line is his now, and Undo would throw that away
    if cur is not None and ' '.join(cur.split()) != ' '.join(str(x.get('now') or '').split()):
        return {'ok': False, 'why': f'the skill {slug} was changed since - nothing was undone; its page has the newer words'}
    if x.get('was') is None: skills.delete(slug)
    else:
        p = skills.path_of(slug); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(x['was'], encoding='utf-8')
    chatlog.update(store, int(tid), str(key), undone=True,
                   text=f"{'Removed the new skill' if x.get('was') is None else 'Put back the skill'} {slug} as it was")
    store.audit('skill', 0, 'learned_undone', 'owner', 'human', {'skill': slug, 'task': int(tid), 'line': key})
    return {'ok': True}
