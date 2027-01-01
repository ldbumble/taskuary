"""THE OWNER'S MEMORY: THREE STORES, ONE ROAD IN AND ONE ROAD OUT (the memory redesign, r10, 2026-11-23).

It was fourteen modules - sections, tags, strength gates, a Watching area - and the walks found its seams: a rule about his meeting
hours filed under Your people reached no agent, a correction left both lines standing, one press taught a general rule as his word,
and his sign-off lived in two homes. Now there are three stores, told apart by WHOSE word a line is:

  fact      what is simply so about a person or a system: someone's place on his org chart, what is owed on the task (owed.py), a sender his
            rule skips - read live from where it is kept (and from the ledger, `_ledger`, once redesign/r1-ledger lands), never copied
  said      what HE said, in his words: his rules, his hours, who handles what now. One line per SUBJECT - a correction on the same
            subject replaces the line before it (the subject the model names, never a match of the words). In use at once, everywhere
  inferred  what was learned from what he DID - a verdict, a reflection over his episodes - with its evidence and how often it was seen.
            Never shown or used as his word. It goes into use BY ITSELF once his own acts bear it out - AUTO_AT distinct episodes, or a
            press whose words say "from now on" (FOR_GOOD) - and never by asking him (the owner, 2026-11-23: "we don't want to have to
            confirm manually"). A one-off press is one episode: it acts once (the owner, 2026-11-24: "one press is one press").
            Wrong or Forget takes it down at once; an act that goes against it weakens it (`weaken`)
            A line his own PRESSES made (`pressed`: a verdict's) is what he did (the owner, 2026-11-25: "memory is something that I do or
            say"): each press is counted, no cap and no reflection takes it down - only a press of his that goes against it lowers it

Memory is SHORT - conclusions (how he works, who handles what, his rules, his preferences), never records: those are the ledger's and
the Hub's. A learned line is one sentence (MAX_WORDS); at most PER_ABOUT are kept about one person or topic and CAP in use in all, LEARNING
still being seen - past them the line least recently borne out falls out first (`_trim`). The caps are for what a model inferred: a line
his presses made is never trimmed.

WHAT HE IS DRIVING is kept here too, per profile: up to three learned lines (PARTS) worked out nightly from what he typed to his agents
(learning.drive, Source GOALS). Each has one fixed subject, so it is one live line: new words of his replace it whole, with the evidence it
rests on now; once he writes it himself (Edit on the Memory page, or said in a chat) it is his, and no reading of his words writes over it.

How he writes is read from his sent mail (STYLE.md, learning.style_ws) and from what he said; his signature has ONE home, the
`email_signature` setting (signatures.keep writes it, the Memory page shows it among what he said).

Out: `for_task` is what rides into an agent's or a draft's context - everything he said that bears on it (every general line, every line
about the people on it), the facts about those people, and the inferred lines he confirmed. `whole` is the same for a reader that decides
on all of it (triage, the routing judge, the Assistant). `lookup` and `remember` are the agent's two tools. `page` is the Memory page.
LEARNED.md is the stores' readable face (`render`), written from them. Nothing here calls a model."""
import json, re
from datetime import datetime, timedelta
from loguru import logger
from . import shipped

DOC, BACKUP = 'learned', 'learned-before-r10'       # LEARNED.md, the stores' face; and the document as it stood before them, kept whole
FACT, SAID, INFERRED = 'fact', 'said', 'inferred'
LIVE, DOWN = 'live', ('replaced', 'wrong', 'forgotten', 'closed', 'dropped')
WHOLE_CAP = 60_000            # ~15k tokens: past it the learned lines about one sender or topic go first, oldest first
TASK_CAP = 6_000              # the confirmed learned lines a task's context carries; what he said rides whole
MIGRATED = 'memory_r10'       # the setting that says LEARNED.md was read into the stores
IN_USE_FIX = 'memory_r10_in_use'   # ...and that the lines in use before r10 were put back in use (its first cut left them waiting on a press)
ONE_PRESS_FIX = 'memory_one_press'  # ...and that the lines a one-off press had put in use wait for AUTO_AT episodes (one_press)
PRESS_FIX = 'memory_his_presses'    # ...and that the lines his presses made, which a cap or a reflection took down, stand again (his_presses)
OWNER_KEPT = 2                # Explicit Keep survives withdrawal of an individual example. Legacy 1 means confirmed.
REWORD_AT = 2                 # decisions one reflection must bring to put a line already in use in sharper words
AUTO_AT = 3                   # distinct episodes of his own acts that put a learned line in use - LEARNED.md's bar from the beginning
CAP, LEARNING, PER_ABOUT = 60, 30, 6    # learned lines in use (about what LEARNED.md held), still being seen, and about one person or topic
MAX_WORDS = 30                # a conclusion is one sentence; a longer line is a record, and records are the ledger's
GOAL_WORDS = 90               # ...but for what he is building: two or three things by name, each with where it is and where it goes
SAID_MAX, SUBJECT_MAX = 400, 120   # what an agent may keep as his words (remember): one fact and what it is about - as much as its audit row keeps
GOALS = 'goals'               # the source of a statement of what he is driving
PARTS = {'driving': 'what you are driving', 'good': 'what good looks like to you', 'keeps': 'what you will not trade away'}   # part -> its subject, before its profile
_ADDR = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')
SCOPE_SAYS = {'sender': '{}', 'sender_domain': 'anyone at {}', 'subject': 'the topic "{}"', 'source': 'mail arriving on "{}"'}
YOURS = "That line is yours - you said it, so it is not something Taskuary learned wrong. Forget takes it out."
GONE = 'That line changed since this page was drawn - it is shown again as it is now.'


def _now(): return datetime.now().strftime('%Y-%m-%d %H:%M:%S')
def subject_of(s) -> str:
    "What a line is about, as one key: case, spacing and punctuation apart - the model names it, this only makes two spellings one."
    return ' '.join(re.findall(r"[a-z0-9@.'+-]+", str(s or '').lower())).strip(" .'-")
def names(text) -> set: return {a.lower() for a in _ADDR.findall(str(text or ''))}
def cite_of(key) -> str: return f'lrn{key}'          # the id triage.note_id reads back
def _key(text: str) -> str:
    "A subject for a line that came with none (LEARNED.md's own lines, read in once): its first eight significant words."
    return ' '.join([w for w in re.findall(r'[a-z0-9]+', str(text or '').lower()) if len(w) > 3][:8])


def goal_subject(part: str, slug: str = '') -> str: return subject_of(f'{PARTS[part]} {slug}')
def goal_of(r) -> str:
    "Which part of what he is driving a line says (PARTS), by its subject - '' for any other line."
    return next((p for p, s in PARTS.items() if f"{r['Subject']} ".startswith(s + ' ')), '')


def people_of(msg: dict) -> set:
    """Everyone on a mail: its sender and its To and Cc, lowercased (an ingest dict or a message row)."""
    m, rec = msg or {}, (msg or {}).get('RecipientsJson')
    try: rec = json.loads(rec) if isinstance(rec, str) else rec
    except ValueError: rec = None
    to, cc = (m.get('to') or (rec or {}).get('to') or []), (m.get('cc') or (rec or {}).get('cc') or [])
    return {str(a).strip().lower() for a in [m.get('from_email') or m.get('FromEmail'), *to, *cc] if a and '@' in str(a)}


# ── the rows ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _row(r: dict) -> dict:
    r = dict(r)
    r['people'] = [p for p in str(r.get('People') or '').split(',') if p]
    r['ev'] = [e for e in str(r.get('Ev') or '').split(',') if e]
    r['against'] = dict(x.split(':', 1) for x in str(r.get('Against') or '').split(',') if ':' in x)      # {act: in use before it (0/1/2)}
    r['key'] = str(r['Id'])
    return r


def rows(store, kind: str = None, live: bool = True) -> list:
    """The store's lines, oldest first. `store.memory_until` (an evaluation's view of the past, evalset._AsOf) hides the later ones."""
    q, a = 'SELECT * FROM memory_line WHERE 1=1', []
    if kind: q += ' AND Kind=?'; a.append(kind)
    if live: q += " AND Status='live'"
    if (until := getattr(store, 'memory_until', None)): q += ' AND At<?'; a.append(until)
    return [_row(r) for r in store._rows(q + ' ORDER BY Id', tuple(a))]


def pressed(r) -> bool:
    "Whether a learned line was made by the owner's own presses (a verdict's): what he DID - no cap and no reflection takes it down."
    return r.get('Kind') == INFERRED and str(r.get('Source') or '').startswith('verdict:')


def in_use(store) -> list:
    "What every reader may lean on: what he said, and what was learned that his own acts bore out."
    return [r for r in rows(store) if r['Kind'] == SAID or r['Confirmed']]


def get(store, key) -> dict:
    """One line by its key (its id) - else by its subject, else by its own words (the Assistant names a line by what it says: TQ-1251)."""
    k = str(key or '').strip()
    if k.isdigit() and (r := store._one('SELECT * FROM memory_line WHERE Id=?', (int(k),))): return _row(r)
    for r in reversed(rows(store)):
        if subject_of(r['Subject']) == subject_of(k) or _same(r['Text'], k): return r
    return {}


def _same(a, b) -> bool:
    said = lambda x: re.sub(r'\s*\([^()\s]+@[^()\s]+\)$', '', ' '.join(str(x or '').lower().split()).rstrip('.')).lstrip('-* ').rstrip('.')
    return said(a) == said(b)


def _add(store, kind, text, subject, people=(), scope='global', key='', ev=(), confirmed=False, source='', workstream='') -> int:
    return store._exec('INSERT INTO memory_line (Kind,Subject,Text,People,Scope,ScopeKey,Ev,N,Confirmed,Status,Source,Workstream,At,UpdatedAt) '
                       'VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (kind, subject_of(subject), text, ','.join(sorted({p for p in people if p})), scope or 'global', key or '',
                        ','.join(dict.fromkeys(ev)), max(1, len(set(ev))), int(bool(confirmed)), LIVE, source, workstream or '', _now(), _now()))


def _down(store, rid, status, by=None):
    "A line in the memory taken out of it. One already out keeps what took it: his Wrong is never written over."
    store._exec("UPDATE memory_line SET Status=?, ReplacedBy=?, UpdatedAt=? WHERE Id=? AND Status='live'", (status, by, _now(), int(rid)))


# ── what he said ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def owner_names(store) -> set:
    "The ways a line or an `about` names the owner himself: his name, his first name, his addresses (lowercased) - facts, never a guess."
    o = store.owner()
    n = ' '.join(str(o.get('owner') or '').split()).lower()
    out = {n, n.split()[0]} if n and n != 'the owner' else set()
    try:
        from .ingest import own_addresses
        out |= {a for a in own_addresses(store) if a}
    except Exception: pass
    return out | ({str(o['owner_email']).strip().lower()} if o.get('owner_email') else set())


def _names(store, who: str) -> set:
    """The ways a line may name `who`: their address, and the name the org chart or their own mail gives them (lowercased)."""
    w = ' '.join(str(who or '').split()).lower()
    if not w: return set()
    out = {w}
    if '@' in w:
        m = store._one("SELECT FromName FROM message WHERE lower(FromEmail)=? AND IFNULL(FromName,'')<>'' ORDER BY MessageId DESC LIMIT 1", (w,))
        if m: out.add(' '.join(str(m['FromName']).split()).lower())
    else:
        for m in store._rows("SELECT DISTINCT lower(FromEmail) e FROM message WHERE lower(FromName)=? OR lower(FromName) LIKE ? LIMIT 3", (w, f'{w} %')):
            if m['e']: out.add(m['e'])
    try:
        from . import orgchart
        for p in orgchart.chart(store):
            n, e = str(p.get('name') or '').lower(), str(p.get('email') or '').lower()
            if w in (n, e) or (n and n.split()[0] == w): out |= {x for x in (n, e) if x}
    except Exception: pass
    return out


def recipient(store, about: str) -> str:
    """The one address a person is kept under - an address or domain as given, else the one a name finds in their mail or the org chart.
    ValueError when the name finds none, or several (the model asks which)."""
    w = ' '.join(str(about or '').split()).lower()
    if '@' in w or re.fullmatch(r'[\w-]+(\.[\w-]+)+', w): return w
    hits = sorted(n for n in _names(store, w) if '@' in n)
    if not hits: raise ValueError(f'No address is known for {about!r} - say their address, and it is kept for them.')
    if len(hits) > 1: raise ValueError(f"{about!r} is more than one person here ({', '.join(hits[:4])}) - say which address.")
    return hits[0]


SUBJECT_WORDS = ('`subject`: what it is about, in a few words ("meeting hours", "who handles payroll questions", "Gail\'s role") - the same '
                 'subject as a line it corrects, which it then replaces; a new subject is a new line')


def remember(store, text: str, subject: str = '', about: str = '', actor: str = 'owner', signature: bool = False, doc: str = '') -> dict:
    """THE ONE ROAD FOR WHAT THE OWNER SAID - the Assistant's memory.remember, every agent's remember tool, the Memory page. His words,
    kept as said; `subject` names what it is about, and the newest word on a subject stands: the line before it on that subject - his own
    or one Taskuary learned - is replaced, kept as history. `about`: the person it is about (a name or an address); a line about the owner
    himself, or nobody, is general and rides into every task. In use at once. {ok, key, text, subject, replaced, already}.
    `signature`: the words ARE how he signs - kept in the signature's one home, the saved signature every email carries (signatures.keep;
    the walk, 2026-11-21: kept as a memory line, "Best, Alex" never reached a card). {ok, text, signature: True}.
    `doc` soul or counsel: who he IS, or how the Assistant speaks to him - appended to that document of his (told)."""
    if signature:
        from .signatures import keep
        return {'ok': True, 'text': keep(store, str(text or ''), actor), 'signature': True, 'subject': 'signature', 'replaced': None}
    from .concierge import redact               # a token typed into a fact never lands in the memory every prompt reads
    t = redact(' '.join(str(text or '').split()).lstrip('-* ').strip())
    if not t: raise ValueError('say the fact to remember')
    # ...AN AGENT KEEPS ONE FACT HE SAID, NEVER A DOCUMENT (red team round 5: a 40,096-character line went in as his word, in place of a rule of
    # his own, and rode into every prompt from then on). His own lines, typed on the Memory page or said to the Assistant, are his to size
    if str(actor).startswith('agent') and (len(t) > SAID_MAX or len(' '.join(str(subject or '').split())) > SUBJECT_MAX):
        raise ValueError(f"not kept: a memory line is one fact in a sentence or two - {SAID_MAX} characters at most, its subject a few words - "
                         f"and this is {len(t):,}. Nothing in the memory changed. Keep the one fact that changes future work, in the owner's "
                         "words; anything longer belongs in the task's files.")
    if doc: return told(store, doc, t, actor)
    subject = subject if subject_of(subject) else (_key(t) or t.lower())        # ...none named: a line of its own, which only its own words correct
    w = ' '.join(str(about or '').split()).lower()
    me = owner_names(store)
    who = '' if not w or w in me else w
    if who and '@' not in who:
        try: who = recipient(store, who)
        except ValueError: pass                 # ...a name no address is known for is kept as the name
    people = (names(t) - me) | ({who} if who else set())
    olds = [r for r in rows(store) if r['Kind'] in (SAID, INFERRED) and subject_of(r['Subject']) == subject_of(subject)]
    # ...SAID AGAIN IS NOT SAID TWICE (the owner, 2026-11-14: "be careful not to make the memory file too big"), whatever subject it came with
    if (same := next((r for r in rows(store, SAID) if _same(r['Text'], t)), None)):
        return {'ok': True, 'key': same['key'], 'text': t, 'subject': same['Subject'], 'already': True, 'replaced': None}
    rid = _add(store, SAID, t, subject, people, source=actor, workstream=next((r['Workstream'] for r in olds if goal_of(r)), ''))   # ...his word on one profile's goal stays that profile's
    for r in olds: _down(store, r['Id'], 'replaced', rid)
    render(store)
    gone = next((r['Text'] for r in reversed(olds)), None)
    return {'ok': True, 'key': str(rid), 'text': t, 'subject': subject_of(subject), 'replaced': gone, 'already': False}


def has_said(store, text: str) -> bool:
    "Whether a line he said already says `text` - the same words, whatever the case, the spacing or a closing full stop."
    return any(_same(r['Text'], text) for r in rows(store, SAID))


TOLD_DOCS, TOLD = ('soul', 'counsel'), '## Told to the Assistant'
TOLD_INTRO = '<!-- what you told the Assistant to keep here, in your words; yours to edit or delete -->'
DOC_READS = {'soul': 'read by triage · drafts · the Assistant · agents · the digest', 'counsel': 'read by the Assistant · the morning brief'}


def told(store, doc: str, text: str, actor: str = 'owner') -> dict:
    """Who the owner IS (SOUL.md) and how the Assistant speaks to him (COUNSEL.md): one line appended under TOLD, outside every generated
    block, never a rewrite - his own documents, read by their own readers. The audit row keeps the document as it was before."""
    if doc not in TOLD_DOCS: raise ValueError(f'the chat writes only {" or ".join(TOLD_DOCS)} - not {doc!r}')
    old = store.get_doc(doc)
    if not (old or '').strip(): old = shipped.text(doc)
    line = f'- {text}'
    if line in old.splitlines(): return {'ok': True, 'text': text, 'doc': doc, 'already': True, 'title': f'{doc.upper()}.md'}
    if TOLD in old:
        head, rest = old.split(TOLD, 1)
        parts = rest.split('\n## ', 1)
        new = head + TOLD + parts[0].rstrip('\n') + '\n' + line + '\n' + ('\n## ' + parts[1] if len(parts) > 1 else '')
    else: new = old.rstrip('\n') + f'\n\n{TOLD}\n{TOLD_INTRO}\n{line}\n'
    store.save_doc(doc, new, actor)
    store.audit('doc', 0, 'assistant_told', actor, detail={'doc': doc, 'line': text[:400], 'before': old})
    return {'ok': True, 'text': text, 'doc': doc, 'title': f'{doc.upper()}.md'}


def decision(store, ev: str) -> str:
    """The piece of work an act was part of - its task, else the act itself: a reply, the edit of its draft and a word to its agent are ONE
    decision of his, and counted once (one of them put a line in use by itself, 2026-12-22). A chat that is no work of its own (the
    Assistant's, never closed) is not one decision: each word there is its own."""
    m = re.fullmatch(r'(rv|task|fs|msg|sv|say)(\d+)', str(ev or ''))
    if not m: return str(ev or '')
    kind, n = m.group(1), int(m.group(2))
    if kind in ('task', 'fs'): return f'task{n}'
    q = {'rv': 'SELECT COALESCE(r.TaskId, m.TaskId) t FROM review r LEFT JOIN message m ON m.MessageId=r.MessageId WHERE r.ReviewId=?',
         'say': 'SELECT TaskId t FROM comment WHERE CommentId=?'}.get(kind, 'SELECT TaskId t FROM message WHERE MessageId=?')
    t = (store._one(q, (n,)) or {}).get('t')
    from .store import INTERNAL_TASK_BASE
    return f'task{t}' if t and t < INTERNAL_TASK_BASE else f'msg{n}' if kind == 'sv' else str(ev)


def distinct(store, evs, but=()) -> list:
    "One act per decision among `evs`, none of a decision already in `but`."
    seen, out = {decision(store, e) for e in but}, []
    for e in evs:
        if (d := decision(store, e)) not in seen: seen.add(d); out.append(e)
    return out


def _sender(scope, key, people=()):
    if scope == 'sender': return str(key or '').strip().lower()
    # Reflection records whom the lesson concerns in People, without a sender scope.
    if scope == 'global' and len(people) == 1: return next(iter(people)).strip().lower()
    return ''


def _apart(r, scope, key, people=()) -> bool:
    "A general lesson and a sender's own rule cannot share evidence, even when their subjects match."
    return _sender(r['Scope'], r['ScopeKey'], r['people']) != _sender(scope, key, people)


def _anothers(r, scope, key) -> bool:
    """Whether a line is another sender's own than the one this is about. Only a line kept for a sender is: whom a general one names may be who
    handles the work ("you leave invoices to Omar"), and that bears on every sender's mail."""
    return scope == r['Scope'] == 'sender' and _apart(r, scope, key)


def rejected(store, scope: str = 'global', key: str = '') -> list:
    "The learned lines he marked Wrong that bear on this sender or topic, oldest first - none that was only ever about another sender."
    q, args = "SELECT * FROM memory_line WHERE Kind=? AND Status='wrong'", [INFERRED]
    if until := getattr(store, 'memory_until', None): q += ' AND At<?'; args.append(until)
    return [r for r in map(_row, store._rows(q + ' ORDER BY UpdatedAt, Id', tuple(args)))
            if not _anothers(r, scope, key)]


# ── what was inferred ────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def infer(store, text: str, subject: str, ev=(), people=(), scope: str = 'global', key: str = '', source: str = 'learn',
          confirmed: bool = False, workstream: str = None) -> dict:
    """A line learned from what the owner did. The same subject (or, no press of his, the same words) learned again is the same line with more evidence - its
    newest words until it is in use, and after that only a reflection's own REWORD_AT decisions put it better, never one he keeps. Each
    decision of his counts once, for or against. In use by itself at AUTO_AT of them, or at once when `confirmed` (a "from now on" press). Never over
    what he said on that subject, never over a line he marked Wrong, never a record (past MAX_WORDS). {} when not written.
    A statement of what he is driving (source GOALS, under `workstream`) comes whole: AUTO_AT decisions or nothing, and it replaces the one before."""
    t = ' '.join(str(text or '').split()).lstrip('-* ').strip()
    sk, ev = subject_of(subject), distinct(store, [e for e in (str(e).strip() for e in ev or ()) if e])
    if not t or not sk or len(t.split()) > (GOAL_WORDS if source == GOALS else MAX_WORDS) or (source == GOALS and len(ev) < AUTO_AT): return {}
    # Read live candidates first. A Wrong between reads must still veto a fresh copy.
    have = rows(store, INFERRED)
    about = {str(p).strip().lower() for p in people or ()} | names(t)
    ppl = about | ({_sender(scope, key)} if scope == 'sender' and key else set())
    for r in rejected(store, scope, key):
        person = _sender(r['Scope'], r['ScopeKey'], r['people'])
        same = _same(r['Text'], t)
        # The sender of the new mail says nothing about who handles the work in an identical general rule.
        if same and r['Scope'] == 'global' and scope == 'sender': return {}
        if person and ppl and person not in ppl: continue
        if (subject_of(r['Subject']) == sk and source != GOALS) or same: return {}      # ...a goal's one subject outlives a wrong reading of it (learning.drive)
    if any(r['Kind'] == SAID and subject_of(r['Subject']) == sk for r in rows(store, SAID)): return {}
    # ...the line on this subject about the same one; naming nobody, the only general line there is on it is meant, whomever that names
    on = [r for r in have if subject_of(r['Subject']) == sk]
    goal = next((r for r in on if goal_of(r)), None)
    if goal and (source != GOALS or goal['Confirmed'] == OWNER_KEPT or set(ev) <= set(goal['ev'])): return goal
    have = [r for r in have if not _apart(r, scope, key, about)]
    hit = None if source == GOALS else next((r for r in on if r in have), on[0] if len(on) == 1 and not ppl and on[0]['Scope'] == 'global' else None) or next((r for r in have if _same(r['Text'], t)
               and not (pressed(r) or source.startswith('verdict:')) and (r['Scope'], r['ScopeKey'] or '') == (scope or 'global', key or '')), None)
    if hit:
        more = distinct(store, ev, [*hit['ev'], *hit['against']])
        if not more and (hit['Confirmed'] or not confirmed): return hit
        allev, used = hit['ev'] + more, hit['Confirmed'] or confirmed or hit['N'] + len(more) >= AUTO_AT
        better = not hit['Confirmed'] or (hit['Confirmed'] != OWNER_KEPT and source == 'reflect' and len(more) >= REWORD_AT)
        store._exec("UPDATE memory_line SET Text=?, Ev=?, N=N+?, Confirmed=?, People=?, UpdatedAt=? WHERE Id=? AND Status='live'",
                    (t if better else hit['Text'], ','.join(allev), len(more), int(used),
                     ','.join(sorted(set(hit['people']) | ppl)), _now(), hit['Id']))
        return _settled(store, hit['Id'])
    try:
        from .workstreams import of_evidence
        ws = of_evidence(store, ev) if workstream is None else workstream
    except Exception: ws = ''
    rid = _add(store, INFERRED, t, sk, ppl, scope, key, ev, confirmed or len(ev) >= AUTO_AT, source, ws)
    if goal: _down(store, goal['Id'], 'replaced', rid)
    return _settled(store, rid)


def goals(store) -> list:
    "What he is driving, as it stands: the lines in use, a profile at a time in PARTS' order - none of a personal profile."
    from .workstreams import personal
    off = personal(store)
    return sorted((r for r in in_use(store) if goal_of(r) and r['Workstream'] not in off), key=lambda r: (r['Workstream'], list(PARTS).index(goal_of(r))))


def no_goal(store) -> list:
    "The profiles with no goal standing, each as the line he can write it on: [{key, slug, name}]."
    from .workstreams import shown
    has = {r['Workstream'] for r in goals(store) if goal_of(r) == 'driving'}
    ps = [(w['slug'], w['name']) for w in shown(store) if not w['personal']] or [('', '')]
    return [{'key': f'goal:{s}', 'slug': s, 'name': n} for s, n in ps if s not in has]


def _settled(store, rid) -> dict:
    "A learned line written: the memory trimmed to its caps, LEARNED.md redrawn, and the line as it now stands ({} when it fell out)."
    _trim(store); render(store)
    r = _row(store._one('SELECT * FROM memory_line WHERE Id=?', (rid,)))
    return r if r['Status'] == LIVE else {}


def _about_of(r) -> str:
    "Whom or what a learned line is about, as one key - its scope key, else its people - '' for a general line."
    return str(r.get('ScopeKey') or '').lower() if r.get('Scope') != 'global' and r.get('ScopeKey') else ','.join(r['people'])


def _trim(store) -> int:
    """THE MEMORY STAYS SHORT (the owner, 2026-11-23: "don't write too much detail in memory, otherwise it's basically the hub"): of the
    learned lines in use at most CAP, of those still being seen LEARNING, and in each at most PER_ABOUT about one person or topic - past it
    the line least recently borne out goes first, the weaker of two seen at once. What he said is never trimmed, and neither is a line his
    own presses made (`pressed`) or one he said to Keep: one was dropped at N=1 after a dozen presses on one topic, and that mail came back as work to watch
    (2026-11-26). Returns the lines gone."""
    n = 0
    for used, cap in ((True, CAP), (False, LEARNING)):
        rs = sorted((r for r in rows(store, INFERRED) if bool(r['Confirmed']) == used and not pressed(r) and r['Confirmed'] != OWNER_KEPT), key=lambda r: (str(r['UpdatedAt']), r['N'], r['Id']))[::-1]
        per, kept = {}, 0
        for r in rs:
            a = _about_of(r)
            per[a] = per.get(a, 0) + 1
            if kept < cap and (not a or per[a] <= PER_ABOUT): kept += 1; continue
            _down(store, r['Id'], 'dropped'); n += 1
    return n


def weaken(store, subject: str, ev=(), press: bool = False, scope: str = 'global', key: str = '') -> dict:
    """Acts of his that go against a learned line (the model reads that they do, and names the line's subject): one less behind it for each
    decision among them, once - below AUTO_AT it is out of use until his acts bear it out again, at none it is gone. Kept on the line with
    whether it was in use, so an Undo puts it back as it was (withdraw). Never his own line, nor one he said to Keep; and a line his
    presses made is lowered only by a `press` of his, never by what a reflection read. {} when none was lowered."""
    on = [r for r in rows(store, INFERRED) if subject_of(r['Subject']) == subject_of(subject) and not _anothers(r, scope, key)]
    # ...its own line on the subject, else the only one there is: a press on one sender's mail can go against a general line
    r = next((r for r in on if not _apart(r, scope, key)), on[0] if len(on) == 1 else None)
    if not r or r['Confirmed'] == OWNER_KEPT or (pressed(r) and not press): return {}
    new = distinct(store, [e for e in ([ev] if isinstance(ev, str) else ev) if e], [*r['ev'], *r['against']])
    if not new: return {}
    n, against = max(0, r['N'] - len(new)), {**r['against'], **{e: str(int(r['Confirmed'] or 0)) for e in new}}
    store._exec('UPDATE memory_line SET N=?, Confirmed=?, Against=? WHERE Id=?', (n, int(bool(r['Confirmed']) and n >= AUTO_AT),
                ','.join(f'{e}:{was}' for e, was in against.items()), r['Id']))
    if not n: _down(store, r['Id'], 'dropped')
    logger.info(f"memory: {', '.join(new)} went against the learned line on {r['Subject']!r}")
    render(store)
    return _row(store._one('SELECT * FROM memory_line WHERE Id=?', (r['Id'],)))


def withdraw(store, ev: str) -> int:
    """A verdict undone takes back what it fed: its id leaves every learned line's evidence, for it or
    against it (a line it had put out of use, or down, stands again as it was), a line with none left goes unless he said to Keep it, and the correction triage reads as evidence of the same press goes with it. Returns the lines touched."""
    ev = str(ev or '').strip()
    if not ev: return 0
    if (on := re.fullmatch(r'(msg|task)(\d+)', ev)):
        store._exec(f"DELETE FROM correction WHERE {'MessageId' if on.group(1) == 'msg' else 'TaskId'}=?", (int(on.group(2)),))
    n = 0
    for r in rows(store, INFERRED):
        if ev not in r['ev']: continue
        rest = [e for e in r['ev'] if e != ev]
        if rest or r['Confirmed'] == OWNER_KEPT:
            confirmed = r['Confirmed']
            if confirmed != OWNER_KEPT and pressed(r) and r['Source'].split(':', 1)[1] not in FOR_GOOD and r['N'] == AUTO_AT:
                confirmed = 0
            store._exec('UPDATE memory_line SET Ev=?, N=MAX(1, N-1), Confirmed=?, UpdatedAt=? WHERE Id=?',
                        (','.join(rest), confirmed, _now(), r['Id']))
        else: _down(store, r['Id'], 'forgotten')
        n += 1
    live = rows(store, INFERRED)
    for r in rows(store, INFERRED, live=False):
        if ev not in r['against'] or r['Status'] not in (LIVE, 'dropped'): continue
        if r['Status'] != LIVE and (r['N'] or any(subject_of(o['Subject']) == subject_of(r['Subject']) and not _apart(o, r['Scope'], r['ScopeKey'], r['people']) for o in live)): continue      # ...fell to the caps, or learned afresh since
        was = int(r['against'].pop(ev))
        store._exec('UPDATE memory_line SET N=N+1, Confirmed=?, Against=?, Status=?, UpdatedAt=? WHERE Id=? AND Status=?',
                    (max(was, int(r['N'] + 1 >= AUTO_AT)) if not r['against'] or r['N'] + 1 >= AUTO_AT else r['Confirmed'],
                     ','.join(f'{e}:{w}' for e, w in r['against'].items()), LIVE, _now(), r['Id'], r['Status']))
        n += 1
    if n: render(store)
    return n


def taught_on(store, src: str, kind: str = '') -> bool:
    "Whether a verdict on `src` (msg12, task7) taught a line that still stands - `kind` narrows it to one verdict."
    return any(src in r['ev'] and (not kind or r['Source'] == f'verdict:{kind}') for r in rows(store, INFERRED))


def lessons(store, since: str = '') -> list:
    "The lines the owner's verdicts taught since `since` that still stand, newest first: [{ev, kind, text, key, at}]."
    return [{'ev': (r['ev'] or [''])[0], 'kind': r['Source'].split(':', 1)[1], 'text': r['Text'], 'key': r['key'], 'at': r['At']}
            for r in reversed(rows(store, INFERRED)) if str(r['Source']).startswith('verdict:') and str(r['At']) >= (since or '')]


# ── the owner's hand: Keep, Wrong, Forget, No longer true ────────────────────────────────────────────────────────────────────────────
def mark(store, key, how: str, text: str = '') -> dict:
    """keep (he said a learned line is right - in use from now on; nothing asks him to), wrong (it was never true - never learned again), forget (out for now),
    ended (it was true and stopped: kept as history). THAT LINE ONLY: the acts it was read from still stand behind any other line and as
    triage's corrections - an act is taken back by its own Undo (withdraw). His own line takes forget and ended only. ValueError in plain words; LookupError
    when the line is not there. {ok, key, how, text}. edit: what he is driving, in his own words (`text`) - his from then on (remember)."""
    how = {'confirm': 'keep', 'adopt': 'keep'}.get(how, how)
    if how not in ('keep', 'wrong', 'forget', 'ended', 'edit'): raise ValueError(f'say keep, wrong, forget or ended - not {how!r}')
    if str(key) == 'signature': return _forget_signature(store, how)
    with store.lock:
        # ...a goal he writes where none was worked out (`goal:<profile>`, no_goal): most of what he does for it may never pass through here
        if how == 'edit' and (new := next((x for x in no_goal(store) if x['key'] == str(key)), None)):
            sub = goal_subject('driving', new['slug']); out = remember(store, text, sub)
            store._exec('UPDATE memory_line SET Workstream=? WHERE Id=?', (new['slug'], int(out['key']))); render(store)
            return out | {'how': how}
        r = get(store, key)
        # ...a goal read anew while he typed his own words for it: his words stand, under the same subject
        if not r or (r['Status'] != LIVE and (how, r['Status']) != ('edit', 'replaced')): raise LookupError(GONE)
        if how == 'edit':
            if not goal_of(r): raise ValueError('only what you are driving is edited here - tell Taskuary what is true instead, and it replaces the line')
            return remember(store, text, r['Subject']) | {'how': how}
        if r['Kind'] == SAID and how in ('keep', 'wrong'):
            if how == 'keep': return {'ok': True, 'key': r['key'], 'how': how, 'text': r['Text'], 'already': True}
            raise ValueError(YOURS)
        if how == 'keep': store._exec('UPDATE memory_line SET Confirmed=?, UpdatedAt=? WHERE Id=?', (OWNER_KEPT, _now(), r['Id']))
        else:
            _down(store, r['Id'], {'wrong': 'wrong', 'forget': 'forgotten', 'ended': 'closed'}[how])
    render(store)
    return {'ok': True, 'key': r['key'], 'how': how, 'text': r['Text']}


def named(store, tid: int, said) -> list:
    """The lines in use an agent on task `tid` named by their words, as owner_memory reads them out: [{key, text}] - what a card to forget
    them shows and its press takes out. ValueError naming each that is not one of them, or is more than one."""
    if isinstance(said, (str, dict)): said = [said]
    mine, out, bad = list(_task_lines(store, tid, in_use(store))), [], []
    for w in (str(x.get('text') or '') if isinstance(x, dict) else str(x) for x in said or ()):
        hit = [r for r in mine if any(_same(x, w) for x in (said_line(r), said_line(r, True)))] or [r for r in mine if _same(r['Text'], w)]
        if not hit or len({said_line(r) for r in hit}) > 1: bad.append(f'"{w[:120]}" ' + ('is more than one memory: give its (about: ...) too' if hit else 'is not a memory in use'))
        else: out += [{'key': r['key'], 'text': said_line(r)[2:]} for r in hit]
    if bad: raise ValueError('; '.join(bad))
    if not out: raise ValueError('no memory was named')
    return list({x['key']: x for x in out}.values())


def forget_shown(store, lines) -> dict:
    "His press on a card of `named` lines: each forgotten (mark) where it still reads as shown; one that changed or went since is left, and said."
    gone, left = [], []
    for x in lines:
        with store.lock:
            r = next((r for r in in_use(store) if r['key'] == str(x['key'])), None)
            if r and said_line(r)[2:] == x['text']: mark(store, x['key'], 'forget'); gone.append(x['text'])
            else: left.append(x['text'])
    return {'forgotten': gone, 'left': left, 'performed': f"{len(gone)} of {len(lines)} taken out of your memory"
            + (f". Changed or gone since this card was shown, so left alone: {'; '.join(left)}" if left else '')}


def _forget_signature(store, how):
    if how != 'forget': raise ValueError('your signature is yours - Forget takes it off, Settings changes it')
    was = str(store.get_setting('email_signature') or '')
    store.set_setting('email_signature', '', 'owner')
    store.audit('setting', 0, 'signature_kept', 'owner', detail={'before': was, 'after': ''})
    return {'ok': True, 'key': 'signature', 'how': how, 'text': was}


# ── facts ────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _ledger(store, people) -> list:
    """THE SEAM FOR THE LEDGER (redesign/r1-ledger): what it knows about these people - a role, an address, a vendor id - as
    [{who, text, source: 'ledger'}]: the addresses he gave or mailed for them, read off the one record of what exists (ledger.rows)."""
    from . import ledger
    who = {str(p).lower() for p in people or [] if p}
    out = []
    try:
        for r in ledger.rows(store, kind='address', limit=400):
            subj, val = str(r.get('Subject') or '').lower(), str(r.get('Value') or '')
            # ...NOBODY ASKED ABOUT IS NOBODY'S ADDRESSES (walk 26, 2026-11-27: a lookup about a subject, which names no one, answered with
            # every address on record): None is everyone, an empty set is no one
            if people is not None and not (subj in who or val.lower() in who): continue
            if (t := ledger.said(r)) not in {o['text'] for o in out}: out.append({'who': r.get('Subject') or val, 'address': next((x for x in (subj, val) if '@' in x), ''), 'text': t, 'source': 'ledger'})
    except Exception as e: logger.debug(f'memory: the ledger was not read - {e}')
    return out[:20]


def _seen(store, tid):
    "Whether a person is shown to the agent on task `tid` (workstreams.knows, asked once per address) - everyone, with no task."
    from . import workstreams
    got = {}
    def ok(e):
        e = str(e or '').lower()
        if e not in got: got[e] = workstreams.knows(store, tid, e)
        return got[e]
    return ok if tid else lambda e: True


def facts(store, people=None, tid=None) -> list:
    """[{who, text, source}] - what is simply so about these people (None: everyone): their place on his org chart, a sender his rule skips,
    and what the ledger knows. What he owes them is the task's own (owed.lines, in of_task) - never every promise in every reader's budget. Read live, never copied. `tid`: as the
    agent on that task is shown them - never the people of another profile (workstreams.knows)."""
    if tid: seen = _seen(store, tid); return [f for f in facts(store, people) if seen(f.get('address') or f['who'])]
    want = None if people is None else {str(p).lower() for p in people if p}
    hit = lambda e: want is None or str(e or '').lower() in want
    out = []
    try:
        from . import orgchart
        for p in orgchart.chart(store):
            e = str(p.get('email') or '').lower()
            if e and hit(e) and (rel := orgchart.relation_of(store, e, p.get('name') or '')):
                out.append({'who': e, 'text': f"{p.get('name') or e} ({e}): {rel}", 'source': 'org chart'})
    except Exception as e: logger.debug(f'org chart facts: {e}')
    try:
        for p in store.list_policies(active_only=True):
            e = str(p.get('Pattern') or '').lower()
            if p.get('Kind') == 'sender' and p.get('Action') == 'skip' and hit(e): out.append({'who': e, 'text': f'Mail from {e} is skipped - your rule', 'source': 'your rules'})
    except Exception as e: logger.debug(f'rule facts: {e}')
    return out + _ledger(store, want)


# ── out: what a reader is given ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _about_suffix(r) -> str:
    k = ' '.join(str(r.get('ScopeKey') or '').split())
    return f" (about: {SCOPE_SAYS[r['Scope']].format(k)})" if k and r.get('Scope') in SCOPE_SAYS else ''


def said_line(r, subject: bool = False) -> str:
    "A line as a reader is given it: its words, whom or what it is about, and - for what he said or is driving - the subject a correction names."
    return f"- {r['Text']}{_about_suffix(r)}" + (f" [subject: {r['Subject']}]" if subject and (r['Kind'] == SAID or goal_of(r)) else '')


def _elsewhere(r, ws: str) -> bool: return bool(ws and r.get('Workstream') and r['Workstream'] != ws)
def _bears(r, who: set, doms: set, ws: str) -> bool:
    "A line about nobody is everyone's; one about people, theirs; one learned under another workstream, not this task's."
    if _elsewhere(r, ws): return False
    if r.get('Scope') == 'sender_domain': return str(r.get('ScopeKey') or '').lower() in doms
    if r.get('Scope') in ('subject', 'source'): return False
    return not r['people'] or bool(set(r['people']) & who)


SAID_HEAD, FACT_HEAD, LEARNED_HEAD = "## What the owner said", '## Facts about the people on it', '## Learned from what he did, borne out by his own acts'
OWED_HEAD = '## Owed on this task'
NEAR = 2                      # the lines about someone NOT on the task a task still takes, when their subject is its subject
def _stems(t) -> set: return {w[:5].rstrip('s') or w[:5] for w in re.findall(r'[a-z0-9][a-z0-9-]{3,}', _ADDR.sub(' ', str(t or '').lower()))}


def _near(store, topic: str, rs: list) -> set:
    """The keys of the NEAR lines about other people whose subject is this task's ("send payroll questions to Gail now", kept about Erin,
    on a vendor's payroll question where Erin is nobody - 2026-11-14): by meaning where an embedder says, else by two words they share - a
    ranking, never a verdict."""
    if not str(topic or '').strip() or not rs: return set()
    try:
        from . import textsim
        got = textsim.rank(store, topic, [(r['key'], f"{r['Subject']}: {r['Text']}") for r in rs], least=textsim.floor(store))
    except Exception: got = None
    if got is not None: return {k for k, _ in sorted(got, key=lambda x: -x[1])[:NEAR]}
    want = _stems(topic)
    hits = sorted(((len(want & _stems(f"{r['Subject']} {r['Text']}")), r['Id'], r['key']) for r in rs), reverse=True)
    return {k for n, _, k in hits[:NEAR] if n >= 2}


def for_task(store, people=(), workstream: str = '', target: str = '', topic: str = '') -> str:
    """THE ONE BLOCK THAT RIDES INTO A TASK (an agent's brief, a draft): everything the owner said that bears on it - every line about
    nobody, every line about the people on it, by address or name, and the few about others whose subject is the task's own (`topic`) -
    with the subject each is kept under; the facts about the people on it; and the learned lines he confirmed that bear on it, within
    TASK_CAP. '' when the memory holds nothing for it."""
    who = {str(p).lower() for p in people if p}
    for p in list(who): who |= _names(store, p) if '@' in p else set()
    doms = {p.rsplit('@', 1)[1] for p in who if '@' in p}
    live = in_use(store)
    off = [r for r in live if r['people'] and r.get('Scope') not in ('subject', 'source', 'sender_domain') and not _bears(r, who, doms, workstream)]
    near = _near(store, topic, off)
    rs = [r for r in live if _bears(r, who, doms, workstream) or r['key'] in near]
    said = [said_line(r, True) for r in rs if r['Kind'] == SAID]
    fs = [f"- {f['text']}" for f in facts(store, {p for p in who if '@' in p})] if who else []
    learned, n = [], 0
    for r in reversed([r for r in rs if r['Kind'] == INFERRED]):
        l = said_line(r)
        if n + len(l) > TASK_CAP: break
        learned.append(l); n += len(l) + 1
    parts = [(SAID_HEAD, said), (FACT_HEAD, fs), (LEARNED_HEAD, learned[::-1])]
    return '\n\n'.join(f'{h}\n' + '\n'.join(ls) for h, ls in parts if ls)


def signature(store) -> str:
    "His saved email signature on one line ('' for none) - the Memory page shows it among what he said, and every task's agent is given it (of_task)."
    return ' / '.join(l.strip() for l in str(store.get_setting('email_signature') or '').splitlines() if l.strip())


def of_task(store, tid) -> str:
    """WHAT IS TRUE ABOUT THE OWNER THAT BEARS ON TASK `tid` - THE ONE BLOCK EVERY ROAD HANDS ITS AGENT: the brief a CLI or ACP session opens on
    (context.build) and every turn of a chat's (general.learned_block). What he said - his saved signature among it - the facts about the people
    on it, what his acts bore out (for_task). Two roads each read it their own way, and a line on one was missing on the other (the replays,
    2026-12-09: a drafted post claimed his role from nothing it was given). '' on a stranger's task: what he knows is not theirs to read (origin.py)."""
    from . import origin
    from .workstreams import of_task as ws_of
    try:
        if origin.stranger(store, tid): return ''
        ms, t = (origin.heard(store, tid), store.get_task(tid) or {}) if tid else ([], {})
        got = for_task(store, set().union(*map(people_of, ms)) if ms else set(), ws_of(store, tid) if tid else '', target=f'task:{tid}',
                       topic=f"{t.get('Title') or ''} {t.get('Summary') or ''}")
    except Exception as e: logger.debug(f'memory of task {tid}: {e}'); return ''
    from . import owed                  # ...and WHAT IS OWED ON IT - whom, since when (owed.lines): the same line the opening page says
    if tid and (ow := owed.lines(store, tid)): got = '\n\n'.join(x for x in (got, OWED_HEAD + '\n' + '\n'.join(f'- {l}' for l in ow)) if x)
    from .signatures import told        # his saved signatures, and how email goes, as facts (the owner, 2026-12-11: "email signs like posts")
    if not (line := told(store)): return got
    return got.replace(SAID_HEAD + '\n', f'{SAID_HEAD}\n{line}\n', 1) if SAID_HEAD in got else '\n\n'.join(x for x in (f'{SAID_HEAD}\n{line}', got) if x)


def _task_lines(store, tid, rs):
    """Apply the same profile and sender visibility to memory and its change list."""
    from . import workstreams
    ws, seen = workstreams.of_task(store, int(tid)) if workstreams.shown(store) else '', _seen(store, tid)
    for r in rs:
        if _elsewhere(r, ws): continue
        people = [*r['people'], *([r.get('ScopeKey')] if r.get('Scope') == 'sender' else [])]
        mail = [p for p in people if '@' in str(p or '')]
        if not mail or any(seen(p) for p in mail): yield r


def whole(store, reader: str = 'triage', target: str = '', cap: int = WHOLE_CAP, people: bool = True, subject: bool = False, tid=None) -> str:
    """Everything in use, in the order it was kept - for a reader that decides on all of it (triage, the routing judge, the Assistant).
    Lines about one sender or topic come too: triage weighs them for mail about that. Past `cap` the learned lines about one sender or topic
    go first, oldest first, said in the log; what he said is never left out, and a line his presses made is the last to go. The same bytes for every mail while nothing changes.
    `people` False leaves out every line about someone (an evaluation's arm); `subject` names the subject of each line he said or is driving.
    `tid`: read by the agent on that task - a line learned under another profile, or about people of another profile alone, is not its
    to read, nor are their facts (walk 26, 2026-11-27: Harbor's agent looked up the memory and read Northwind's people)"""
    rs = [r for r in in_use(store) if people or not (r['people'] or r.get('Scope') == 'sender')]
    if tid: rs = list(_task_lines(store, tid, rs))
    fs = [f"- {f['text']}" for f in facts(store, tid=tid)] if people else []
    used = sum(len(said_line(r)) + 1 for r in rs if r['Kind'] == SAID) + sum(len(l) + 1 for l in fs)
    scoped = lambda r: r['Kind'] == INFERRED and r.get('Scope') != 'global'
    keep, over = set(), 0
    for r in sorted((r for r in rs if r['Kind'] == INFERRED), key=lambda r: (not pressed(r), scoped(r), -r['Id'] if scoped(r) else r['Id'])):
        n = len(said_line(r)) + 1
        if used + n > cap: over += 1; continue
        keep.add(r['Id']); used += n
    if over: logger.warning(f'{reader} read the memory without {over} learned line(s) about one sender or topic - past its {cap:,}-character cap')
    parts = [(SAID_HEAD, [said_line(r, subject) for r in rs if r['Kind'] == SAID]), ('## Facts', fs),
             (LEARNED_HEAD, [said_line(r, subject) for r in rs if r['Id'] in keep])]
    return '\n\n'.join(f'{h}\n' + '\n'.join(ls) for h, ls in parts if ls)


def notes(store) -> list:
    """Every line in use, note-shaped for the readers that rank them against one message (ingest.relevant_notes): {Note, Scope, ScopeKey,
    Source, MemoryId, Key, Own, Active}."""
    return [{'Note': r['Text'], 'Scope': r.get('Scope') or 'global', 'ScopeKey': r.get('ScopeKey') or None, 'Own': r['Kind'] == SAID,
             'Source': 'owner' if r['Kind'] == SAID else 'verdict' if str(r['Source']).startswith('verdict:') else 'learned',
             'MemoryId': r['Id'], 'Key': r['key'], 'Active': 1, 'People': r['people']} for r in in_use(store)]


def standing(store) -> list:
    "The note-shaped lines a message is held against: every line about one sender, domain, topic or mailbox, and every general line he said."
    return [n for n in notes(store) if n['Scope'] != 'global' or n['Own']]


def bring(store) -> list:
    "What his verdicts on the Advisor's ideas taught that he confirmed - what is worth raising, and what is not."
    return [said_line(r) for r in in_use(store) if str(r['Source']).startswith('verdict:idea')]


def about(store, who: str) -> dict:
    """{who, names, relation, lines: [{key, text, kind, own, status}]}: every line that names this person, by address or name, and what the
    org chart says they are to the owner - the answer to "who's Gail to me", read, never guessed."""
    ns = _names(store, who)
    hit = lambda r: bool(set(r['people']) & ns) or any(re.search(rf'(?<![\w@.]){re.escape(n)}(?![\w@])', r['Text'].lower()) for n in ns)
    out = [{'key': r['key'], 'text': r['Text'], 'subject': r['Subject'], 'kind': r['Kind'], 'own': r['Kind'] == SAID,
            'status': 'in use' if r['Kind'] == SAID or r['Confirmed'] else 'still being learned'} for r in rows(store) if r['Kind'] != FACT and hit(r)]
    rel = ''
    try:
        from . import orgchart
        rel = next((x for n in ns if '@' in n and (x := orgchart.relation_of(store, n))), '') or ''
    except Exception: pass
    return {'who': who, 'names': sorted(ns), 'relation': rel, 'lines': out}


def lookup(store, who: str = '', target: str = '') -> str:
    """The agent's lookup: what the memory holds about one person (`who`), else every line in use - what he said first, then the facts,
    then what was learned that his acts bore out; and how many learned lines are still being seen, never their text."""
    tid = int(str(target)[5:]) if str(target).startswith('task:') and str(target)[5:].isdigit() else None
    if str(who or '').strip():
        a = about(store, who)
        # ...and someone of another profile is said to be so, never read out and never "nothing" (the wall hides what an account holds, not that it is there)
        seen, known = _seen(store, tid), {n for n in a['names'] if '@' in n}
        if known and not any(seen(n) for n in known): return f"{who} is known from mail in an account of another of his profiles - what is kept about them is not read from this task"
        out = [f"{l['text']}" + (f" [subject: {l['subject']}]" if l['own'] else '') for l in a['lines'] if l['status'] == 'in use']
        fs = [f['text'] for f in facts(store, known, tid)]
        if not (out or fs or a['relation']): return f'the memory holds nothing about {who}'
        return '\n'.join([f"ABOUT {who}" + (f" - the org chart: {a['relation']}" if a['relation'] else '')] + [f'- {x}' for x in out + fs])
    text = whole(store, 'agents', target, subject=True, tid=tid)
    wait = sum(1 for r in rows(store, INFERRED) if not r['Confirmed'])
    return (text or 'nothing kept about the owner yet') + (f'\n\n({wait} learned line(s) are still being learned, not used yet.)' if wait else '')


# ── the Memory page ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────
SECTIONS = [{'slug': 'driving', 'title': 'What you are building', 'reads': 'learned from what you tell your agents, once a day - the Factory builds for it; Edit puts it in your words'},
            {'slug': 'said', 'title': 'What you said', 'reads': 'in your words - read by triage, every task it bears on, drafts and the Assistant'},
            {'slug': 'facts', 'title': 'Facts', 'reads': 'from your org chart, your sent mail and your rules - change them there'},
            {'slug': 'confirmed', 'title': 'Learned from what you did', 'reads': 'your own actions bore these out - read like what you said'}]
_EV_KIND = {'msg': 'message', 'rv': 'review', 'task': 'task', 'fs': 'deferred', 'sv': 'promise', 'idea': 'idea', 'say': 'said', 'out': 'outcome'}


def _evidence(ev) -> list:
    return [{'id': e, 'kind': _EV_KIND.get(re.match(r'[a-z]*', e).group(0), 'other'), 'date': None, 'label': e} for e in ev]


def page(store) -> dict:
    """What the Memory page draws, in the shape it reads: each line with its key, section and marks - what he said (Forget), the facts (read
    where they are kept), what his acts bore out (Wrong, Forget) - and what is still being seen (`hypothesis`: in use by itself once his
    acts bear it out; Wrong and Forget only - nothing asks him to confirm it). Within the same caps every reader has (_trim)."""
    from .capabilities import has_ai
    from .workstreams import names
    base, ws = {'evidence': [], 'steps': [], 'effective': None, 'seen': '', 'over_budget': []}, names(store)
    out = []
    if sig := signature(store): out.append({**base, 'key': 'signature', 'text': 'Your email signature: ' + sig,
                        'status': 'live', 'section_slug': 'said', 'own': True, 'subject': ''})
    for r in rows(store):
        own, goal = r['Kind'] == SAID, goal_of(r)
        out.append({**base, 'key': r['key'], 'text': r['Text'] + _about_suffix(r), 'status': 'live' if own or r['Confirmed'] else 'hypothesis',
                    'section_slug': 'driving' if goal else 'said' if own else 'confirmed', 'own': own, 'kept': bool(r['Confirmed']), 'subject': (r['people'] or [''])[0],
                    'evidence': _evidence(r['ev']), 'score': r['N'], 'seen': r['UpdatedAt'], 'said_subject': r['Subject'],
                    **({'goal': goal, 'profile': ws.get(r['Workstream'], '')} if goal else {}),
                    **({'taught': r['At']} if str(r['Source']).startswith('verdict:') else {})})
    out += [{**base, 'key': '', 'text': f['text'], 'status': 'live', 'section_slug': 'facts', 'own': False, 'kept': True, 'subject': f['who'],
             'fact': f['source']} for f in facts(store)]
    return {'lines': out, 'deleted': [], 'loose_evidence': [], 'soul': [], 'sections': SECTIONS, 'ai': has_ai(store), 'no_goal': no_goal(store)}


SAYS = {'said': 'Said by you', 'born': 'Learned - still being seen in what you do', 'kept': 'In use - your own actions bore it out',
        'replaced': 'Replaced by a newer word', 'wrong': 'Wrong, you said - never learned again', 'forgotten': 'Taken out',
        'closed': 'No longer true - kept as history', 'dropped': 'Fell out - stronger lines, or your actions went against it'}


def changes(store, days: int = 30, *, tid=None, limit=None) -> list:
    """What changed in the last `days`, newest first: [{at, action, says, text, status, key, standing, newest}] - read off the lines' own rows."""
    since = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')
    out = []
    rs = map(_row, store._rows('SELECT * FROM memory_line WHERE UpdatedAt>=? ORDER BY UpdatedAt DESC, Id DESC', (since,)))
    if tid is not None:
        if until := getattr(store, 'memory_until', None):
            rs = (r for r in rs if r['UpdatedAt'] < until)
        rs = _task_lines(store, tid, rs)
    for r in rs:
        act = r['Status'] if r['Status'] != LIVE else 'said' if r['Kind'] == SAID else 'kept' if r['Confirmed'] else 'born'
        standing = r['Status'] if r['Status'] != LIVE else 'own' if r['Kind'] == SAID else 'in_use' if r['Confirmed'] else 'watching'
        text = r['Text'] if tid is None or standing in ('own', 'in_use') else None
        out.append({'at': r['UpdatedAt'], 'action': act, 'says': SAYS[act], 'text': text, 'status': r['Kind'], 'score': r['N'],
                    'key': r['key'], 'standing': standing, 'newest': True})
        if limit and len(out) >= limit: break
    return out


def agent_changes(store, tid: int, count: int, about: str = '') -> str:
    """Read the Docs change list without turning retired or tentative lines into instructions."""
    if not tid or not 1 <= count <= 100: raise ValueError('Request 1 to 100 memory changes on a task.')
    if about.strip(): raise ValueError('Use changes alone for history, or about alone for a person.')
    rows = changes(store, tid=tid, limit=count)
    if not rows: return 'No memory changes visible to this task in the last 30 days.'
    return '\n'.join(['LEARNED.md / What changed (last 30 days, newest updates first, limited to this task’s profile).',
                      'Only current memories show text. Other entries show their status only.',
                      *[f"{i}. {r['at']} | {r['says']}" + (f" | {r['text']}" if r['text'] else '')
                        for i, r in enumerate(rows, 1)]])


def week(store, now: datetime = None) -> list:
    "The lines that went into use in the last seven days and are in use still - what he said, and what his acts bore out."
    since = ((now or datetime.now()) - timedelta(days=7)).strftime('%Y-%m-%d')
    return [r for r in in_use(store) if str(r['UpdatedAt'] if r['Kind'] == INFERRED else r['At']) >= since]


# ── LEARNED.md, the stores' face ─────────────────────────────────────────────────────────────────────────────────────────────────────
HEAD = ('# What Taskuary knows about you\n\n_(written from your memory - what you said, the facts, and what your own actions bore out of what was learned. '
        'Change a line on the Memory page; this page follows it)_\n')
READ_ONLY = 'LEARNED.md is written from your memory - change a line on the Memory page (Settings, About you, Memory) and this page follows it.'


def render(store) -> str:
    "LEARNED.md, written from the stores: every line in use, under whose word it is. Never raises - the rows are the record."
    try:
        text = HEAD + '\n' + (whole(store, 'render', cap=10 ** 9) or '_(nothing kept yet)_') + '\n'
        if (store.get_doc(DOC) or '') != text: store.save_doc(DOC, text, 'memory')
        return text
    except Exception as e:
        logger.warning(f'LEARNED.md not written from the memory: {e}'); return ''


# ── LEARNED.md, read into the stores once ────────────────────────────────────────────────────────────────────────────────────────────
_TAG = re.compile(r'^\s*[-*] (?P<text>.*?)\s*\[s:(?P<s>\d+) \| ev: (?P<ev>[^|\]]*)\| seen: (?P<seen>[^|\]]*?)(?: \| k: (?P<k>[^|\]]*?))?\s*\]\s*$')
_ABOUT = re.compile(r'\s*\(about: (?P<a>[^()]+)\)\s*$')


# THE PRESSES WHOSE OWN WORDS SAY "FROM NOW ON" - Ignore this sender / From now on, No more ideas like this: his standing order, in use at once.
# Every other press acts once and is one episode (the owner, 2026-11-24: "one press is one press")
FOR_GOOD = ('not_ours', 'idea_dismiss_kind')


def _scope(text: str) -> tuple:
    "(text without its `(about: ...)`, scope, key) - the marker LEARNED.md's verdict lines were written with."
    m = _ABOUT.search(text)
    if not m: return text, 'global', ''
    a, bare = m.group('a').strip(), text[:m.start()].rstrip()
    for pre, sc in (('anyone at ', 'sender_domain'), ('the topic "', 'subject'), ('mail arriving on "', 'source')):
        if a.startswith(pre): return bare, sc, a[len(pre):].rstrip('"')
    return (bare, 'sender', a.lower()) if '@' in a else (text, 'global', '')


def _history_ev(hist) -> dict:
    "{key: the ids of every episode LEARNED.md's history holds behind that line} - each press, each time it was seen, less what an Undo took back."
    out = {}
    for h in hist:
        ev, have = [e.strip() for e in str(h['Ev'] or '').split(',') if e.strip()], out.setdefault(h['Key'], [])
        if h['Action'] in ('unsaid', 'withdrawn'): have[:] = [e for e in have if e not in ev]
        elif h['Action'] != 'replaced': have += [e for e in ev if e not in have]
    return out


def _waiting(head: str) -> bool: return any(w in head for w in ('watching', 'proposed'))     # the two sections no reader read before r10


def _old_lines(store, doc: str):
    """LEARNED.md's lines as the stores take them: {kind, text, subject, people, scope, key, ev, confirmed, source}. A learned line that
    stood in one of its sections was IN USE before r10 and stays in use; one in Watching or Proposed was read by nobody and waits as
    before, now for his acts to bear it out. A line he marked Wrong or Forgot is not one."""
    from .store import render_doc
    fill = lambda t: re.sub(r'\{\{[^}]*\}\}', 'you', render_doc(t, store.owner())).strip()      # {{owner_first}} as the page reads it
    has = lambda t: bool(store._one('SELECT name FROM sqlite_master WHERE type=? AND name=?', ('table', t)))
    hist = store._rows("SELECT Key, Text, Action, Actor, Ev FROM learned_history ORDER BY Id") if has('learned_history') else []
    taught = {str(h['Text'] or '').strip(): h for h in hist if h['Action'] == 'said' and str(h['Actor'] or '').startswith('verdict:')}
    evs = _history_ev(hist)                     # ...every press behind a verdict's line, not only its last: it was read in at N=1
    yes = {h['Key'] for h in hist if h['Actor'] == 'owner' and h['Action'] in ('promoted', 'kept')}
    down = {r['Key']: r for r in store._rows("SELECT Key, Status, OwnerText FROM learned_line")} if has('learned_line') else {}
    head = ''
    for raw in doc.splitlines():
        t = raw.strip()
        if t.startswith('## '): head = t[3:].lower(); continue
        if not t.startswith(('- ', '* ')) or 'verdict' in head or any(w in head for w in ('voice', 'style')): continue
        if (m := _TAG.match(raw)):
            k = (m.group('k') or '').strip() or _key(m.group('text'))
            row = down.get(k) or {}
            if row.get('Status') in ('wrong', 'forgotten', 'closed', 'retired'): continue
            text, sc, sk = _scope(fill(row.get('OwnerText') or m.group('text').strip()))
            yield dict(kind=INFERRED, text=text, subject=k, people=names(text) | ({sk} if sc == 'sender' else set()), scope=sc, key=sk,
                       ev=[e.strip() for e in m.group('ev').split(',') if e.strip()], source='migrate',
                       confirmed=not _waiting(head) or bool(row.get('OwnerText')) or k in yes)
            continue
        text, sc, sk = _scope(fill(t[2:].strip()))
        if not text: continue
        v = taught.get(t)
        ppl, subj = names(text) | ({sk} if sc == 'sender' else set()), _key(text) + (f' · {sk}' if sk else '')
        if v: yield dict(kind=INFERRED, text=text, subject=subj, people=ppl, scope=sc, key=sk, ev=evs.get(v['Key']) or [],
                         confirmed=not _waiting(head) or v['Actor'].split(':', 1)[1] in FOR_GOOD, source=v['Actor'])
        else: yield dict(kind=SAID, text=text, subject=subj, people=ppl, scope=sc, key=sk, ev=[], confirmed=False, source='owner')


def migrate(store) -> int:
    """LEARNED.md read into the three stores, once, without loss (_old_lines): his own untagged lines are what he SAID; tagged lines - and
    the lines a verdict wrote in his document - are what was INFERRED, with their evidence, in use where they were in use before. The
    document as it stood is kept whole (BACKUP); LEARNED.md is then the stores' face. An older install's notes table is read in the same
    way. Idempotent. Returns the lines read in (or, on an install r10's first cut read in, put back in use). Never raises."""
    if store.get_setting(MIGRATED): n = in_use_again(store); one_press(store); his_presses(store); old_promises(store); return n
    try:
        doc, n = store.get_doc(DOC) or '', 0
        for l in _old_lines(store, doc):
            _add(store, l['kind'], l['text'], l['subject'], l['people'], l['scope'], l['key'], l['ev'], l['confirmed'], l['source']); n += 1
        if store._one('SELECT name FROM sqlite_master WHERE type=? AND name=?', ('table', 'memory')):   # ...the notes table of before 2026-10-27
            for r in store._rows("SELECT * FROM memory WHERE IFNULL(Active,1)=1 AND IFNULL(Note,'')<>''"):
                text, sc, sk = ' '.join(str(r['Note']).split()), r.get('Scope') or 'global', str(r.get('ScopeKey') or '')
                _add(store, INFERRED if r.get('Source') == 'verdict' else SAID, text, _key(text) + (f' · {sk}' if sk else ''),
                     names(text) | ({sk.lower()} if sc == 'sender' else set()), sc, sk, confirmed=True, source='migrate'); n += 1
            store._exec('DROP TABLE IF EXISTS memory')
        if doc.strip(): store.save_doc(BACKUP, doc, 'migrate')
        store.set_setting(MIGRATED, _now(), 'migrate')
        in_use_again(store)                     # ...and what his acts already bear out goes into use, within the caps
        one_press(store); his_presses(store); old_promises(store)
        if n: logger.info(f'memory: {n} line(s) of LEARNED.md read into the three stores - the document as it was is kept as {BACKUP}')
        return n
    except Exception as e:
        logger.warning(f'LEARNED.md not read into the memory yet: {e}'); return 0


def in_use_again(store) -> int:
    """r10's first cut read LEARNED.md in and left the learned lines that were in use waiting on a Keep he was never going to press (the
    owner, 2026-11-23). Once, on an install it migrated: each line that stood in a section of the document as it was (BACKUP) is in use
    again, and every line his acts already bear out (AUTO_AT) goes into use. Returns the lines put back. Never raises."""
    if store.get_setting(IN_USE_FIX): return 0
    try:
        was = {subject_of(l['subject']) for l in _old_lines(store, store.get_doc(BACKUP) or '') if l['kind'] == INFERRED and l['confirmed']}
        back = [r['Id'] for r in rows(store, INFERRED) if not r['Confirmed'] and (subject_of(r['Subject']) in was or r['N'] >= AUTO_AT)]
        for rid in back: store._exec('UPDATE memory_line SET Confirmed=1 WHERE Id=?', (rid,))
        store.set_setting(IN_USE_FIX, _now(), 'migrate')
        _trim(store); render(store)
        if back: logger.info(f'memory: {len(back)} learned line(s) in use again, as they were before r10')
        return len(back)
    except Exception as e:
        logger.warning(f'the lines in use before r10 not put back yet: {e}'); return 0


def old_promises(store) -> int:
    """A PROMISE IS OWED ON ITS TASK, NEVER A MEMORY (owed.py; the owner, 2026-12-22: "no todo's in memory"). Nine carried over from before that,
    "You told them you'd come over on Friday", rode into every task's brief for six weeks. Taken down; one he kept himself stays."""
    try:
        ids = [r['Id'] for r in rows(store, INFERRED) if r['Source'] == 'migrate' and str(r['Subject']).startswith('promise sv') and r['Confirmed'] != OWNER_KEPT]
        for i in ids: store._exec("UPDATE memory_line SET Status='dropped', UpdatedAt=? WHERE Id=?", (_now(), i))
        if ids: render(store); logger.info(f'memory: {len(ids)} old promise(s) taken out of it')
        return len(ids)
    except Exception as e: logger.warning(f'the old promises were not taken out of memory yet: {e}'); return 0
def one_press(store) -> int:
    """ONE PRESS IS ONE PRESS (the owner, 2026-11-24): a single Make it a task or Not a task put the line it taught in use at once, read like
    his word. Once: every learned line a one-off press wrote (any but FOR_GOOD's) that fewer than AUTO_AT episodes bear out goes back to
    being seen, and is in use again when his acts bear it out (infer). Returns the lines set back. Never raises."""
    if store.get_setting(ONE_PRESS_FIX): return 0
    try:
        back = [r['Id'] for r in rows(store, INFERRED) if r['Confirmed'] and str(r.get('Source') or '').startswith('verdict:')
                and r['Confirmed'] != OWNER_KEPT and r['Source'].split(':', 1)[1] not in FOR_GOOD and r['N'] < AUTO_AT]
        for rid in back: store._exec('UPDATE memory_line SET Confirmed=0 WHERE Id=?', (rid,))
        store.set_setting(ONE_PRESS_FIX, _now(), 'migrate')
        if back: _trim(store); render(store); logger.info(f'memory: {len(back)} line(s) one press had put in use wait for {AUTO_AT} episodes')
        return len(back)
    except Exception as e:
        logger.warning(f'the lines one press put in use were not set back yet: {e}'); return 0


# ── what his presses made, put back ──────────────────────────────────────────────────────────────────────────────────────────────────
NOT_MINE = ('verdict:not_ours', 'verdict:not_a_task')        # the presses the audit trail keeps with what each was keyed on


def _gone_by_itself(store) -> list:
    """The verdict lines LEARNED.md's history shows the app took down by itself before r10 - a reflection's delete, close or expiry the
    last thing that happened to them, never his Wrong, Forget or Undo: [{text, scope, key, source, ev}]."""
    if not store._one('SELECT name FROM sqlite_master WHERE type=? AND name=?', ('table', 'learned_history')): return []
    hist = store._rows('SELECT Key, Text, Action, Actor, Ev FROM learned_history ORDER BY Id')
    evs, said, last = _history_ev(hist), {}, {}
    for h in hist:
        last[h['Key']] = h
        if h['Action'] == 'said' and str(h['Actor'] or '').startswith('verdict:'): said[h['Key']] = h
    out = []
    for k, h in said.items():
        if not (last[k]['Action'] in ('deleted', 'faded', 'expired') or (last[k]['Action'] == 'closed' and last[k]['Actor'] != 'owner')): continue
        text, sc, sk = _scope(str(h['Text'] or '').strip().lstrip('-* ').strip())
        if text: out.append(dict(text=text, scope=sc, key=sk, source=h['Actor'], ev=evs.get(k) or []))
    return out


def _audit_presses(store) -> dict:
    "{(scope, key): [evidence id]} - his Not ours / Not a task presses as the audit trail holds them, by what each was keyed on."
    out = {}
    for a in store._rows("SELECT EntityType, EntityId, Detail FROM audit WHERE (EntityType='memory' AND Action='create') "
                         "OR (EntityType='message' AND Action='not_mine') ORDER BY Id"):
        try: d = json.loads(a['Detail'] or '{}')
        except ValueError: continue
        if isinstance(d, dict) and d.get('scope') and d.get('key'):
            out.setdefault((d['scope'], subject_of(d['key'])), []).append(('mem' if a['EntityType'] == 'memory' else 'msg') + str(a['EntityId']))
    return out


def his_presses(store) -> int:
    """WHAT HIS PRESSES MADE STANDS AGAIN (the owner, 2026-11-25: "memory is something that I do or say"; 2026-11-26: a topic he had marked
    not his a dozen times came back as work to watch). Once, from the store's own records and no model: a line a verdict of his made that
    a cap or a reflection dropped is live again; one the old LEARNED.md lost to a reflection is written back; the lines his presses on one
    topic were split into are one; and each counts every press on record - its own evidence, the history's, the audit trail's - in use at
    AUTO_AT. Never over his Wrong, Forget, No longer true or Undo, never over what he said on that subject. Returns the lines put right."""
    if store.get_setting(PRESS_FIX): return 0
    try:
        every = lambda: [_row(r) for r in store._rows('SELECT * FROM memory_line ORDER BY Id')]
        said = {subject_of(r['Subject']) for r in rows(store, SAID)}
        gone, aud, n = _gone_by_itself(store), _audit_presses(store), 0
        for h in gone:
            subj = _key(h['text']) + (f" · {h['key']}" if h['key'] else '')
            if len(h['text'].split()) > MAX_WORDS or any(not _apart(r, h['scope'], h['key']) and
                    (_same(r['Text'], h['text']) or subject_of(r['Subject']) == subject_of(subj)) for r in every()): continue
            rid = _add(store, INFERRED, h['text'], subj, names(h['text']) | ({h['key']} if h['scope'] == 'sender' else set()), h['scope'], h['key'],
                       h['ev'], False, h['source'])
            _down(store, rid, 'dropped')            # ...as the app left it: the pass below is the one road back
        groups = {}
        for r in every():
            if not pressed(r): continue
            topic = r['Scope'] == 'subject' and r['ScopeKey']
            groups.setdefault((r['Source'], subject_of(r['ScopeKey'])) if topic else (_sender(r['Scope'], r['ScopeKey'], r['people']), subject_of(r['Subject'])), []).append(r)
        for rs in groups.values():
            if any(r['Status'] == 'wrong' for r in rs) or any(subject_of(r['Subject']) in said for r in rs): continue
            up = [r for r in rs if r['Status'] in (LIVE, 'dropped')]
            if not up: continue
            keep = next((r for r in reversed(up) if r['Status'] == LIVE), up[-1])
            ev = [e for r in up for e in r['ev']] + [e for h in gone if not _apart(keep, h['scope'], h['key'])
                                                    and any(_same(r['Text'], h['text']) for r in up) for e in h['ev']]
            if keep['Source'] in NOT_MINE and keep['Scope'] != 'global': ev += aud.get((keep['Scope'], subject_of(keep['ScopeKey'])), [])
            ev = list(dict.fromkeys(ev))
            cnt = max(keep['N'], len(ev))
            if keep['Status'] == LIVE and cnt == keep['N'] and len(up) == 1: continue
            store._exec('UPDATE memory_line SET Ev=?, N=?, Confirmed=?, Status=?, UpdatedAt=? WHERE Id=? AND Status=?',
                        (','.join(ev), cnt, int(keep['Confirmed'] or cnt >= AUTO_AT), LIVE, _now(), keep['Id'], keep['Status']))
            for r in up:
                if r['Id'] != keep['Id'] and r['Status'] == LIVE: _down(store, r['Id'], 'replaced', keep['Id'])
            n += 1
        store.set_setting(PRESS_FIX, _now(), 'migrate')
        if n: render(store); logger.info(f'memory: {n} line(s) his own presses made stand again, each press counted')
        return n
    except Exception as e:
        logger.warning(f'the lines his presses made were not put back yet: {e}'); return 0
