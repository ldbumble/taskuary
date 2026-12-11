"""How the owner writes: his voice, his signature, his style - read by every road that files a letter.

A REPLY IS THE TASK'S AGENT'S (the owner, 2026-11-27: "side model should never work in agent canvas"): Reply, Redraft and Draft with
AI are his ask to that agent (server.open_reply). No writer is left here (the owner, 2026-12-10: "yes remove both").
"""
import re
from loguru import logger

STYLE_CHARS = 2500      # STYLE.md as a draft reads it (style_doc); the Docs editor shows this number (doclimits)


def owner_of(store, soul: str = None) -> str:
    """Who the draft is written AS: the name the owner gave Taskuary (About you), else SOUL.md's "You work for **name**",
    else "the owner". Read off SOUL alone, a SOUL written another way made every draft "the owner"'s - and its signature,
    which STYLE.md says carries a "full name" it never spells, got a surname the model made up (2026-10-09)."""
    name = ' '.join(str(store.get_setting('owner_name') or '').split())
    if name: return name
    soul = (store.doc('soul') or '') if soul is None else soul
    return soul.split('You work for **')[1].split('**')[0] if 'You work for **' in soul else 'the owner'


def signature_line(store) -> str:
    """The name and title a signature uses, spelled out - never left for the model to fill in."""
    name, title = (' '.join(str(store.get_setting(k) or '').split()) for k in ('owner_name', 'owner_title'))
    if not name: return ''
    return (f'\nYOUR NAME, for any signature: {name}' + (f' - {title}' if title else '')
            + '.\n')

SYSTEM = (
    # "You write {owner}'s replies" made the model {owner}'s ASSISTANT, and it wrote like one:
    # "I can't suggest times by email alone; the owner will need to handle scheduling directly." -
    # signed by the owner. Third person about the sender, first person about a tool's limitations, over
    # the owner's own name. The identity has to be stated as identity, not as a job.
    'You ARE {owner}. This message goes out over your name, from your own mailbox, and the '
    'person receiving it will read it as written by you - because it was.\n'
    'It is written in the FIRST PERSON: "I will send times this afternoon". The rest of the prompt talks ABOUT {owner} because it '
    "is describing you; any document here saying you work FOR them is written for other tasks, not this one.\n"
    'You are not an assistant and you have no tooling, limits or instructions to report.\n'
    "Output ONLY the message body - no subject line, no 'Draft:', no markdown.\n"
    "The facts are what the thread and the operator's document give you.\n"
    # one drafter refused to pick a slot with no calendar to read while another, on the same day, wrote "Fri 9-10 works" with
    # none either (walk 2026-10-29): the same rule for every reply, the model's to apply
    'A MEETING TIME is a commitment. YOUR CALENDAR below, when there is one, shows which times are free; with none, or one that '
    'could not be read, no time is known to be free.\n'
    # a question one colleague put to another, the owner on Cc, came back as "I need confirmation on X before I mark them" - the
    # sender's own ask in the owner's voice (2026-10-22). A gate on Cc is not the fix (the owner, 2026-10-24: "it should not be
    # a hard coded rule, just normally it's not you unless it mentions you"): the writer is told who the mail is To and Cc, by
    # name, and how triage read it, and judges - this says how it normally goes, not what to do.
    # ...who each question is put to is the model's to read (2026-11-27: the per-case how-to - copied, a name on the To line, a bare
    # "<name>?" - went; the facts it judged from stay: the To and Cc lines, where the owner sits, his own last reply in the thread)
    'The To and Cc lines below say where you sit on the mail; your own last reply is in the thread below. A reply with '
    'nothing in it for anyone is exactly NO REPLY.\n')

# A reply nobody reads to the end is a reply that failed. Two or three sentences, and no
# restating the question back at someone who just asked it.
BREVITY = ('LENGTH: under 60 words; asked what you think of something they sent (FEEDBACK below), under about 150.\n')

# Chat is not email. A signature at the end of a Teams message reads like a form letter, and
# nobody signs their name in a thread that already says who is talking.
CHAT = ('This is a CHAT or a COMMENT THREAD (Teams, Slack, a GitHub issue...), not email. NO greeting and NO sign-off or name at the end - '
        'the channel already says who you are. One short paragraph, written the way a person types '
        'in a chat window.')
EMAIL = ('This is EMAIL. Use the greeting STYLE.md specifies. Do NOT write a sign-off, your name or a signature - the '
         "owner's signature is added under your text. Nothing else ceremonial. Write PLAIN TEXT, as a person types an email: "
         'no Markdown at all - no **bold**, no # headings, no tables - even when what you were given is written that way; a list '
         'is plain lines, each starting with "- ".')


def email_rule(store, mailbox: str = None) -> str:
    """The email line of the writer's prompt: never sign - the signature layer (signatures.py) adds the owner's own."""
    return EMAIL


_COMMENT = re.compile(r'<!--.*?-->', re.S)
_TEMPLATE_LINES = re.compile(r'^.*(not generated yet|Write your own rules here).*$', re.M)

# An explicit instruction about HOW to write (PW-060) lives in STYLE.md under Owner notes, which every draft reads (style_doc) - the
# memory table's 'writing' notes were moved there once (once, 2026-10-27), and the notes table is gone
OWNER_NOTES = '## Owner notes'


def style_feedback(store, note: str, actor: str = 'owner') -> bool:
    """An edited draft's note is a writing instruction: it goes into STYLE.md under Owner notes (outside the
    generated block, so a regenerate keeps it), not into triage's LEARNED.md (PW-061)."""
    line = ' '.join(str(note or '').split())
    if not line: return False
    from datetime import datetime
    doc = store.get_doc('style') or ''
    entry = f'- {datetime.now().strftime("%Y-%m-%d")}: {line[:400]}'
    if OWNER_NOTES in doc:
        head, rest = doc.split(OWNER_NOTES, 1)
        # the section runs to the next heading; the new line joins its end
        parts = rest.split('\n## ', 1)
        body = parts[0].rstrip('\n') + '\n' + entry + '\n'
        doc = head + OWNER_NOTES + body + ('\n## ' + parts[1] if len(parts) > 1 else '')
    else:
        doc = doc.rstrip('\n') + f'\n\n{OWNER_NOTES}\n<!-- what you told the drafter after editing its replies; yours to prune -->\n{entry}\n'
    store.save_doc('style', doc, actor)
    store.audit('doc', 0, 'style_feedback', actor, detail={'note': line[:200]})
    return True


def signature_for(store, mailbox: str = None) -> str:
    """The owner's email signature: the sending mailbox's own (its card), else the `email_signature` setting when set, else the
    account's own (Gmail's, or the one its sent mail plainly ends with - signatures.account), else the name About you gives. ONE HOME for
    what he said of it (the r10 review: a sign-off line in STYLE.md was a second one, read under the setting, and a memory line a third).
    '' when none says anything (PW-065) - and always '' with Settings' "Sign every email" off (signatures.ON)."""
    from .outbound import card_signature
    from .signatures import on, account
    if not on(store): return ''
    own = card_signature(store, mailbox) if mailbox else ''
    if own: return own.replace('\\n', '\n')
    sig = str(store.get_setting('email_signature') or '').strip()
    if sig: return sig.replace('\\n', '\n')
    if mailbox and (acct := account(store, mailbox)): return acct
    # the writer no longer signs (EMAIL), so with nothing saved the owner's own name is the signature - never none at all
    return ' '.join(str(store.get_setting('owner_name') or '').split())


def own_names(store) -> tuple:
    "The owner's name as a writer signs with it - whole and first - for strip_signoff: () when no name is known."
    n = ' '.join(str((store.owner() or {}).get('owner') or '').split())
    return (n, n.split()[0]) if n and n != 'the owner' else ()


def signed(text: str, sig: str, names=()) -> str:
    """An email as it goes out: plain text (chatformat.plain_text - a writer's Markdown is syntax a mail client prints as stars), the
    writer's own sign-off taken off and the saved signature put on, once. Nothing saved: no signature. `names` (own_names): the owner's
    name, which a writer signs with whatever the saved block is - "Thanks, Alex Doyle" over a saved "Best, Alex" read signed twice
    (the walk, 2026-11-21)."""
    from .chatformat import plain_text
    if not str(sig or '').strip(): return plain_text(text) or str(text or '').rstrip()
    body = str(text or '').rstrip()
    if body.endswith(sig.strip()): body = body[:-len(sig.strip())].rstrip()
    lines = [l for l in sig.splitlines() if l.strip()]
    body = strip_signoff(body, lines + [l.split()[0] for l in lines] + list(names)) or body
    # ...and a closing left with no name under it ("Thanks," - the writer told its name goes on) is the letter's closing by its SHAPE: the saved
    # block is the closing now (the fix1 walk, 2026-11-21: "Thanks,\n\nBest, Alex")
    ls = body.rstrip().splitlines()
    if len(ls) > 1 and ls[-1].rstrip().endswith(','): body = '\n'.join(ls[:-1]).rstrip()
    return with_signature(plain_text(body) or body, sig)


# THE SIGNATURE, READ OFF THE OWNER'S OWN SENT MAIL: the closing lines most of it shares, quoted history cut first. No model -
# a signature is the same lines every time, and the owner checks it in Settings before it goes on anything (2026-10-16)
SIG_MAILS, SIG_LINES = 40, 10


def learn_signature(store, days: int = 90, mailbox: str = None) -> str:
    """`mailbox`: only what that mailbox sent - two mailboxes are two hats, and each signs its own way."""
    return '\n'.join(signature_tail(store, days, mailbox)[0])


def signature_tail(store, days: int = 90, mailbox: str = None) -> tuple:
    """(the closing lines most of the sent mail shares, how many mails end with them, how many were read) - the count is what
    signatures.confident weighs before using it unasked."""
    from . import histgen
    from .channels import _body
    ends, box = [], str(mailbox or '').strip().lower()
    sent = [m for m in histgen.sent_mail(store, days)[0] if not box or str(m.get('mailbox') or '').lower() == box]
    for m in sent[-SIG_MAILS:]:
        lines = [' '.join(l.split()) for l in histgen.cut_quoted(_body(m)).strip().splitlines()]
        ends.append([l for l in lines if l][-SIG_LINES:])
    ends = [e for e in ends if e]
    if len(ends) < 2: return [], 0, len(ends)
    best, n = [], 0
    for k in range(1, SIG_LINES + 1):
        tails = [tuple(e[-k:]) for e in ends if len(e) >= k]
        top = max(set(tails), key=tails.count) if tails else ()
        if tails.count(top) < max(2, len(ends) // 2): break
        best, n = list(top), tails.count(top)
    return best, n, len(ends)


def with_signature(text: str, sig: str) -> str:
    """Append the signature once - not when the text already ends with it (the model signed, or the owner did)."""
    text = str(text or '').rstrip()
    if not sig or not text: return text
    first = sig.strip().splitlines()[0].strip().lower()
    tail = text[-max(400, len(sig) + 40):].lower()
    if sig.strip().lower() in tail or (first and first in tail and sig.strip().splitlines()[-1].strip().lower() in tail): return text
    return text + '\n\n' + sig.strip()


def style_doc(store) -> str:
    """STYLE.md as prompts read it: comments and template placeholders stripped, owner tokens
    rendered - and empty until the doc says something REAL (headers alone are not a style),
    so the untouched template never rides into a prompt as noise. The doc is the owner's
    voice distilled from their own sent mail (Docs → STYLE.md → Generate from history)."""
    from .byrecipient import without
    from .learning import style_shared
    # ...minus "By recipient": those lines are each for one person, and voice_line hands a draft only its own recipients'
    # ...and minus each workstream's own lines: a draft reads only its own workstream's (learning.style_block, 2026-11-01)
    t = _TEMPLATE_LINES.sub('', _COMMENT.sub('', without(style_shared(store.doc('style') or ''))))
    meat = '\n'.join(l for l in t.splitlines() if l.strip() and not l.strip().startswith('#'))
    return t.strip() if len(meat) > 40 else ''


MEMORY_HEAD = "\n\nThe owner's memory (what he said is his word; the thread outranks the rest):\n"
VOICE_HEAD = '\n\nHow you write to the people this goes to (learned from the drafts you edited and the redrafts you asked for):\n'


def voice_line(store, to) -> str:
    """STYLE.md's "By recipient" lines for `to`, closest first (byrecipient.block) - the voice lessons the drafter finally reads (phase C,
    2026-10-23: they were learned into LEARNED.md, which no drafter reads)."""
    from . import byrecipient, memory
    b = byrecipient.block(store, to)
    # ...and THE OWNER'S MEMORY AS A TASK READS IT (memory.for_task - one road): what he said about nobody or about these people - how he
    # writes, his hours, who handles what - the facts about them, and what he confirmed of what was learned. It shapes the draft; nothing
    # here sends it
    who = {str(a).strip().lower() for a in (to or []) if a and '@' in str(a)}
    mem = memory.for_task(store, who, target='draft:' + ','.join(sorted(who)))
    return (VOICE_HEAD + b if b else '') + (MEMORY_HEAD + mem if mem else '')


def own_lines(store, sig: str = '') -> list:
    """The lines that are the owner's own name or signature - what a writer that signed anyway put at the end, known from Settings."""
    name = ' '.join(str(store.get_setting('owner_name') or '').split())
    return [name, name.split()[0] if name else ''] + str(sig or '').splitlines()


def chat_said(store, text: str) -> str:
    """A chat reply as it is filed in his box: the owner's name lines off, nothing put on, and a writer's Markdown spelled as the plain words
    every chat send leaves as (chatformat.plain_text), each link's address written out. Left raw, the box he edits and approves showed
    "[Calculator](https://...)" four times (design round 6, D4) - one spelling for the box and for what goes."""
    from .chatformat import plain_text
    t = strip_signoff(text, own_lines(store)) or str(text or '').strip()
    return plain_text(t) or t


def _bare(l: str) -> str: return ' '.join(str(l).split()).strip(' ,.!-').lower()


def strip_signoff(text: str, own=()) -> str:
    """The writer is told never to sign (CHAT, EMAIL): what is taken off here is only what it is KNOWN to have signed with - trailing
    lines that are the owner's own name or signature lines, from Settings. A closing-word list decided what a last line MEANT, and
    cut "Friday works." as a name (2026-10-06) and kept "Thank you!" for years behind an eaten word boundary - no word list decides
    it now (the owner, 2026-10-28: no hard-coded words). Above a cut name, a line that ends in a comma is the letter's closing by its
    SHAPE ("<closing>,\\n<name>"), whatever word it is."""
    keep = {_bare(o) for o in own if _bare(o)}
    lines, n = str(text or '').rstrip().splitlines(), 0
    while lines and (not lines[-1].strip() or _bare(lines[-1]) in keep): n += bool(lines.pop().strip())
    if n and lines and lines[-1].rstrip().endswith(','): lines.pop()
    return '\n'.join(lines).strip()


def resolution_of(store, task_id: int):
    """The complete durable work result, if a coding session closed this task.

    Prefer the exact final agent response saved in the long-form artifact. Older sessions do not
    have that section, so their filed transcript is the fallback; only legacy records with neither
    retain the compact AGENT REPORT. This is also what makes Review -> Redraft lossless.
    """
    from .selfclose import DONE_SAID
    notes = list(reversed(store.list_comments(task_id)))
    from .wrapup import is_report
    report = next((c['Body'] for c in notes if is_report(c.get('Body'))), None)
    if not report:
        return None
    # THE REPORT AND THE DONE NOTE RIDE WITH IT, always: the final response alone was the agent's last line - "The reply above
    # is ready for you to review" - while what it found was in the report and its refused `--done`, and the draft came out
    # generic ("I'm reviewing the sample files now", 2026-10-13). The final response leads; these say what it decided.
    said = next((str(c['Body'])[len(DONE_SAID):] for c in notes if str(c.get('Body') or '').startswith(DONE_SAID)), '')
    beside = (f"\n\nTHE SESSION'S OWN REPORT (what it found and decided):\n{report}"
              + (f"\n\nWHAT THE AGENT SAID WHEN IT CALLED ITSELF DONE: {said}" if said and said not in report else ''))
    try:
        from . import session_artifacts
        # the NEWEST session: an agent that ran twice leaves two, and the first one's transcript is
        # what it knew before it corrected itself (the owner, 2026-09-03: "it was run twice")
        sessions = [a for a in store.list_task_artifacts(task_id) if a.get('Kind') == 'coding_session']
        artifact = max(sessions, key=lambda a: (str(a.get('CreatedAt') or ''), a.get('ArtifactId') or 0), default=None)
        path = session_artifacts.confined((artifact or {}).get('Path'))
        if path:
            body = path.read_text(encoding='utf-8')
            marker, end = '## Final agent response\n\n', '\n\n## Full session transcript'
            if marker in body:
                final = body.split(marker, 1)[1].split(end, 1)[0].strip()
                if final:
                    return 'COMPLETE FINAL RESPONSE FROM THE WORK SESSION:\n' + final + beside
    except Exception as e:
        logger.debug(f'could not recover final response artifact for task {task_id}: {e}')
    transcript = store.last_transcript(task_id) or {}
    if str(transcript.get('Text') or '').strip():
        return ('COMPLETE WORK SESSION TRANSCRIPT (the final response is near the end):\n'
                + str(transcript['Text']).strip() + beside)
    return report


draft_reply = None      # NO WRITER STANDS HERE (the owner, 2026-12-10: "yes remove both"): the locked contract test still patches this name, and nothing calls it
