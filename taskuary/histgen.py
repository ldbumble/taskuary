"""Generate operator guidance from the mailbox's OWN history - the three months of mail
that predate Taskuary. learn.py distills verdicts the funnel has witnessed; this bootstraps
from what it never saw: the Docs section's "Generate from history" button reads the Graph
mailbox (sent + inbox, paged), pairs what the owner ANSWERED against what they let sit,
and writes the distilled guidance into a marked block of the doc - regenerate any time,
lines outside the markers are never touched. No Graph mailbox connected? It falls back to
whatever Taskuary has ingested (context replies, approved drafts, message outcomes).
The Shared voice vocabulary page has the same button: history -> the names, systems and acronyms a
speech recogniser gets wrong, merged into the one list every voice connector reads (voice.py).
"""
import re, threading, time, weakref
from contextvars import ContextVar
from collections import Counter
from datetime import datetime, timedelta
from loguru import logger
from . import shipped

HIST_START, HIST_END = '<!-- fromhistory:start -->', '<!-- fromhistory:end -->'
DAYS = 90

# Live progress + receipts for Settings → Docs: the button polls this while a generation runs,
# and afterwards `evidence` shows exactly what was read and what each line contributed -
# the distillation is inspectable, not a vibe. One generation at a time (module-level).
STATUS = {'state': 'idle', 'what': '', 'doc': '', 'evidence': []}

def _status(state, what='', doc=None, evidence=None):
    STATUS.update({'state': state, 'what': what})
    if doc is not None: STATUS['doc'] = doc
    if evidence is not None: STATUS['evidence'] = evidence
SENT_CAP, INBOX_CAP = 300, 500            # per mailbox; enough signal, bounded Graph bill
# IMAP costs one round trip PER MESSAGE (Graph pages 50 at a time), so the same 300 would be a
# minute of silence. STYLE_SAMPLES caps what reaches the model at 60 regardless, so a smaller
# read loses nothing worth having.
IMAP_SENT_CAP = 120
STYLE_SAMPLES, TRIAGE_LINES = 60, 240
TOPIC_MIN = 3            # a subject seen this often is routine work, not a one-off
GUIDE_TOKENS = 1400

# THE OWNER'S OWN DOCUMENT (the owner, 2026-10-16: "it's written in 3rd party like it appears they are x"): "I open with..."
STYLE_SYSTEM = shipped.prompt('histgen-style')

TRIAGE_SYSTEM = shipped.prompt('histgen-triage')

# where quoted history starts inside a sent body - everything below is the OTHER side's text
_QUOTED = re.compile(r'^\s*(from:\s.*@|-{3,}\s*original message|on .{5,120} wrote:|_{10,})', re.I)


def cut_quoted(text: str) -> str:
    out = []
    for l in (text or '').splitlines():
        if _QUOTED.match(l): break
        out.append(l)
    return '\n'.join(out).strip()


def style_sample(text: str, limit: int = 800) -> str:
    """Keep both the opening and the tail: tone lives at the front, signatures live at the end."""
    text = cut_quoted(text)
    if len(text) <= limit: return text
    tail = min(350, limit // 2)
    return text[:limit - tail].rstrip() + '\n[... middle omitted ...]\n' + text[-tail:].lstrip()


MAIL_TYPES = ('outlook', 'gmail', 'imap')


def mailboxes(store) -> list:
    """Every mailbox connected and switched on, [{address, type}], one per address: an Outlook card's mailboxes and each Gmail and
    IMAP card's own. Setup lists them on its mailbox step, and the job is read out of all of them."""
    cards = {c['ConnectorId']: c for c in store.list_connectors() if c.get('Active') and c.get('Type') in MAIL_TYPES}
    out = {}
    for s in store.list_sources():
        c = cards.get(s.get('ConnectorId'))
        if s.get('Channel') == 'email' and c and (s.get('Address') or '').strip():
            out.setdefault(s['Address'].strip().lower(), {'address': s['Address'].strip(), 'type': c['Type']})
    return list(out.values())


def _page(tok, url, params, cap):
    import requests
    out = []
    while url and len(out) < cap:
        r = requests.get(url, headers={'Authorization': f'Bearer {tok}'}, params=params, timeout=30)
        r.raise_for_status()
        j = r.json()
        out += j.get('value') or []
        url, params = j.get('@odata.nextLink'), None      # nextLink carries the query itself
    return out[:cap]


class NoSentExamples(RuntimeError):
    pass


_history_error = ContextVar('history_error', default=False)


def _graph_mail(store, days, sent_cap=SENT_CAP, inbox_cap=INBOX_CAP):
    """(sent, inbox, mailboxes) across every active Graph mailbox; empty when Outlook is not
    connected. Filter and orderby ride the SAME property - Graph rejects a mixed pair."""
    from .channels import graph_creds, graph_token, GRAPH
    cards = [c for c in store.connectors_by_type('outlook', with_secret=True) if c.get('Active')]
    if not cards: return [], [], 0
    since = (datetime.utcnow() - timedelta(days=days)).strftime('%Y-%m-%dT%H:%M:%SZ')
    sent, inbox, n = [], [], 0
    toks = {}                    # one token per card: a second Microsoft account reads its own mailboxes with its own sign-in
    for s in store.list_sources():
        c = next((x for x in cards if x['ConnectorId'] == s.get('ConnectorId')), None)
        if s['Channel'] != 'email' or not c: continue
        if c['ConnectorId'] not in toks:
            try: cfg, sec, _ = graph_creds(store, c); toks[c['ConnectorId']] = graph_token(cfg, sec)
            except Exception as e:
                _history_error.set(True)
                logger.warning(f"history read failed for {c.get('Name') or 'an Outlook card'}: {e}"); toks[c['ConnectorId']] = None
        tok = toks[c['ConnectorId']]
        if not tok: continue
        upn, n = s['Address'], n + 1
        _status('running', f'reading {upn} — {len(sent)} sent / {len(inbox)} inbound so far…')
        common = {'$top': 50, '$orderby': 'receivedDateTime desc',
                  '$filter': f'receivedDateTime gt {since}'}
        try:
            # each message knows its mailbox: with mailboxes at more than one organisation the job is read per organisation (gen_job)
            sent_params = {'$top': min(50, sent_cap), '$orderby': 'sentDateTime desc', '$filter': f'sentDateTime gt {since}',
                           '$select': 'id,subject,toRecipients,sentDateTime,conversationId,body'}
            sent += [{**m, 'mailbox': upn, 'receivedDateTime': m.get('sentDateTime') or m.get('receivedDateTime')}
                     for m in _page(tok, f'{GRAPH}/users/{upn}/mailFolders/sentitems/messages', sent_params, sent_cap)]
            inbox += [{**m, 'mailbox': upn} for m in _page(tok, f'{GRAPH}/users/{upn}/mailFolders/inbox/messages',
                      {**common, '$select': 'id,subject,from,receivedDateTime,conversationId'}, inbox_cap)]
        except Exception as e:
            _history_error.set(True)
            logger.warning(f'history read failed for {upn}: {e}')
    return sent, inbox, n


SENT_READ = {}                  # {n, of}: how far the Sent folder's read is, while one runs - setup's page counts it


def _imap_sent(store, days, cap=IMAP_SENT_CAP):
    """The same history, for a mailbox connected over IMAP. Graph is not the only way mail gets
    here, but every history reader assumed it was - so "Generate my reply style" on a working
    IMAP card said "connect the Outlook card", which is advice the owner cannot act on."""
    from . import imapmail
    _status('running', 'reading your Sent folder over IMAP...')
    def at(state, what, n=0, of=0): SENT_READ.update(n=n, of=of); _status(state, what)
    try: rows = imapmail.sent_history(store, days, cap=cap, progress=at)
    except Exception as e:
        _history_error.set(True)
        logger.warning(f'history: no IMAP sent mail read - {e}')
        return []
    finally: SENT_READ.clear()
    # shaped like a Graph message so one reader serves both
    return [{'subject': m.get('subject'), 'receivedDateTime': (m.get('sent_at') or '').replace(' ', 'T'),
             'conversationId': m.get('conversation_id'), 'mailbox': m.get('from_email') or '',
             'toRecipients': [{'emailAddress': {'address': a}} for a in m.get('to') or []],
             'body': {'contentType': 'text', 'content': m.get('body') or ''}} for m in rows]


# ONE READ OF THE SENT FOLDER FOR ALL OF SETUP'S PAGE (the owner, 2026-12-31: "the about you page took 3 minutes"): who he is, his signature, his job, how he
# writes and what he works on each fetched the same mail from the server again, side by side. A read that failed or came back empty is never held.
_SENT, _SENT_LOCK, SENT_HOLD = weakref.WeakKeyDictionary(), threading.Lock(), 300


def sent_mail(store, days):
    """What _read_sent says, read once for everyone who asks within SENT_HOLD seconds."""
    with _SENT_LOCK: held = _SENT.setdefault(store, {'lock': threading.Lock()})
    key = (days, tuple(sorted(str(b.get('address') or '') for b in mailboxes(store))))
    with held['lock']:
        if held.get('key') != key or time.monotonic() - held['at'] > SENT_HOLD:
            before = _history_error.get(); _history_error.set(False)
            got = _read_sent(store, days); bad = _history_error.get(); _history_error.set(before or bad)
            if bad or not got[0]: held.pop('key', None); return got
            held.update(key=key, at=time.monotonic(), got=got)
        sent, inbox, n, how = held['got']
        return list(sent), list(inbox), n, how


def newest_sent(store, n: int = 12) -> list:
    """The last `n` mails each mailbox sent, oldest first, read at once: who he is and how he signs stands in them (the owner, 2026-12-31: "your signature should
    take 2 seconds just look at one or 2 emails"). [] where nothing answered - the whole read says why."""
    before = _history_error.get()
    try: return sorted(_graph_mail(store, DAYS, n, 0)[0] + _imap_sent(store, DAYS, n), key=lambda m: str(m.get('receivedDateTime') or ''))
    except Exception as e: logger.info(f'history: the newest sent mail was not read ahead - {e}'); return []
    finally: _history_error.set(before)


def _read_sent(store, days):
    """(sent, inbox, mailboxes, where they came from) across EVERY mailbox: Graph's, which also pairs the inbox, and each Gmail and
    IMAP card's Sent folder. An Outlook card used to end the read there, so a second mailbox on IMAP never reached the job (the
    owner, 2026-10-20: JOB.md is written from every connected mailbox, not only the first)."""
    sent, inbox, n = _graph_mail(store, days)
    rows = _imap_sent(store, days) if not (sent or inbox) or any(
        c.get('Active') and c.get('Type') in ('imap', 'gmail') for c in store.list_connectors()) else []
    how = ' and '.join(x for x, on in (('Graph', sent or inbox), ('IMAP', rows)) if on) or ('Graph' if n else 'IMAP')
    # ...what each mailbox gave back, always: Microsoft answered with nothing at all for a mailbox full of mail, and nothing here said which
    # one was asked (a new machine, 2026-12-30)
    logger.info(f"history: {len(sent + rows)} sent and {len(inbox)} received in {days} days over {how}, from {', '.join(b['address'][:1] + '***@' + b['address'].rpartition('@')[2] for b in mailboxes(store)) or 'no mailbox'}")
    return sent + rows, inbox, n + len({m.get('mailbox') or '?' for m in rows}), how


def _db_window(store, days):
    since = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d %H:%M:%S')
    return store.scan_messages(since=since)


def gen_style(store, llm, days):
    """Sent mail -> how the owner writes. Graph sentitems first; Taskuary's own record
    (your context replies + drafts you approved) fills in or stands alone."""
    picked, src, ev = _sent_samples(store, days)
    _status('running', f'distilling {len(picked)} replies into the style guide…')
    body = llm(STYLE_SYSTEM, 'SENT MAIL:\n\n' + '\n\n'.join(picked), max_tokens=GUIDE_TOKENS)
    return body, src, ev


def _sent_samples(store, days):
    """(the sent mails the model reads, what was read, the evidence lines) - every mailbox's sent folder, spread across the window,
    or Taskuary's own record of the owner's replies; raises when there is nothing the owner wrote."""
    from .channels import _body
    token = _history_error.set(False)
    try:
        sent, _inbox, n, how = sent_mail(store, days)
        read_error = _history_error.get()
    finally:
        _history_error.reset(token)
    samples = []
    for m in sent:
        t = cut_quoted(_body(m))
        if len(t) >= 30: samples.append(f"--- sent {str(m.get('receivedDateTime') or '')[:10]} · \"{(m.get('subject') or '')[:60]}\"\n{style_sample(t)}")
    src = f'{len(samples)} sent mails from the last {days} days across {n} mailbox(es), read over {how}'
    if not samples:
        msgs = [m for m in _db_window(store, days) if m.get('Status') == 'context']
        finals = [r for r in store.list_reviews() if r.get('FinalText') and r['Status'] in ('approved', 'edited')]
        samples = [f"--- your reply · \"{(m.get('Subject') or '')[:60]}\"\n{style_sample(str(m.get('BodyText') or ''))}" for m in msgs]
        samples += [f'--- approved draft\n{style_sample(str(r["FinalText"]))}' for r in finals]
        src = f'no mailbox history to read - used {len(samples)} replies Taskuary itself has seen'
    if not samples:
        if read_error:
            raise RuntimeError('Could not read sent mail. Check mailbox access on Connections and try again.')
        # ...a mailbox IS connected: the account that was read is the one thing to check, so it is named - never "connect a mailbox"
        if (boxes := [b['address'] for b in mailboxes(store)]):
            what = f'none of the {len(sent)} sent emails had enough of your own words' if sent else 'no sent mail came back'
            raise NoSentExamples(f"Taskuary read {' and '.join(boxes)} for the last {days} days and {what}. If that is not the account you send from, "
                                 'sign in with the right one on Connections, then try again.')
        raise NoSentExamples('no sent mail to learn from - connect a mailbox (Outlook, Gmail or IMAP) and let one sync '
                           'run, or approve a few drafts first')
    step = max(1, len(samples) // STYLE_SAMPLES)          # spread across the window, not just last week
    picked = samples[::step][:STYLE_SAMPLES]
    # receipts: which replies the model actually saw - each one is a vote on greeting,
    # tone, length and phrasing; a habit only becomes a rule when several agree
    ev = [f'read {len(picked)} of your replies (every ~{step}th across the window, quoted threads cut). '
          'Each is one vote on greeting, tone, length and phrasing - the guide keeps only habits '
          'several replies agree on:']
    ev += ['  ' + s.splitlines()[0].lstrip('- ') for s in picked[:40]]
    if len(picked) > 40: ev.append(f'  … and {len(picked) - 40} more')
    return picked, src, ev


SOUL_SAMPLES = 40
SOUL_SYSTEM = shipped.prompt('histgen-soul')


def gen_soul(store, llm, days):
    """Sent mail and the setup answers -> who the owner is at work, SOUL.md's learned block. The systems block setup writes into
    SOUL.md stays the owner's; this sits beside it."""
    picked, src, ev = _sent_samples(store, days)          # nothing they wrote is nothing to say: a draft off the answers alone is a guess
    from .firstrun import _saved, guess, learned_job
    his, job = _saved(store).get('systems'), learned_job(store)
    systems = [str(x) for x in (guess(store).get('systems') or [] if his is None else his) if str(x).strip()]
    _status('running', f'reading {len(picked)} of your replies for how you like to work…')
    user = owner_block(store) + (f"SYSTEMS THEY WORK IN ({'their answer' if his else 'read from their mail'}): {', '.join(systems)}\n\n" if systems else '')
    user += (f'JOB.md (their job, already written):\n{job[:3000]}\n\n' if job else '') + 'SENT MAIL:\n\n' + '\n\n'.join(picked[:SOUL_SAMPLES])
    return llm(SOUL_SYSTEM, user, max_tokens=GUIDE_TOKENS), f'{src}, and your setup answers', ev


def gen_triage(store, llm, days):
    """Inbox paired with sentitems by conversation: ANSWERED is the ground truth for what
    matters. Falls back to Taskuary's own outcomes (task/replied vs filed/ignored/skipped)."""
    lines, doms = [], {}
    sent, inbox, n, how = sent_mail(store, days)
    if inbox:
        answered = {m.get('conversationId') for m in sent if m.get('conversationId')}
        rows = [((((m.get('from') or {}).get('emailAddress') or {}).get('address') or '?').lower(),
                 str(m.get('receivedDateTime') or '')[:10], (m.get('subject') or '')[:70],
                 m.get('conversationId') in answered) for m in inbox]
        src = f'{len(rows)} inbound + {len(sent)} sent from the last {days} days across {n} mailbox(es), read over {how}'
    else:
        msgs = _db_window(store, days)
        # what the owner actually WROTE BACK beats "a task was made": the sent mail names the
        # threads they answered, and answering is the ground truth this document is about
        answered = {m.get('conversationId') for m in sent if m.get('conversationId')}
        rows = [((m.get('FromEmail') or '?').lower(), str(m.get('SentAt') or '')[:10], (m.get('Subject') or '')[:70],
                 (m.get('ConversationId') in answered) if answered
                 else (m['Status'] == 'routed' and bool(m.get('TaskId'))))
                for m in msgs if m.get('Status') != 'context']
        src = (f'{len(rows)} messages Taskuary has ingested'
               + (f', answered checked against {len(sent)} sent mails read over {how}' if answered
                  else ' - no mailbox sent history, so "answered" is whether a task was made'))
    if not rows:
        raise RuntimeError('no inbound history to learn from - connect a mailbox (Outlook, Gmail or IMAP) and let a '
                           'few syncs run first')
    from .routing import subject_topic
    tops = {}
    for addr, _, subj, ans in rows:
        d = doms.setdefault(addr.rsplit('@', 1)[-1], [0, 0])
        d[0] += 1; d[1] += 1 if ans else 0
        # by TOPIC as well as by sender: seventeen refund mails with a different resident in
        # every subject arrive as seventeen unrelated no-reply lines, and the prompt forbids a
        # rule from a single conversation - so the one pattern staring out of the mailbox was
        # the one thing the model was not allowed to say. Grouped, it is a counted fact.
        t = subject_topic(subj)
        if t:
            x = tops.setdefault(t, [0, 0])
            x[0] += 1; x[1] += 1 if ans else 0
    roll = [f'  {d}: {a}/{t} answered' for d, (t, a) in sorted(doms.items(), key=lambda x: -x[1][0])[:25]]
    # never-answered first, then by volume: the top of this list is the guidance
    troll = [f'  "{k}": {tot} mails, {a} answered' + ('  <- never answered' if not a else '')
             for k, (tot, a) in sorted(tops.items(), key=lambda x: (bool(x[1][1]), -x[1][0]))
             if tot >= TOPIC_MIN][:20]
    yes = [r for r in rows if r[3]][:TRIAGE_LINES // 2]
    no = [r for r in rows if not r[3]]
    no = no[::max(1, len(no) // (TRIAGE_LINES - len(yes)))][:TRIAGE_LINES - len(yes)]
    fmt = lambda r: f"  {r[1]} | {r[0]} | {'ANSWERED' if r[3] else 'no reply'} | {r[2]}"
    # receipts: the exact table the model judged - ANSWERED lines vote for "this kind of
    # mail matters", no-reply lines vote against, the roll-up weighs whole domains
    ev = [f'paired {len(rows)} inbound mails with your sent folder: a thread you replied on is '
          'ANSWERED (a vote for "this matters"), the rest vote against. The roll-ups weigh whole '
          f'domains and whole topics (any subject seen {TOPIC_MIN}+ times):']
    ev += roll[:15]
    if troll:
        ev.append('recurring topics, never-answered first - the clearest signal in the mailbox:')
        ev += troll[:15]
    ev.append(f'what the model judged ({len(yes)} answered + {len(no)} sampled no-reply lines):')
    ev += [fmt(r) for r in (yes + no)[:40]]
    if len(yes) + len(no) > 40: ev.append(f'  … and {len(yes) + len(no) - 40} more')
    _status('running', f'distilling {len(rows)} mails into triage guidance…')
    body = llm(TRIAGE_SYSTEM, 'DOMAIN ROLL-UP (total/answered):\n' + '\n'.join(roll)
               + ('\n\nTOPIC ROLL-UP (recurring subjects, never-answered first):\n'
                  + '\n'.join(troll) if troll else '')
               + '\n\nINBOUND MAIL:\n' + '\n'.join(fmt(r) for r in yes + no), max_tokens=GUIDE_TOKENS)
    return body, src, ev


JOB_PEOPLE, JOB_TOPICS, JOB_STARTED, JOB_ASKS = 30, 40, 40, 30
# THE OWNER'S OWN JOB DESCRIPTION (the owner, 2026-10-16: "it's written in 3rd party like it appears they are x, that's not a
# good job.md. it should say this is what i am responsible in 1st party")
JOB_SYSTEM = shipped.prompt('histgen-job')


def _addr(p): return ((p or {}).get('emailAddress') or {}).get('address') or ''


# ONE JOB PER ORGANISATION (the owner, 2026-10-20: "if the mailboxes point at different organisations/roles, JOB.md gets a section per
# organisation/role"): mailboxes at two organisations are two jobs, and one description over both blends them into neither
JOB_PART = ('\n- THIS IS ONE OF SEVERAL JOBS: the owner works for more than one organisation, and this mail is only what reaches their '
            'mailboxes at the one THE OWNER names. Write that job alone - never a responsibility, a person or a cadence of another one.')


def org_groups(store) -> list:
    """[(organisation, [addresses])] - the connected mailboxes by the organisation their address belongs to, the owner's own first and
    named as setup was told it; any other by its domain. One group is one job."""
    own = (store.owner().get('owner_email') or '').rsplit('@', 1)[-1].lower()
    company, by = (store.get_setting('owner_company') or '').strip(), {}
    for b in mailboxes(store): by.setdefault(b['address'].rsplit('@', 1)[-1].lower(), []).append(b['address'])
    return [(company if d == own and company else d, boxes) for d, boxes in sorted(by.items(), key=lambda x: (x[0] != own, x[0]))]


# ...AND ONE ORGANISATION CAN BE MORE THAN ONE ROLE (the owner, 2026-10-20: "an organisation CAN have multiple roles"): a personal
# mailbox beside a shared payroll@ one, or mail that plainly carries two jobs, is a sub-section per role under the organisation. The
# roles are read off each mailbox's own evidence - its address, the signature it sends, what it is asked - and one role is the answer
# whenever that evidence does not clearly show two.
ROLE_SYSTEM = shipped.prompt('histgen-roles')
ROLE_WANT = {'name': 'roles', 'schema': {'type': 'object', 'additionalProperties': False, 'required': ['roles'], 'properties': {'roles': {
    'type': 'array', 'items': {'type': 'object', 'additionalProperties': False, 'required': ['role', 'mailboxes'],
                               'properties': {'role': {'type': 'string'}, 'mailboxes': {'type': 'array', 'items': {'type': 'string'}}}}}}}}
JOB_ROLE = ('\n- THIS IS ONE ROLE OF SEVERAL at this organisation: THE OWNER names the role, and the mail is what reaches them in it. Write '
            'that role\'s job alone - never the work of their other role there.')


def role_evidence(store, days, mail, boxes) -> str:
    """Per mailbox: its address, the ends of what it sent (the signature), and what it is asked - what a role is read from."""
    from .channels import _body
    sent, inbox, _n, _how = mail
    db, out = _db_window(store, days), []
    for b in boxes:
        k = b.lower()
        ends = ['\n'.join(cut_quoted(_body(m)).strip().splitlines()[-5:])[-240:] for m in sent if (m.get('mailbox') or '').lower() == k][-5:]
        asks = [f"  \"{(m.get('subject') or '')[:70]}\"" for m in inbox if (m.get('mailbox') or '').lower() == k][-15:]
        asks += [f"  \"{(m.get('Subject') or '')[:70]}\": {' '.join(str(m.get('BodyText') or '').split())[:120]}"
                 for m in db if (m.get('SourceName') or '').lower() == k and m.get('Status') != 'context'][-15:]
        out.append(f'MAILBOX {b}\n  ends of mail it sent:\n' + ('\n---\n'.join(e for e in ends if e) or '  (none read)')
                   + '\n  what reaches it:\n' + ('\n'.join(asks) or '  (none read)'))
    return '\n\n'.join(out)


def org_roles(store, llm, days, mail, boxes) -> list:
    """[(role, [addresses])] when the evidence shows more than one role at this organisation, else [] - one role, one section.
    A model that cannot answer, or answers one role, leaves it as one: a split is never a guess."""
    from . import llm as llm_mod
    try:
        ans = llm_mod.ask_json(llm, ROLE_SYSTEM, role_evidence(store, days, mail, boxes), want=ROLE_WANT, max_tokens=600)
        roles = (ans.data or {}).get('roles') if isinstance(ans.data, dict) else None
    except Exception as e: logger.info(f'job: roles not read - {e}'); return []
    have = {b.lower(): b for b in boxes}
    out = [(str(r.get('role') or '').strip(), [have[a.lower()] for a in r.get('mailboxes') or [] if str(a).lower() in have])
           for r in roles or [] if isinstance(r, dict)]
    out = [(r, bs) for r, bs in out if r and bs]
    if len(out) < 2: return []
    left = [b for b in boxes if not any(b in bs for _r, bs in out)]
    if left: out[0] = (out[0][0], out[0][1] + left)          # a mailbox the answer forgot stays read, in the first role
    return out


def gen_job(store, llm, days):
    """Both directions of the mailbox -> what the job is (job_evidence), written as JOB.md's learned block - every mailbox read, and
    with mailboxes at more than one organisation, a section per organisation, each from its own mailboxes' mail; an organisation
    whose mail shows more than one role has a sub-section per role."""
    groups = org_groups(store)
    mail = sent_mail(store, days) if groups else None
    plan = [(org, boxes, org_roles(store, llm, days, mail, boxes)) for org, boxes in groups]
    if len(plan) < 2 and not (plan and plan[0][2]):
        user, src, ev = job_evidence(store, days, mail=mail)
        return llm(JOB_SYSTEM, user, max_tokens=GUIDE_TOKENS), src, ev
    many, parts, srcs, ev = len(plan) > 1, [], [], []
    def write(org, boxes, role=''):
        try: user, src, e = job_evidence(store, days, mail=mail, only=boxes, part=org, role=role)
        except RuntimeError as x: logger.info(f'job: no mail to read at {org} {role} yet - {x}'); return ''
        body = (llm(JOB_SYSTEM + (JOB_PART if many else '') + (JOB_ROLE if role else ''), user, max_tokens=GUIDE_TOKENS) or '').strip()
        if body: srcs.append(f"{org}{f' ({role})' if role else ''}: {src}"); ev.extend([f"at {org}{f' as {role}' if role else ''}:"] + e)
        return body
    for org, boxes, roles in plan:
        head = f"## At {org} ({', '.join(boxes)})"
        if roles:
            # the role's own headings one level down, so the role is the heading over them
            subs = [f'### {role}\n\n' + re.sub(r'^###(?=\s)', '####', body, flags=re.M) for role, rb in roles if (body := write(org, rb, role))]
            if subs: parts.append(head + '\n\n' + '\n\n'.join(subs))
        elif (body := write(org, boxes)): parts.append(f'{head}\n\n{body}')
    if not parts: raise RuntimeError('no mail history to learn the job from - connect a mailbox (Outlook, Gmail or IMAP) and let a '
                                     'few syncs run first')
    return '\n\n'.join(parts), '; '.join(srcs), ev


def job_evidence(store, days, mail=None, only=None, part='', role=''):
    """(the roll-ups as the model reads them, what was read, the evidence lines) - both directions of the mailbox. Who writes in (and whether they are answered), who the
    owner writes to, which subjects recur and on what rhythm, which threads the owner opens. STYLE reads the
    sent folder for the voice and TRIAGE pairs inbox with sent for what matters; this reads the same two for
    the shape of the work itself. Falls back to Taskuary's own record like the others.
    `only`: the mailboxes to read (one organisation's, `part`), out of `mail` read once for all of them."""
    from .routing import subject_topic
    sent, inbox, n, how = mail or sent_mail(store, days)
    box = lambda m: (m.get('mailbox') or '').lower()
    keep = {a.lower() for a in only or ()}
    if only: sent, inbox, n = [m for m in sent if box(m) in keep], [m for m in inbox if box(m) in keep], len(keep)
    # what Taskuary ingested, by the mailbox it came in on: one organisation's own, and - beside a Graph inbox - every mailbox Graph
    # does not read (a Gmail or IMAP card's inbound lives only here)
    db = _db_window(store, days)
    if only: db = [m for m in db if (m.get('SourceName') or '').lower() in keep]
    inn, out, doms, tops, started = Counter(), Counter(), {}, {}, Counter()
    names = {_addr(p).lower(): ((p or {}).get('emailAddress') or {}).get('name') or ''
             for m in inbox for p in [m.get('from')]} | {_addr(p).lower(): ((p or {}).get('emailAddress') or {}).get('name') or ''
                                                          for m in sent for p in m.get('toRecipients') or []}
    answered = {m.get('conversationId') for m in sent if m.get('conversationId')}
    ans_by = Counter()
    if inbox:
        rows = [(_addr(m.get('from')).lower() or '?', str(m.get('receivedDateTime') or '')[:10], (m.get('subject') or '')[:70],
                 m.get('conversationId') in answered, m.get('conversationId')) for m in inbox]
        others = {b['address'].lower() for b in mailboxes(store) if b['type'] != 'outlook'} - {box(m) for m in inbox}
        rows += [((m.get('FromEmail') or '?').lower(), str(m.get('SentAt') or '')[:10], (m.get('Subject') or '')[:70],
                  m.get('ConversationId') in answered, m.get('ConversationId'))
                 for m in db if m.get('Status') != 'context' and (m.get('SourceName') or '').lower() in others]
        for m in sent:
            for p in m.get('toRecipients') or []:
                if _addr(p): out[_addr(p).lower()] += 1
        src = f'{len(rows)} inbound + {len(sent)} sent from the last {days} days across {n} mailbox(es), read over {how}'
    else:
        msgs = db
        names.update({(m.get('FromEmail') or '').lower(): m.get('FromName') or '' for m in msgs if m.get('FromName')})
        rows = [((m.get('FromEmail') or '?').lower(), str(m.get('SentAt') or '')[:10], (m.get('Subject') or '')[:70],
                 (m.get('ConversationId') in answered) if answered else (m['Status'] == 'routed' and bool(m.get('TaskId'))),
                 m.get('ConversationId')) for m in msgs if m.get('Status') != 'context']
        src = (f'{len(rows)} messages Taskuary has ingested'
               + (f', paired with {len(sent)} sent mails read over {how}' if sent else ' - no mailbox sent history'))
    if not rows and not sent:
        raise RuntimeError('no mail history to learn the job from - connect a mailbox (Outlook, Gmail or IMAP) and let a '
                           'few syncs run first')
    seen_conv = {r[4] for r in rows if r[4]}
    for addr, day, subj, ans, _ in rows:
        inn[addr] += 1
        if ans: ans_by[addr] += 1
        d = doms.setdefault(addr.rsplit('@', 1)[-1], [0, 0]); d[0] += 1; d[1] += 1 if ans else 0
        t = subject_topic(subj)
        if t:
            x = tops.setdefault(t, [0, 0, set()]); x[0] += 1; x[1] += 1 if ans else 0
            try: x[2].add(datetime.strptime(day, '%Y-%m-%d').isocalendar()[1])
            except ValueError: pass
    # a thread the owner OPENED is work they drive rather than answer - the clearest sign of what is theirs
    for m in sent:
        if m.get('conversationId') not in seen_conv:
            t = subject_topic((m.get('subject') or '')[:70])
            if t: started[t] += 1
    weeks = max(1, round(days / 7))
    # by name where the mail gives one: the people came back as bare addresses (a fresh-install walk, 2026-10-16)
    nm = lambda a: f' - {names[a]}' if names.get(a) else ''
    ppl_in = [f'  {a}: {c} mails, {ans_by[a]} answered{nm(a)}' for a, c in inn.most_common(JOB_PEOPLE) if a != '?']
    ppl_out = [f'  {a}: {c} mails{nm(a)}' for a, c in out.most_common(JOB_PEOPLE)]
    roll = [f'  {d}: {a}/{t} answered' for d, (t, a) in sorted(doms.items(), key=lambda x: -x[1][0])[:20] if d != '?']
    troll = [f'  "{k}": {tot} mails in {len(wk)} of {weeks} weeks, {a} answered'
             for k, (tot, a, wk) in sorted(tops.items(), key=lambda x: -x[1][0]) if tot >= TOPIC_MIN][:JOB_TOPICS]
    sroll = [f'  "{k}": {c}' for k, c in started.most_common(JOB_STARTED)]
    soul = (store.get_doc('soul') or '')[:2500]
    ev = [f'read {len(rows)} inbound and {len(sent)} sent mails: who writes in and whether they are answered, who you '
          f'write to, which subjects return ({TOPIC_MIN}+ times) and in how many of the {weeks} weeks, and the threads '
          'you opened yourself. The job is the pattern across all of it, never one mail:']
    for title, lines in (('writes to you', ppl_in), ('you write to', ppl_out), ('recurring subjects', troll), ('threads you started', sroll)):
        if lines: ev += [title + ':'] + lines[:12]
    _status('running', f'reading the job out of {len(rows)} inbound and {len(sent)} sent mails…')
    user = '\n\n'.join(f'{t}:\n' + '\n'.join(l) for t, l in (
        ('PEOPLE WHO WRITE TO THE OWNER (address: mails, answered)', ppl_in), ('PEOPLE THE OWNER WRITES TO (address: mails)', ppl_out),
        ('SENDER DOMAINS (answered/total)', roll), ('RECURRING SUBJECTS (mails, weeks present, answered)', troll),
        ('THREADS THE OWNER STARTED (subject: times)', sroll)) if l)
    # ...and what people actually ask, in their words: off subjects and counts alone the job said "I approve no spending" over a
    # mailbox asking for the payment run's approval (a fresh-install walk, 2026-10-16)
    asks = [m for m in db if m.get('Status') != 'context' and m.get('BodyText')][-JOB_ASKS:]
    if asks: user += '\n\nWHAT PEOPLE WRITE TO THE OWNER (sender, subject: how it starts):\n' + '\n'.join(
        f"  {m.get('FromName') or m.get('FromEmail') or '?'} \"{(m.get('Subject') or '')[:70]}\": {' '.join(str(m['BodyText']).split())[:200]}" for m in asks)
    if soul: user += f"\n\nSOUL.md (the owner's own description of their work, systems and people):\n{soul}"
    return owner_block(store, part, only, role) + user, src, ev


def owner_block(store, part: str = '', boxes=None, role: str = '') -> str:
    """THE OWNER, as setup asked it: name, title, organisation, and the domain that is their own - "inbound mail comes mainly from one
    partner organisation" was the owner's own colleagues (a fresh-install walk, 2026-10-16). `part`: one of several organisations,
    read through `boxes` - its people are the colleagues there, and the title setup was told is for the owner's own one only."""
    o = store.owner()
    if part:
        own = (o.get('owner_email') or '').rsplit('@', 1)[-1].lower()
        doms = sorted({a.rsplit('@', 1)[-1].lower() for a in boxes or ()})
        # one role of several: the role is who they are here - the one title setup was told may be the other one's
        title = role or ((store.get_setting('owner_title') or '').strip() if own in doms else '')
        name = o['owner'] if o['owner'] != 'the owner' else 'unnamed'
        return (f"THE OWNER: {name}{f', {title}' if title else ''} - this is their work{f' as {role}' if role else ''} at {part}, "
                f"read through {', '.join(boxes or ())}; "
                f"people at {', '.join(doms)} are their colleagues there, never a partner\n\n")
    from .firstrun import guess          # ...what his mail says he is, until he has said it himself
    g = guess(store)
    title, org = (store.get_setting('owner_title') or g.get('role') or '').strip(), (store.get_setting('owner_company') or g.get('org') or '').strip()
    who = ', '.join(x for x in (o['owner'] if o['owner'] != 'the owner' else '', ' at '.join(x for x in (title, org) if x)) if x)
    dom = o['owner_email'].rsplit('@', 1)[-1].lower() if '@' in (o.get('owner_email') or '') else ''
    if not who and not dom: return ''
    return ('THE OWNER: ' + (who or 'unnamed') + (f'; their own address is {o["owner_email"]} - people at {dom} are their own '
            f'organisation{f" ({org})" if org else ""}, colleagues, never a partner' if dom else '') + '\n\n')


VOCAB_NEW, VOCAB_NAMES, VOCAB_DOMAINS, VOCAB_SUBJECTS = 60, 120, 40, 150
VOCAB_SYSTEM = shipped.prompt('histgen-vocab', vocab_new=VOCAB_NEW)
from .routing import bare_subject


def _names_in(m):
    """Display names on a Graph envelope - the sender, and whoever a sent mail went to."""
    ppl = [m.get('from') or {}] + list(m.get('toRecipients') or [])
    return [(p.get('emailAddress') or {}).get('name') or '' for p in ppl]


def gen_vocabulary(store, llm, days):
    """Mail -> the words a recogniser gets wrong. Graph envelopes and subjects first, Taskuary's own
    record when no mailbox is connected, SOUL.md's systems and repositories either way; the model
    picks, the CURRENT list is kept and the new terms fill the room left (the sink merges)."""
    from . import voice
    sent, inbox, n = _graph_mail(store, days)
    names, doms, subjs = Counter(), Counter(), Counter()
    if sent or inbox:
        for m in sent + inbox:
            names.update(x.strip() for x in _names_in(m) if x and '@' not in x)
            subjs[bare_subject(m.get('subject'))[:70]] += 1
        doms.update((((m.get('from') or {}).get('emailAddress') or {}).get('address') or '?').lower().rsplit('@', 1)[-1] for m in inbox)
        src = f'{len(sent)} sent + {len(inbox)} inbound from the last {days} days across {n} mailbox(es)'
    else:
        msgs = [m for m in _db_window(store, days) if m.get('Status') != 'context']
        since = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')
        # names ride the address book (scan_messages carries no FromName): one row per sender, counted
        for p in store.people(500):
            if p.get('Name') and '@' not in p['Name'] and str(p.get('Last') or '') >= since: names[p['Name'].strip()] += p['N']
        doms.update((m.get('FromEmail') or '?').lower().rsplit('@', 1)[-1] for m in msgs)
        subjs.update(bare_subject(m.get('Subject'))[:70] for m in msgs)
        src = f'no Graph mailbox history - used {len(msgs)} messages Taskuary itself has ingested'
    subjs.pop('', None); doms.pop('?', None)
    if not names and not subjs: raise RuntimeError('no mail history to learn names from - connect the Outlook card (or let a few syncs run) first')
    have = voice.vocabulary(store)
    soul = (store.get_doc('soul') or '')[:2500]
    top = lambda c, k: [f'  {t}: {v}' for t, v in c.most_common(k)]
    roll = [('PEOPLE (name: mails)', top(names, VOCAB_NAMES)), ('SENDER DOMAINS (domain: mails)', top(doms, VOCAB_DOMAINS)),
            ('SUBJECTS (subject: times seen)', top(subjs, VOCAB_SUBJECTS))]
    ev = [f'read {sum(names.values())} names, {len(doms)} sender domains and {len(subjs)} distinct subjects; the model keeps '
          f'the {len(have)} terms already on the list and adds up to {min(VOCAB_NEW, voice.VOCAB_MAX - len(have))} it would misspell:']
    for title, lines in roll: ev += [title.split(' (')[0].lower() + ':'] + lines[:12]
    _status('running', f'picking names from {len(subjs)} subjects and {len(names)} correspondents…')
    user = '\n\n'.join(f'{t}:\n' + '\n'.join(l) for t, l in roll if l)
    user += f"\n\nCURRENT LIST: {', '.join(have) or '(empty)'}" + (f"\n\nSOUL.md (the owner's systems and repositories):\n{soul}" if soul else '')
    return llm(VOCAB_SYSTEM, user, max_tokens=800), src, ev


def _save_vocabulary(store, body, src):
    """Sink for the vocabulary generator: the owner's list stays first and whole; the model's terms
    fill what room is left, one bad line dropping only itself."""
    from . import voice
    have = voice.vocabulary(store)
    seen, new = {t.casefold() for t in have}, []
    for line in body.splitlines():
        t = re.sub(r'^\s*[-*\d.)]+\s*', '', line).strip().strip('"\'`,')
        try: t = voice.normalize_vocabulary([t])
        except ValueError: continue
        if t and t[0].casefold() not in seen: seen.add(t[0].casefold()); new.append(t[0])
    if not new: raise RuntimeError('the model found nothing to add - the list already covers what the mail names')
    room = max(0, voice.VOCAB_MAX - len(have))
    if not room: raise RuntimeError(f'the shared vocabulary is full ({voice.VOCAB_MAX} terms) - remove some to make room')
    voice.save_vocabulary(store, have + new[:room], 'histgen')
    return f'{src} - kept {len(have)}, added {min(len(new), room)}' + (f' ({len(new) - room} more did not fit)' if len(new) > room else '')


GENERATORS = {'style': gen_style, 'triage': gen_triage, 'job': gen_job, 'vocabulary': gen_vocabulary, 'soul': gen_soul}
# what the distilled text becomes: a doc's marked block by default; the vocabulary is a setting, not a doc
SINKS = {'vocabulary': _save_vocabulary}
TITLES = {'style': 'Learned from your mail history', 'triage': 'Learned from your mail history', 'job': 'Learned from your mail history',
          'soul': 'How I work'}
# where a doc's block goes the first time, when it should not trail the doc: who you are leads SOUL.md's own sections
BEFORE = {'soul': ('## Systems I work in', '## Connected systems')}


def _splice(doc, body, title, before=()):
    block = f'{HIST_START}\n{body.strip()}\n{HIST_END}'
    if HIST_START in doc and HIST_END in doc:
        head, rest = doc.split(HIST_START, 1)
        return head + block + rest.split(HIST_END, 1)[1]
    at = next((doc.index(b) for b in before if b in (doc or '')), -1)
    if at >= 0: return doc[:at] + f'## {title}\n{block}\n\n' + doc[at:]
    return (doc or '').rstrip() + f'\n\n## {title}\n{block}\n'


def put_learned(store, name: str, body: str, actor: str):
    """`body` as the doc's learned block - replaced where it is, else placed where that doc keeps it; the owner's lines stay."""
    store.save_doc(name, _splice(store.get_doc(name) or '', body, TITLES[name], BEFORE.get(name, ())), actor)


def generate(store, name: str, days: int = DAYS, *, write=None) -> str:
    """Run one doc's generator and splice the result into its marked block. Returns the
    one-line provenance shown in the UI; raises with a plain reason when it cannot.
    Progress and receipts ride STATUS the whole way (GET /api/doc/generate/status).
    Setup can supply a writer that checks whether its draft is still wanted."""
    gen = GENERATORS.get(name)
    if not gen: raise ValueError(f"no history generator for doc '{name}'")
    _status('running', 'connecting…', doc=name, evidence=[])
    try:
        from .llm import build_llm
        llm = build_llm(store, job='summary')
        if not llm:
            from . import words
            raise RuntimeError(f"no active AI connector - set one up under {words.name('ai')}")
        body, src, ev = gen(store, llm, days)
        body = re.sub(r'^```\w*\s*$|^```\s*$', '', (body or '').strip(), flags=re.M).strip()
        if name in SINKS: src = SINKS[name](store, body, src)
        else:
            # a broken answer never lands in the doc - a marker inside it would corrupt the splice
            # ...a job in a section per organisation is that many answers long
            if not body or '<!--' in body or len(body) < 100 or len(body) > 8000 * max(1, len(re.findall(r'^## ', body, re.M)),
                                                                                  len(re.findall(r'^#{3,4} What my job is', body, re.M))):
                raise RuntimeError('the model returned nothing usable - try again, or a different triage brain')
            stamp = datetime.now().strftime('%Y-%m-%d %H:%M')
            (write or put_learned)(store, name, f'_generated {stamp} — {src}_\n\n{body}', 'histgen')
        logger.info(f'{name} generated from history: {src}')
        _status('done', src, evidence=ev)
        return src
    except Exception as e:
        _status('failed', str(e)[:300])
        raise
