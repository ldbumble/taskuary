"""What is actually in the prompt - block by block, and where each block came from.

Two prompts Taskuary writes decide where work starts: triage (is this work?) and the coding
agent's opening prompt (a reply is its task's agent's own, never a writer's beside it). Each is assembled from a different set of documents, notes
and message text, and until now the only way to know what a model was told was to read the code
that builds it. That is not a reasonable answer to "why did it decide that?".

`taskuary prompts` prints each one for a REAL message on your own machine, split into labelled
blocks with the source of every block named - the document, the database table, or the constant
in the code - so a wrong verdict can be traced to the text that caused it.
"""
import json
from .store import task_ref

MAP = 'prompt map'


def _blocks_triage(store, msg: dict, mid: int) -> list:
    """(label, source, text) for every part of the triage prompt, in prompt order."""
    from .ingest import owner_addresses, relevant_notes
    from . import memory
    from .triage import INTENT_SYSTEM, SOUL_CHARS, addressed_to_you, sender_body
    m = {'from_email': msg.get('FromEmail'), 'subject': msg.get('Subject'), 'body': msg.get('BodyText'), 'own_text': msg.get('OwnText'),
         'source_name': msg.get('SourceName'), 'channel': msg.get('Channel')}
    doc = store.doc('triage') or ''
    base = doc.strip() or INTENT_SYSTEM
    soul, learned = store.doc('soul') or '', memory.whole(store, 'triage')
    notes, left = relevant_notes(store, [m['from_email'] or ''],
                                 f"{m['subject'] or ''} {m['body'] or ''}"[:4000],
                                 subject=m['subject'] or '', source=m['source_name'] or '')
    mine = owner_addresses(store)
    how = addressed_to_you(m, mine)
    out = [('the classifier instructions', 'TRIAGE.md' if doc.strip() else 'triage.INTENT_SYSTEM (the doc is blank)', base)]
    if soul: out.append(("the operator's document", 'SOUL.md', soul[:SOUL_CHARS]))
    if learned: out.append(('the learned profile', 'LEARNED.md "What you care about" and the people on this mail (in-use lines, closest to this sender first, within budget)', learned))
    if notes:
        out.append(('standing notes that apply to THIS message', f'LEARNED.md lines about it - {len(notes)} of '
                    f'{len(notes) + left} applied, ranked by ingest.relevant_notes',
                    '\n'.join(f'- {n}' for n in notes)))
    out.append(('the message itself (this is the USER turn, everything above is SYSTEM)',
                'message table - their own words on top, the quoted chain under them, both trimmed by triage.sender_body',
                json.dumps({'from': m['from_email'], 'subject': m['subject'],
                            **({'addressed_to_you': how, 'recipients': 0} if how else {}),
                            'body': sender_body(str(m['body'] or ''), m['own_text'], budget=1500)[0]}, indent=2)))
    return out


def _blocks_coding(store, tid: int) -> list:
    """The coding agent gets ONE typed line, not a system/user pair - so the map is its parts."""
    from . import terminal
    from .agents import memory_block
    from .ingest import source_rules
    msgs = [m for m in store.list_messages(tid) if m.get('Status') != 'context']
    m = msgs[-1] if msgs else None
    seed = terminal.seed_text(store, tid)
    out = [('THE WHOLE PROMPT, as one line typed into the session', 'terminal.seed_text', seed), (None, None, None)]
    out += [('the ask and the mail behind it', 'task + message tables', str((m or {}).get('Subject') or '')),
            ("this source's standing instruction", 'the connector card (GitHub PR/issue rules, or task_prompt)',
             source_rules(store, m) if m else ''),
            ('your document', 'SOUL.md (flattened, addresses stripped)', ' '.join((store.doc('soul') or '').split())[:600]),
            ('standing notes for this thread', 'LEARNED.md lines about it (agents.memory_block)', memory_block(store, msgs)),
            ('what to do, and what not to go looking for', 'terminal.seed_text (code)', 'see the whole prompt above')]
    return [b for b in out if b[0] is None or b[2]]


def render(store, message_id: int = None, task_id: int = None, width: int = 96) -> str:
    """The two prompts, block by block, for a real item on this machine."""
    lines, bar = [], '─' * width

    def section(title, note, blocks):
        nonlocal lines
        lines += ['', '═' * width, title.upper(), note, '═' * width]
        if not blocks:
            lines.append('  (nothing to show - see the note above)')
            return
        for label, src, text in blocks:
            if label is None:
                lines += ['', bar, 'THE SAME PROMPT, BROKEN UP - where each part came from:', bar]
                continue
            body = (text or '').strip()
            lines += ['', f'┌─ {label}', f'│  source: {src}', f'│  {len(body)} characters', '└' + bar[1:]]
            lines += ['   ' + l for l in body.splitlines()[:40]]
            if len(body.splitlines()) > 40: lines.append(f'   … {len(body.splitlines()) - 40} more lines')

    msg = store.get_message(message_id) if message_id else None
    if msg is None:
        msg = next((m for m in store.scan_messages(limit=200) if m.get('BodyText')), None)
    if msg:
        full = store.get_message(msg['MessageId'])
        section(f"1. triage - is message {full['MessageId']} work?",
                f"asked once per inbound message. Verdict: task / reply_only / watch / fyi.\n"
                f"the message: \"{(full.get('Subject') or '')[:70]}\" from {full.get('FromEmail')}",
                _blocks_triage(store, full, full['MessageId']))
    else:
        section('1. triage', 'no message with a body on this machine yet - sync first', [])

    tid = task_id or next((t['TaskId'] for t in store.list_tasks() if store.list_messages(t['TaskId'])), None)
    if tid:
        section(f'2. the coding agent - opening prompt on {task_ref(tid)}',
                'typed into the CLI session as ONE line. Not a system/user pair: a session prompt.',
                _blocks_coding(store, tid))
    else:
        section('2. the coding agent', 'no task with messages on this machine yet', [])
    return '\n'.join(lines)
