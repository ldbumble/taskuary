"""WHAT TASKUARY LEARNS FROM WHAT THE OWNER DOES - the writers of memory's third store. His own acts are its confirmation.

  teach      one verdict (Not ours, Not a task, a routing correction, an Advisor idea...) -> at most one learned line, in words, keyed by
             its subject, with the id of what it was given on as its evidence. A press whose own words say "from now on" (FOR_GOOD) is
             his confirmation of that lesson (the owner, 2026-11-14: it "applies at once"); a one-off press - Make it a task, Not a
             task - is one episode, acting once, and its line is in use only when memory.AUTO_AT bear it out (the owner, 2026-11-24)
  learn_from one correction he made in a chat, a review or a reclassification -> the same, as evidence
  reflect    a batch over the episodes not read yet (unread, episodes.py: what he did and wrote) -> lines that two or more of his own
             decisions support; and the weekday he puts a sender's mail off to, counted (usual.put_off_habits)
  drive      once a day with the reflection: what he is DRIVING in each profile, what good looks like to him and what he will not trade
             away, from his own lines to his agents - one statement each, revised in place (memory.PARTS)
  against    each of these may also say an act went AGAINST a line already learned (the model reads that, by the line's subject):
             memory.weaken takes one episode off it - off a line his own presses made, only when the act is a press of his (teach)
  style_ws   how he writes in one workstream, from his own sent mail there (STYLE.md's marked section per workstream)

A LINE IS WORTH KEEPING ONLY IF WORK WOULD GO WRONG WITHOUT IT (the owner, 2026-12-22: "i really only want really good memories not like he
clicks x on this"): each writer is asked what that is (`without`), and a line whose own writer can name nothing is not kept (_worth).

Nothing here writes what he SAID - that is memory.remember's alone - and nothing written here is read as his word. A line goes into use by
itself once memory.AUTO_AT of his episodes bear it out; nothing asks him to confirm it (the owner, 2026-11-23: "we don't want to have to
confirm manually. that's useless. it has to learn from confirmation"). Experience-learning lineage: ExpeL's counted insights (arxiv 2308.10144),
PRELUDE's preference from the edit (2404.15269), Generative Agents' batched reflection with cited evidence (2304.03442)."""
import json, re, threading
from datetime import datetime, timedelta
from loguru import logger
from . import aiusage, memory
from .kinds import ASSISTANT
from .card import note
from . import shipped

REFLECT_AT, EPISODE_AT, DAYS = 3, 10, 30   # corrections that start a reflection; or episodes, once a day; how far back an act is still looked for
ACTS_AT = 2                                # the owner's own decisions a reflected line rests on before it is written at all
HAVE_CHARS = 24_000                        # the lines learned so far that a reflection reads, to know one it sees again
ASKS = 4                                   # model calls one reflection may spend, batches and unreadable answers together


def _today(): return datetime.now().strftime('%Y-%m-%d')
def _llm(store, llm=None):
    if llm is not None: return llm
    from .llm import build_llm
    return build_llm(store, job='memory')


def _answer(raw) -> dict:
    t = str(raw or '').strip().removeprefix('```json').removeprefix('```').removesuffix('```').strip()
    for s in (t, (m.group(0) if (m := re.search(r'\{.*\}', t, re.S)) else '')):
        try:
            o = json.loads(s)
            if isinstance(o, dict): return o
        except ValueError: pass
    return {}


def _worth(a: dict) -> str:
    "The line an answer gives, '' where its writer was asked what goes wrong without it and named nothing."
    reason, text = a.get('without'), a.get('line') or a.get('text')
    return text.strip() if isinstance(reason, str) and reason.strip() and isinstance(text, str) else ''


def _tick(store) -> int:
    try: n = int(store.get_setting('learn_pending') or 0) + 1
    except ValueError: n = 1
    store.set_setting('learn_pending', str(n), 'learn')
    return n


# ── a verdict, in words ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
WORDS = {'not_ours': "Not ours - the owner said it is other people's work: no task, no reply",
         'not_a_task': 'Not a task - the owner filed it: no task, no reply',
         'not_for_agent': "Not for the agent - real work, but the owner's own: kept on their list, no agent on it",
         'made_task': 'Made a task - triage had filed it as nothing to do; the owner made it real work',
         'made_task_ended': 'A task the owner made from filed mail ended - what that says about this kind of mail',
         'road_fyi': 'Nothing to do - the owner moved it to FYI', 'road_reply': 'A reply only - answering it is the work',
         'road_coding': 'Agent work - an agent should work it', 'road_general': f'A conversation with {ASSISTANT}, not a project',
         'road_task': "The owner's own task - real work, not an agent's",
         'routing': 'The owner corrected how a task was routed', 'judged': 'The owner corrected how a task was judged',
         'priority': 'The owner changed how urgent it is', 'watch': "Watch it - someone else's to handle; the owner keeps it in sight",
         'idea_task': 'Took up a Factory idea - made it a task', 'idea_agent': 'Took up a Factory idea - sent it to an agent',
         'idea_dismiss': 'Turned down a Factory idea',
         'idea_dismiss_kind': 'Turned down a Factory idea - and no more ideas like it',
         'card_edited': 'Changed the words of a card written in his voice before it went', 'card_rejected': 'Turned down a card written in his voice'}
FOR_GOOD = memory.FOR_GOOD
TEACH_SYSTEM = shipped.prompt('learning-teach')
# A SORTING VERDICT PRESSED FOR THE LIKE OF IT IS NEVER TAUGHT AS NOTHING, AND NEVER WIDER THAN WHAT WAS PRESSED (the owner, 2026-11-14)
NARROW = ('\nThe owner pressed this for mail like this one from now on, so a line is owed unless an EXISTING line already says it: where nothing '
          'general can be said, say what KIND of mail from this sender it was ("Their weekly sign-off sheets are not yours to act on") with '
          'only_this true. Never wider than the item - not everything this sender sends: another kind of mail from them may be real work.')
TEACH_FIT = 6000


def _existing(store, scope: str, key: str) -> list:
    "The lines a new one is weighed against: the general ones and those about this same thing - never the hundreds about someone else."
    out, n = [], 0
    for r in reversed(memory.rows(store)):
        if r.get('Scope', 'global') != 'global' and (r['Scope'], str(r.get('ScopeKey') or '').lower()) != (scope, str(key or '').lower()): continue
        l = f"[{r['Subject']}] {_lesson_line(r)}"
        if n + len(l) > TEACH_FIT: break
        out.append(l); n += len(l) + 1
    return out[::-1]


def _lesson_line(r):
    line = memory.said_line(r)
    if r['Scope'] == 'global' and r['people']: line += f" (about: {', '.join(r['people'])})"
    return line


def _rejected(store, scope: str = 'global', key: str = '') -> str:
    "What he marked Wrong, for whoever writes the next line: the store knows a rejected line by its subject and words, only a reader by its meaning."
    out, n = [], 0
    for r in reversed(memory.rejected(store, scope, key)):
        if n + len(l := _lesson_line(r)) > TEACH_FIT: break
        out.append(l); n += len(l) + 1
    return '\n\nMARKED WRONG BY THE OWNER (never a line again, in any words, for whom it was about):\n' + '\n'.join(out) if out else ''


@aiusage.named('memory.learn')
def teach(store, kind: str, src: str, facts: str, scope: str = 'global', key: str = None, section: str = None, llm=None, stands=None) -> str:
    """One verdict -> at most one learned line saying what it teaches about the owner, written by the model from `facts` and weighed against
    the lines already kept. `src` (msg12, task7, idea3) is its evidence and what an Undo finds it by. `stands`: still the owner's word once
    the model has answered (an Undo can come first). No brain, no line. Returns the line's words, ''. Never raises."""
    try:
        from . import workstreams
        if workstreams.is_personal(store, src=src): return ''        # ...a verdict on something personal teaches nothing (2026-11-01)
    except Exception: pass
    try:
        _tick(store)
        if (llm := _llm(store, llm)) is None: return ''
        have = _existing(store, scope, key)
        a = _answer(llm(TEACH_SYSTEM + (NARROW if kind in FOR_GOOD and scope != 'global' else ''),
                        f'THE VERDICT: {WORDS.get(kind, kind)}\n\nTHE ITEM:\n{str(facts or "")[:2500]}\n\nEXISTING LINES:\n' + ('\n'.join(have) or '(none yet)') + _rejected(store, scope, key),
                        max_tokens=300))
        line = memory._ABOUT.sub('', str(a.get('line') or '') if kind in FOR_GOOD else _worth(a)).strip().lstrip('-* ').strip()
        if stands and not stands(): return ''
        if str(a.get('against') or '').strip(): memory.weaken(store, str(a['against']), src, press=True, scope=scope, key=key or '')
        if not line: return ''
        only = a.get('only_this') is True and scope != 'global'
        subj = str(a.get('subject') or '').strip() or memory._key(line) + (f' · {key}' if only and key else '')
        # ...A HABIT IS THE SAME PRESS ON THE SAME SENDER OR KIND, AUTO_AT TIMES (the owner, 2026-11-25): a one-off press counts only beside its
        # own kind, on its own sender (a sender's press) or on the subject the line is about (a topic's: each mail's topic words differ, so the
        # model's subject groups them) - two Make it a task on Ray's mail and a Not a task on Gail's are three presses, and no habit
        if kind not in FOR_GOOD and not memory.subject_of(subj).endswith(memory.subject_of(tag := ' · '.join(['', kind, *([key] if key and scope == 'sender' else [])]))):
            subj += tag
        # ...AND EVERY PRESS ON ONE TOPIC IS ONE LINE, COUNTED (the owner, 2026-11-26): the same press on the topic a line of that press is
        # already kept about is that line seen again, whatever subject the model named this time
        if only and scope == 'subject' and (was := next((r for r in memory.rows(store, memory.INFERRED) if r['Source'] == f'verdict:{kind}'
                and r['Scope'] == 'subject' and memory.subject_of(r['ScopeKey']) == memory.subject_of(key)), None)): subj = was['Subject']
        got = memory.infer(store, line, subj, [src] if src else [], scope=scope if only else 'global', key=(key or '') if only else '',
                           source=f'verdict:{kind}', confirmed=kind in FOR_GOOD)
        return got.get('Text') or ''
    except Exception as e:
        logger.warning(f'the verdict taught no line: {e}'); return ''


def say(store, kind: str, src: str, text: str) -> str:
    """A verdict's line written AS GIVEN, where the verdict itself says the whole of what it teaches (a report's finding he put down for
    good, server.report_not_for_me) - his press "from now on" confirms it. Returns the line, '' when it was there already."""
    t = ' '.join(str(text or '').split())
    if any(memory._same(r['Text'], t) for r in memory.rows(store, memory.INFERRED)): return ''
    return memory.infer(store, t, memory._key(t), [src] if src else [], source=f'verdict:{kind}', confirmed=kind in FOR_GOOD).get('Text') or ''


def teach_soon(store, *a, background=None, **kw):
    """`teach` off the press: a button never waits on the model (ingest: A BUTTON NEVER WAITS ON THE AI)."""
    if background is not None: return background.add_task(teach, store, *a, **kw)
    threading.Thread(target=teach, args=(store, *a), kwargs=kw, daemon=True).start()


def from_card(store, rid: int, background=None):
    """HIS EDIT OR HIS NO ON A CARD WITH WORDS TEACHES WHAT IT SAYS ABOUT HIM (teach - the one learn road): the words drafted, and what went in
    their place or the why he typed. The replays, 2026-12-09: an opening he had turned down came back on the next post - the press was kept,
    what it was a press on was not."""
    r = store.get_review(int(rid)) or {}
    if not (facts := card_evidence(r)): return
    def stands():
        current = store.get_review(int(rid)) or {}
        if r['Status'] == 'approved':
            # Browser posting can add a receipt while the teacher works. Only the owner's decision matters.
            return (all(current.get(k) == r.get(k) for k in ('Status', 'DecidedAt', 'DecidedBy', 'DraftText'))
                    and card_evidence(current) == facts)
        return all(current.get(k) == r.get(k) for k in ('Status', 'DraftText', 'FinalText', 'DecideNote', 'DecidedAt'))
    kind = 'edited' if r['Status'] == 'approved' else r['Status']
    teach_soon(store, f'card_{kind}', f'rv{rid}', facts, background=background, stands=stands)


def card_evidence(r, cap=1200):
    """Return only the correction a decided card can teach, without scheduling a model call - each side cut to `cap`."""
    from .cardqueue import _p, _pressed, went
    if r.get('Status') not in ('edited', 'rejected', 'approved'): return
    one = lambda w: ' '.join(str(w or '').split())
    if r['Status'] == 'approved':
        # Both post delivery paths store 'approved' even when the owner rewrote the copy.
        from .proposals import is_post, POSTS
        from .verdicts import yolo_pressed
        if r.get('Kind') != 'action' or r.get('DecidedBy') != 'owner' or yolo_pressed(r): return
        before, after = _p(r), _pressed(r)
        if not is_post(before) or after.get('type') != before['type'] or not is_post(after): return
        fields = [k for k in ('title', 'text') if one(before.get(k)) and one(after.get(k))
                  and one(before[k]) != one(after[k])]
        if not fields: return
        drafted, sent = (' '.join(f'{k}: {one(p[k])}' for k in fields) for p in (before, after))
        network = POSTS[before['type']]
    else:
        drafted, sent = one(went(r, _p(r)) if r.get('Kind') == 'action' else r.get('DraftText')), one(went(r))
    if not drafted or (r['Status'] != 'rejected' and sent in ('', drafted)): return
    # Keep the first actual correction even when both versions start with pages of identical text.
    if r['Status'] != 'rejected':
        from os.path import commonprefix
        start = max(0, len(commonprefix([drafted, sent])) - cap // 5)
        if start: drafted, sent = ('... ' + text[start:] for text in (drafted, sent))
    drafted, sent = drafted[:cap], sent[:cap]
    if r['Status'] == 'approved':
        return f'{network} post draft:\n{drafted}\n\nOWNER APPROVED INSTEAD:\n{sent}'
    return f'DRAFTED IN HIS VOICE:\n{drafted}\n\n' + (f'WHAT HE SENT INSTEAD:\n{sent}' if r['Status'] == 'edited'
                                                       else 'HE TURNED IT DOWN' + (f', SAYING: {one(note(r))[:cap]}' if note(r) else ''))


def untaught(store, src: str, kind: str = '') -> int:
    "The Undo of a verdict: what it taught is taken back (memory.withdraw). Returns the lines touched."
    return memory.withdraw(store, src) if src else 0


# ── one correction, as evidence ──────────────────────────────────────────────────────────────────────────────────────────────────────
LESSON_SYSTEM = shipped.prompt('learning-lesson')


@aiusage.named('memory.learn')
def learn_from(store, event: str, ev: str = '', llm=None):
    """One correction -> at most one learned line, as evidence (`ev`: the id of what it was made on - say12, task7, rv4), and the count
    toward the next reflection. Never raises: a lost lesson costs one observation."""
    try:
        n = _tick(store)                                      # ...always: learning has no off switch (the owner, 2026-10-27)
        if (llm := _llm(store, llm)) is None: return
        have = '\n'.join(f"[{r['Subject']}] {_lesson_line(r)}" for r in memory.rows(store, memory.INFERRED)[-40:])
        a = _answer(llm(LESSON_SYSTEM, f'(today: {_today()})\n\nLINES LEARNED SO FAR:\n{have or "(none)"}{_rejected(store)}\n\nTHE CORRECTION:\n{str(event)[:2000]}', max_tokens=300))
        if str(a.get('against') or '').strip(): memory.weaken(store, str(a['against']), ev)
        if (line := _worth(a)):
            memory.infer(store, line, str(a.get('subject') or '') or memory._key(line), [ev] if ev else [], source='learn')
        if n >= REFLECT_AT and not _failed_today(store): reflect(store, llm)
    except Exception as e:
        logger.warning(f'learning skipped: {e}')


# ── the reflection ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────
REFLECT_SYSTEM = shipped.prompt('learning-reflect')


def unread(store) -> list:
    """The episodes of his no reflection has read, by what each is and when he did it - never by when the last one ran: a batch that did not
    fit, an answer that could not be read, a late reply and mail synced late all fell behind that clock (2026-12-22). A home that reflected
    before this record was kept starts from there: what it had passed is not read again."""
    from . import episodes
    last, floor = store.get_setting('learn_last_reflect') or '', (datetime.now() - timedelta(days=DAYS)).isoformat(sep=' ', timespec='seconds')
    eps = episodes.build(store, min(last or floor, floor))
    if last and not store._one('SELECT 1 x FROM learned_act LIMIT 1'): _was_read(store, [e for e in eps if _at(e) <= last] or [('from', last)], 'before')
    done = {r['Act'] for r in store._rows('SELECT Act FROM learned_act')}
    return [e for e in eps if _act(e) not in done]


def _at(e) -> str: return str(e[1] or '')[:19].replace('T', ' ')
def _act(e) -> str: return f'{e[0]}@{_at(e)}'
def _was_read(store, eps, state='read'):
    for e in eps: store._exec('INSERT OR IGNORE INTO learned_act (Act, At, State) VALUES (?,?,?)', (_act(e), _at(e), state))


def _failed_today(store) -> bool: return (store.get_setting('learn_reflect_failed') or '') == _today()


def put_offs(store) -> int:
    """The weekday he puts a sender's mail off to, as a learned line once the count holds (usual.put_off_habits) - its evidence the tasks
    put off. Used for Remind me's day once it is in use (usual.put_off_line). Returns the lines written or seen again."""
    from . import usual
    n = 0
    for h in usual.put_off_habits(store):
        if not h['held'] or h['n'] < usual.IN_USE: continue
        by, scope = h['by'], 'sender' if '@' in h['by'] else 'sender_domain'
        n += bool(memory.infer(store, f"You put mail from {by} off to {h['day']}", f'put off {by}', h['evidence'], scope=scope, key=by, source='count'))
    return n


@aiusage.named('memory.reflect')
def reflect(store, llm=None) -> bool:
    """The batch: what the owner did that no reflection has read, into learned lines that two or more of his own decisions support. Up to ASKS
    batches; the rest is read next time. An answer that cannot be read leaves its batch unread and halves the next one, until the one act
    that breaks it is alone and set aside, said in the log. No model, no reflection - a mechanical guess at how someone works is worse than
    none. Returns whether it ran."""
    from . import episodes
    llm = _llm(store, llm)
    if llm is None: return False
    eps, read = unread(store), 0
    for _ in range(ASKS):
        if not eps: break
        size = int(store.get_setting('learn_batch') or episodes.CAP_N)
        batch, _left = episodes.pick(eps, size)
        try: a = _answer(llm(REFLECT_SYSTEM, _asked(store, batch), max_tokens=2000))
        except Exception as e:
            logger.warning(f'reflection failed ({e}) - what it was to read waits; next automatic try tomorrow'); break
        if isinstance(a.get('lines'), list): _learn(store, a, batch); read += 1; size *= 2
        elif len(batch) > 1: logger.warning(f"the reflection's answer on {len(batch)} acts could not be read - fewer at a time"); size = len(batch) // 2
        else: _was_read(store, batch, 'aside'); logger.warning(f'{batch[0][0]} set aside: the reflection could not answer on it alone')
        store.set_setting('learn_batch', str(min(size, episodes.CAP_N)), 'reflect')
        eps = unread(store)
    ok = bool(read or not eps)
    store.set_setting('learn_reflect_failed', '' if ok else _today(), 'reflect')
    if not ok: return False
    put_offs(store)
    for k, v in (('learn_pending', '1' if eps else '0'), ('learn_last_reflect', datetime.now().isoformat(sep=' ', timespec='seconds'))):
        store.set_setting(k, v, 'reflect')                     # ...what is left over is owed tomorrow's reading, however few
    try:                                                       # ...and what the window's outcomes name gets its page
        from . import people_pages
        if (done := people_pages.refresh(store, llm)): logger.info(f"people_pages: {', '.join(done)}")
    except Exception as e: logger.warning(f'people_pages skipped: {e}')
    logger.info('the memory reflected')
    return True


def _whole_lines(ls, cap: int) -> str:
    "As many of `ls` as fit `cap`, none cut short."
    out, n = [], 0
    for l in ls:
        if (n := n + len(l) + 1) > cap: break
        out.append(l)
    return '\n'.join(out)
def _asked(store, batch) -> str:
    from . import episodes
    said = '\n'.join(f"- {r['Text']}" for r in memory.rows(store, memory.SAID))[:4000]
    # ...the newest first, and room for them all: cut at 6,000 oldest first, the newest 50 of 91 were never read, and one lesson was written six times over (2026-12-31)
    have = _whole_lines([f"[{r['Subject']}] {_lesson_line(r)}" for r in reversed(memory.rows(store, memory.INFERRED))], HAVE_CHARS)
    return (f'(today: {_today()})\n\nWHAT THE OWNER SAID:\n{said or "(nothing)"}\n\nLEARNED SO FAR:\n{have or "(nothing)"}{_rejected(store)}\n\n'
            f'EPISODES:\n{episodes.text_of(batch)}')


def _learn(store, a: dict, batch):
    """What one answer teaches, and its batch read, in one transaction. A line rests only on acts that were IN the batch and are his still (an
    Undo can come while the model reads): an id from anywhere else is the model's. One act cited both for a line and against it is neither."""
    with store.one_write():
        his = {e[0] for e in batch} & {e[0] for e in unread(store)}
        cited = lambda l: [e for e in dict.fromkeys(str(x).strip() for x in l.get('ev') or []) if e in his]
        lines, against = ([l for l in a.get(k) or [] if isinstance(l, dict)] for k in ('lines', 'against'))
        both = lambda l, others: {e for o in others if memory.subject_of(o.get('subject')) == memory.subject_of(l.get('subject')) for e in cited(o)}
        for l in lines:
            acts = [e for e in cited(l) if e not in both(l, against)]
            if len(memory.distinct(store, acts)) < ACTS_AT: continue        # ...a pattern one decision shows is a guess, not a pattern
            memory.infer(store, _worth(l), str(l.get('subject') or ''), acts, people=[str(p).lower() for p in l.get('people') or [] if '@' in str(p)], source='reflect')
        for x in against: memory.weaken(store, str(x.get('subject') or ''), [e for e in cited(x) if e not in both(x, lines)])
        _was_read(store, batch)


# ── what he is driving ───────────────────────────────────────────────────────────────────────────────────────────────────────────────
GOALS_SYSTEM = shipped.prompt('learning-goals')
GOAL_DAYS, GOAL_CHARS, GOAL_LINE, GOAL_SAID, GOAL_EV, GOALS_READ = 30, 120_000, 600, 2_000, 8, 'learn_goals'    # GOALS_READ: the day of the last reading and the newest line it read


def _down_at(store, subject: str) -> str:
    "When he last took a statement on this subject out (Wrong, Forget, No longer true): only what he typed since may say it anew."
    return max((r['UpdatedAt'] for r in memory.rows(store, live=False) if r['Subject'] == subject and r['Status'] in ('wrong', 'forgotten', 'closed')), default='')


def drive(store, llm=None) -> int:
    """WHAT HE IS DRIVING, per profile, off the lines he typed to his agents (episodes.typed: his words alone - no sender's, no agent's, no
    file, nothing personal). One call a day at most, and none where he typed nothing since the last; GOAL_CHARS of his words, an even share a
    profile, under the task each was typed on, the task he typed on last first (the owner, 2027-01-01, of "keep workflows moving": "not generic stuff" - 12,000
    of the 217,000 characters he had typed were read, none with its task). The model reads what they mean; code holds that each statement rests on lines of its own profile (or of none) it was
    shown, or that the one before rested on. Returns the statements written."""
    from . import episodes, workstreams as W
    many = W.shown(store)
    ps = {w['slug']: w for w in many if not w['personal']} if many else {'': next(iter(W.streams(store)), {})}
    for r in memory.rows(store, memory.INFERRED):           # ...a profile he removed, or made personal, drives nothing
        if r['Source'] == memory.GOALS and r['Workstream'] not in ps: memory._down(store, r['Id'], 'dropped')
    day, _, upto = (store.get_setting(GOALS_READ) or '').partition(' ')
    his = [(c, words) for c, words, *_ in episodes.typed(store, (datetime.now() - timedelta(days=GOAL_DAYS)).isoformat(sep=' ', timespec='seconds'))]
    newest = max((c['CommentId'] for c, _ in his), default=0)
    if not ps or day == _today() or newest <= int(upto or 0): return 0
    if (llm := _llm(store, llm)) is None: return 0
    store.set_setting(GOALS_READ, f'{_today()} {upto or 0}', 'reflect')
    by, at, of = {}, {}, {}
    for c, words in reversed(his):
        slug, e = W.of_task(store, c['TaskId']) if many and c.get('TaskId') else '', f"say{c['CommentId']}"
        slug = slug if slug in ps else ''
        by.setdefault(slug, {}).setdefault(c.get('TaskId'), []).append(f"{e} ({str(c['CreatedAt'])[:10]}): {' '.join(words.split())[:GOAL_LINE]}"); at[e], of[e] = str(c['CreatedAt']), slug
    title = lambda tid: str((store.get_task(tid) or {}).get('Title') or 'a chat')[:100] if tid else 'a chat'
    shown = {s: _whole_lines([l for tid, ls in ts.items() for l in (f'# {title(tid)} ({len(ls)} of their lines)', *ls)], GOAL_CHARS // len(by)) for s, ts in by.items()}
    ids = {l.split(' ', 1)[0] for t in shown.values() for l in t.splitlines()}
    now, name = {r['Subject']: r for r in memory.goals(store)}, lambda s: s or 'work'
    stands = [f"- {name(r['Workstream'])} / {memory.goal_of(r)}: {r['Text']} " + ('(they wrote this themselves)' if r['Kind'] == memory.SAID else f"[{', '.join(r['ev'])}]") for r in now.values()]
    a = _answer(llm(GOALS_SYSTEM, f"(today: {_today()})\n\nPROFILES:\n" + '\n'.join(f"- {name(s)}: {w.get('name') or 'all their work'}" + (f" - {w['about']}" if w.get('about') else '') for s, w in ps.items())
                    + '\n\nWHAT THE OWNER SAID:\n' + (_whole_lines([memory.said_line(r) for r in reversed(memory.rows(store, memory.SAID)) if not memory.goal_of(r)], GOAL_SAID) or '(nothing)')
                    + '\n\nTHE STATEMENTS NOW:\n' + ('\n'.join(stands) or '(none yet)') + _whole_lines(_rejected(store).splitlines(), GOAL_SAID) + "\n\nTHEIR LINES TO THEIR AGENTS, newest first:\n"
                    + '\n\n'.join(f"== {name(s) if s in ps else 'under no profile'} ==\n{t}" for s, t in shown.items()), max_tokens=1200))
    if not isinstance(a.get('statements'), list): logger.warning('the answer on what he is driving could not be read'); return 0
    store.set_setting(GOALS_READ, f'{_today()} {newest}', 'reflect')
    n, slugs = 0, {name(s): s for s in ps}
    for x in a['statements']:
        if not isinstance(x, dict) or (slug := slugs.get(str(x.get('profile')))) is None or x.get('part') not in memory.PARTS: continue
        sub = memory.goal_subject(x['part'], slug)
        was, since = (now.get(sub) or {}).get('ev') or [], _down_at(store, sub)
        ev = [e for e in dict.fromkeys(map(str, x.get('ev') or [])) if (of[e] in (slug, '') and at[e] > since if e in ids else e not in of and e in was)][:GOAL_EV]
        n += memory.infer(store, str(x.get('text') or ''), sub, ev, source=memory.GOALS, workstream=slug).get('ev') == ev
    return n


def reflect_if_due(store) -> bool:
    """Startup and the clock: reflect when REFLECT_AT corrections queued, once a day when one did or acts were left over, or once a day when
    EPISODE_AT of his acts are unread. Never on silence, never on a day a reflection failed. Memory never edits skills."""
    try: n = int(store.get_setting('learn_pending') or 0)
    except ValueError: n = 0
    if _failed_today(store): return False
    if n < REFLECT_AT and (store.get_setting('learn_last_reflect') or '').startswith(_today()): return False
    if n <= 0 and len(unread(store)) < EPISODE_AT: return False
    return reflect(store)


# ── the habits row, gone ─────────────────────────────────────────────────────────────────────────────────────────────────────────────
# It asked him to Adopt or say No to each learned line (2026-11-01 to 2026-11-23) - work he would never do; his own acts confirm a line now
HABITS_ROW, LEGACY = 'habit:all', 'idea:habit-%'


def close_habits_row(store) -> int:
    """At startup: the habits row still up from before - and the one-card-a-habit rows of before 2026-11-01 - closed. Returns how many."""
    n = 0
    for i in store._rows("SELECT * FROM idea WHERE (Key=? OR Key LIKE ?) AND Status IN ('open','snoozed')", (HABITS_ROW, LEGACY)):
        store.set_idea_status(i['IdeaId'], 'done', 'habits'); n += 1
    if n: _woke(store)
    return n


def _woke(store):
    """The rail reads the Advisor's rows again at once."""
    try:
        from . import funnel
        store.reconcile_processing_membership(); funnel.invalidate(); store._poke('feed-changed')
    except Exception as e: logger.debug(f'the rail not re-read: {e}')


# ── how he writes, per workstream, from his sent mail ────────────────────────────────────────────────────────────────────────────────
STYLE_WS, MIN_SENT = 'style_by_workstream', 10
STYLE_SYSTEM = shipped.prompt('learning-style')
_SECTION = re.compile(r'<!-- style:([a-z0-9-]+):start -->(.*?)<!-- style:\1:end -->', re.S)


def style_on(store) -> bool: return str(store.get_setting(STYLE_WS) or '1') != '0'
def style_shared(doc: str) -> str: return _SECTION.sub('', doc or '')


def style_lines(store, slug: str) -> str:
    "The workstream's own style lines ('' when it has none, or the option is off)."
    if not slug or not style_on(store): return ''
    m = next((m for m in _SECTION.finditer(store.doc('style') or '') if m.group(1) == slug), None)
    return re.sub(r'<!--.*?-->', '', m.group(2), flags=re.S).strip() if m else ''


def style_block(store, slug: str, task_id=None) -> str:
    """What a draft adds after the shared style, '' when nothing; with `task_id` its receipt (style_ws) for the measure that decides whether
    the option stays (tools/style_by_workstream.py)."""
    t = style_lines(store, slug)
    if not t: return ''
    from . import workstreams as W
    w = W.get(store, slug)
    if task_id is not None:
        try: store.audit('task', task_id, 'style_ws', 'drafter', 'agent', {'workstream': slug})
        except Exception: pass
    return f"\n\nIn {w['name'] if w else slug} you write differently:\n{t}"


def style_write(store, llm, slug: str) -> str:
    """The workstream's style section, from the owner's own sent messages in it. Returns what was written ('' when too little mail, the
    same as the shared style, or no brain)."""
    from . import workstreams as W
    from .histgen import style_sample
    from .responder import style_doc
    w = W.get(store, slug)
    if not w or w['personal'] or llm is None: return ''
    sent = store._rows("SELECT BodyText FROM message WHERE Workstream=? AND (Direction='out' OR Status='context') AND IFNULL(BodyText,'')<>'' "
                       "ORDER BY SentAt DESC LIMIT 30", (slug,))
    if len(sent) < MIN_SENT: return ''
    try:
        t = str(llm(STYLE_SYSTEM, f"HOW THEY WRITE IN GENERAL:\n{style_doc(store)[:2000]}\n\nTHEIR SENT MESSAGES IN {w['name'].upper()}:\n\n"
                                  + '\n\n---\n\n'.join(style_sample(r['BodyText'], 500) for r in sent)) or '').strip()
    except Exception as e:
        logger.warning(f'style for {slug} not written: {e}'); return ''
    if not t or t.lower().strip('. ') == 'same' or '<!--' in t or len(t) > 2000: return ''
    doc = store.get_doc('style') or ''
    body = f'<!-- style:{slug}:start -->\n### In {w["name"]}\n{t}\n<!-- style:{slug}:end -->'
    m = next((m for m in _SECTION.finditer(doc) if m.group(1) == slug), None)
    store.save_doc('style', doc[:m.start()] + body + doc[m.end():] if m else doc.rstrip() + '\n\n' + body + '\n', 'stylews')
    return t
