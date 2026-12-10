"""How the owner writes: his voice, his signature, his style - read by every road that files a letter.

A REPLY IS THE TASK'S AGENT'S (the owner, 2026-11-27: "side model should never work in agent canvas"): Reply, Redraft and Draft with
AI are his ask to that agent (server.open_reply). The one writer left here is the refresh of a draft no agent worked when the thread
moved under his Send (server.press_review), which a locked contract test pins until he rules on it.
"""
import re
from loguru import logger
from . import aiusage
from .triage import SOUL_CHARS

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

# "Let me know your thoughts" over a whole pasted draft came back as "I'll review this and send you my thoughts" (2026-10-28): a
# promise to read what the writer already had in front of it, because BREVITY said 60 words and NOT_YET said "say you will pick
# it up". Reading is not work for later. NEEDS is the writer's way to say it cannot answer - to the owner, never to the sender.
NEEDS = 'NEEDS:'
# This line used to say "the owner will turn it into a task" (a sentence about what someone ELSE would do), then "say in one line that
# you will pick it up" - and that is what came back: "I have to look into it and will send that separately" (the owner, 2026-10-28:
# "don't draft AI slop answers 'I'm looking into it'. that's useless"). A reply that cannot answer is not written: NEEDS says what work
# it needs, to the owner, and the task goes to an agent that does the work and drafts the real reply (the owner's Send to agent).
NOT_YET = ('A reply that only promises to answer later is never sent. Where a request put to you needs looking into, checking, '
           f'working out, deciding or doing first, the answer is exactly {NEEDS} and one line, for the owner and not the sender, on what '
           'work it needs: an agent then does that work and drafts the real reply.\n')
FEEDBACK = ('FEEDBACK: asked for your thoughts, feedback, a review or a yes on something IN the message - a draft they pasted, a '
            'plan, numbers, an attached file you can read below - you have it in front of you: reading it is not work for later. '
            f'Where it cannot be judged without something you do not have, the answer is exactly {NEEDS} and one line, for your own '
            'eyes, on what is missing.\n')



class NotDrafted(RuntimeError):
    """The writer could not answer from what it had - it said what it NEEDS, its own judgement. No draft exists; the reason is the
    owner's: the card says what it needs, and the task's agent does the work."""

# the agent has already closed the thread: this reply reports an outcome, never promises one
# the owner said what this reply says. Every caller that passes one passes THEIR words - the chase that wrote follow-ups is
# gone - and framing them as a follow-up ("nudge in one or two sentences") under "why you are writing again" made "thanks,
# I'll go through it tonight" come back as the report mailed again (2026-10-06)
OWNER_SAYS = ('The owner has told you what this reply must say - it is below, marked as theirs. It outranks the thread and any '
              'finished result, which are there for the facts it asks for.\n')
NO_REPLY = 'NO REPLY'
# THE OWNER PRESSED FOR IT (Draft with AI, Redraft, Reply): they want to answer, so "nothing is owed" is not the writer's call. A mail To
# the back office with the owner on Cc, asking them to approve an invoice, read as "the question is for the To line" - NO REPLY put the
# review down on the press, the task closed under it and the box came back empty, every press (2026-10-29)
ASKED = ('\nThe owner opened this reply themselves: they want to answer this thread, so NO REPLY is not an answer here.\n')
# WHETHER THE DRAFT PROMISES A FILE is the writer's to say, about its own words (the owner, 2026-10-28: never a word list): a regex over
# the text called "his logins were attached to an old record" a promise and missed "the sheet comes with this". The writer ends a
# reply that says a file rides with it with this line; it is taken off the draft and kept on the review (store.FilesPromised), and
# the card says so when nothing is attached - or, on a chat, that the message cannot carry one.
FILES = 'FILES PROMISED:'
# WHY THE REPLY SAYS WHAT IT SAYS is the writer's one line for the owner: what it read in the mail and why the reply answers so. Taken off the
# draft like FILES, kept on the review (store.DraftWhy), never sent.
WHY = 'WHY:'




DONE = ('The work this thread asked for is FINISHED - the complete result below says what was done. '
        'The reply answers every distinct question, request and issue in the sender\'s thread that the result '
        'addresses. YOU did this work: agents, tasks, tickets, repositories and tooling are nothing to the sender.\n'
        # the report is written for the owner's records and reads like it. Copied straight out, it
        # went to a vendor's mailer as "not an engineering or repo issue, so I closed it as FYI" -
        # a sentence about our own filing, addressed to somebody who filed nothing (TQ-0252).
        'The report is an INTERNAL record in internal words: it may call the message an FYI, a '
        'ticket, a repo issue, something closed, filed or triaged. NONE of that goes to the sender - '
        'they did not file anything and none of those words mean anything to them.\n'
        # ...and NOTHING is a choice the writer makes, not an empty email: told "not ours, no reply", it had no way to say so,
        # signed off with nothing above it, and the card offered Send on a signature (the owner, 2026-10-08)
        f'If the result says no answer should go back - the owner decided not to reply, or there is nothing the sender '
        f'needs to hear - write exactly {NO_REPLY} and nothing else.')

def written_as_chat(channel) -> bool:
    """Everything but EMAIL is written like a chat: no greeting, no sign-off, no name. A GitHub issue comment was
    drafted as a letter - "Sincerely," and the owner's name - because only five chat apps were listed here and
    every other channel fell through to email (the owner, 2026-09-25: "a chat does not have that")."""
    return str(channel or '').strip().lower() != 'email'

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


MEMORY_HEAD = "\n\nThe owner's memory (what he said is his word; the thread outranks the rest):\n"

def history_block(store, m: dict) -> str:
    """What this mailbox already knows about the sender and the topic BEYOND this thread - their
    other recent mail, what you last wrote them, the same matter elsewhere, open tasks. The draft
    used to see six thread messages and nothing else, and answered last week's question as if it
    had never been asked (counsel.dossier; the thread itself is excluded - it is in the prompt)."""
    from .counsel import dossier
    try:
        dos = dossier(store, {'from_email': m.get('FromEmail'), 'from_name': m.get('FromName'), 'subject': m.get('Subject'),
                              'conversation_id': m.get('ConversationId')}, exclude_mid=m.get('MessageId'), skip_conv=True)
    except Exception as e:
        logger.debug(f'history block skipped: {e}'); return ''
    return ('\n\nWHAT YOU ALREADY KNOW - your recent history with this sender and this topic, outside this '
            'thread.\n' + dos[:2500]) if dos else ''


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




def _ask(llm, system, user, max_tokens, images=None):
    """The writer's call, with the thread's pictures when there are any. A brain that takes no images (a CLI that reads text
    only) is asked without them rather than failing the draft - the line in the prompt still says they were sent."""
    if images:
        try: return llm(system, user, max_tokens=max_tokens, images=images)
        except TypeError: pass
    return llm(system, user, max_tokens=max_tokens)

def _answer(llm, system, user, max_tokens, images=None, guard=False, sig=''):
    """The writer's text - or NotDrafted when the writer ITSELF says it cannot answer (its NEEDS token: work, or something it lacks),
    said to the owner and handed on. Whether a reply really answers is the model's judgement, told in its prompt - never a word list
    run over its text (the owner, 2026-10-28: "never ever use hard coded words ... AI should be doing this ... it's brittle")."""
    out = (_ask(llm, system, user, max_tokens, images) or '').strip()
    if not out: raise RuntimeError('the AI returned an empty reply')
    if out.upper().startswith(NEEDS):
        why = ' '.join(out[len(NEEDS):].split()) or 'something it does not have'      # whole: the store keeps it by sentence
        raise NotDrafted(f'not drafted - it needs {why.rstrip(".")}. An agent can work it out and draft the reply, or Redraft with it')
    files = why = None
    for _ in range(2):                                         # WHY and FILES, in either order, each at the very end
        out, f = files_said(out); out, w = why_said(out)
        files, why = (files if f is None else f), why or w
    # ...and with its control lines off, nothing left is no draft: it fails, said, and never lands on the card as an empty reply
    if not out.strip(): raise RuntimeError('the AI wrote no reply - only its note on why' if why else 'the AI wrote no reply - only the files it would send')
    return out, files, why


def why_said(out: str) -> tuple:
    """(the reply, the writer's own WHY line - None for none), the line taken off."""
    ls = out.rstrip().split(chr(10))
    ne = [i for i, l in enumerate(ls) if l.strip() and not l.strip().upper().startswith(FILES)]     # FILES lines are control lines: not counted
    # a WHY is the last line, or one or two lines set off by a blank line (the rule asks for one): "Why: ..." inside the reply is the reply's
    # ...and its second line is its own only when it follows at once: a WHY put FIRST, a blank, then a one-line chat reply, read the reply as
    # the WHY's wrap and took it too - the draft came back empty, and the empty text went on the card (2026-11-04)
    w = lambda i: ls[i].strip().upper().startswith(WHY)
    said = lambda xs: ' '.join(' '.join(xs).strip()[len(WHY):].split()) or None
    i = next((i for i in reversed(ne[-2:]) if w(i) and i != ne[0] and (i == ne[-1] or (ne[-1] == i + 1 and not ls[i - 1].strip()))), None)
    if i is not None: end = ne[-1] + 1; return chr(10).join(ls[:i] + ls[end:]).rstrip(), said(ls[i:end])
    # ...and a WHY put first is the writer's note all the same: its paragraph comes off, and the reply under it stays
    if not ne or not w(ne[0]): return out, None
    end = next((j for j in range(ne[0], len(ls)) if not ls[j].strip()), len(ls))
    return chr(10).join(ls[:ne[0]] + ls[end:]).strip(), said(ls[ne[0]:end])


def files_said(out: str) -> tuple:
    """(the reply, the files its writer said ride with it - [] for unnamed, None for none): the writer's own FILES line, taken off."""
    body, _, last = out.rstrip().rpartition(chr(10))
    if not last.strip().upper().startswith(FILES): return out, None
    said = last.strip()[len(FILES):].strip()
    return body.rstrip(), [] if said.strip('"').lower() in ('', 'unnamed') else [n.strip() for n in said.split(',') if n.strip()]




@aiusage.named('draft.reply')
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
