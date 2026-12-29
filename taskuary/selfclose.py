"""The few lines every agent's tools share about its cards and its words, and the owner's mark on a task he opened to work in.

There used to be an ending here: the agent ran `taskuary --done "<one line>"` and the task wrapped itself up. It is gone (the
owner, 2026-12-12: "agents don't close tasks anymore ... not have that at all and agent should give summary what it did"). The
turn ends when its agent stops, its last words its answer; the task's state is read from facts (taskstate), and closing it is
his Mark done.
"""
import json, re
from . import shipped

# A task the owner opened to WORK IN, rather than to have worked FOR them: set by claim() the moment the OWNER opens a session
# on a task - by any door - and never by the router. It keeps the task off the sweep's loose ends (sweep.kept_open: the owner,
# 2026-10-29, "it's not stale, it's what I want to leave it open").
STAY_TAG = 'stay:open'


def unclaim(store, tid: int, actor: str = 'owner') -> None:
    "The owner closed the task they had opened a session on: the mark comes off."
    t = store.get_task(tid)
    if not t or not stays_open(store, tid): return
    tags = [x.strip() for x in str(t.get('Tags') or '').replace(' ', ',').split(',') if x.strip() and x.strip() != STAY_TAG]
    store.update_task(tid, {'Tags': ','.join(tags)}, actor)


def claim(store, tid: int, actor: str = 'owner') -> bool:
    """The owner is opening a session on this task: mark it his. True when the mark was just set. A router/agent opening
    leaves the task as it is."""
    if actor != 'owner' or not tid or stays_open(store, tid): return False
    t = store.get_task(tid)
    if not t: return False
    tags = [x.strip() for x in str(t.get('Tags') or '').replace(' ', ',').split(',') if x.strip()]
    store.update_task(tid, {'Tags': ','.join(tags + [STAY_TAG])}, actor)
    store.audit('task', tid, 'stay_open', actor, detail={'why': 'the owner opened a session on it'})
    return True


def stays_open(store, tid: int) -> bool:
    "Did the owner open this one to sit in?"
    tags = str((store.get_task(tid) or {}).get('Tags') or '')
    return STAY_TAG in [t.strip() for t in tags.replace(',', ' ').split()]


# ── the general chat's version of the same thing ────────────────────────────────────────


# ...SAID ONCE (the agent walk, 2026-11-10): each draft stood twice - its subject and body quoted in the answer, over the card that showed the
# same words - and the owner, 2026-11-10: a replaced reply was quoted whole, with its scratch folder's path under it. One sentence, read
# from the guide every general turn carries (owner_closes_line) and from the draft tools' own answer (agenttools.propose_reply/propose_email)
# ...ONE DUTY LINE (the owner's rule 8, 2026-11-11: the agent talks like a person helping - "no repeating what the card says"): it was told
# to say what it set up and for whom, and said that over a card that says it - then "it waits for your Send", "nothing has been sent". What
# the card shows is never said; the agent adds only what the card cannot
CARD_SAID = 'It stands as its card, waiting for his press; nothing went.'
# ...AND THE FILES IT CARRIES ARE SAID FROM THE CARD, NEVER CLAIMED (walk 30, C: told "the card shows ... the file it carries", an agent whose
# letter said "the signed slip attached" raised it with no file at all, and nothing it heard said so)
def carries(files) -> str:
    names = [str(f.get('name') or '') for f in files or [] if isinstance(f, dict) and f.get('name')]
    return f"It carries {', '.join(names)}." if names else 'It carries no file.'
# ...AND A ROUTINE'S OWN EMAIL IS NO CARD (slots.routine_sends, the owner 2026-11-17: "routines should send on their own too"): it went at
# once, and its agent was told the card "shows ... that it waits and that nothing went" - so it said nothing went (the tools stress round)
def card_said(out: dict, files=()) -> str:
    "How a draft that stood is spoken of, on every road (the draft tools, `taskuary --draft`): sent at once, failed to go, or its card - with the files it carries."
    if out.get('sent'): return "It went at once - a routine's email to what its owner saved into it is sent without a press, so there is no card."
    if out.get('send_error'): return f"It did not go ({out['send_error']}), so it stands for the owner's Send. {CARD_SAID} {carries(files)}"
    return f'{CARD_SAID} {carries(files)}'
# ...AND A STEP TASKUARY HELD IS A CARD TOO (the real-CLI walks, 2026-11-12: "The delete of old-export.csv is waiting for your approval",
# over the card that says so; "still waiting for your Approve" the turn after): every hold's answer to its agent ends on this one tail
# ...THE ONE WAY AN AGENT ASKS HIS YES (the owner, 2026-11-23: "Ask them to approve by using action cards. That's it." - 26 orders to stop, end
# the turn or never ask had piled up, one per bug, and an agent he had told twice to post stopped on "Awaiting final approval"): the card is
# the ask, and the job goes on - every gate's refusal ends with this, and nothing else tells an agent to stop
CARD_TAIL = 'It is an action card on this task now, the owner\'s to press.'
# THE ONE SENTENCE AN AGENT IS TOLD (the owner, 2026-11-23: "code should never tell an agent what to do ... don't bother users unless we need
# them for approval to send email, login to something") - and the second beside it ("for everyone, in the agents' instructions"): what reads
# faster as a picture is shown as one, compact, in the flow of the chat. Everything else an agent gets is context and tools.
# ...AND THEY ARE HIS FILE (the owner, 2026-11-23): AGENTS.md under About you -> Docs, shipped as templates/agents.md, read by every agent on
# every AI at its next turn (guidance). Kept short by the Docs meter (doclimits, AGENTS_CHARS) so it never grows back into a rulebook. Only
# security stays in code, outside his text: the fence (terminal.FENCE_LINE), SECRET_LINE below, and the gates.
# WHAT A PULL REQUEST IS FOR IS IN IT (the owner, 2026-12-27: "it should be on the card or in a file we can see not hidden in the code"): with no goal,
# only how to report, its agent reported and stopped
AGENTS_DOC, AGENTS_CHARS = 'agents', 1900      # ...room for that and a paragraph of his own, still a few
def flat(t: str) -> str:
    "The text as a session receives it, docMeter.flatten line for line: headings unmarked, blank lines dropped, one space between everything"
    ls = [re.sub(r'^[ #*-]+|[ #*-]+$', '', l).strip() if re.match(r'\s*#', l) else l.strip() for l in str(t or '').splitlines() if l.strip()]
    return ' '.join(' '.join(ls).split())
ONE_SENTENCE = flat(shipped.text(AGENTS_DOC))      # the shipped text
def guidance(store) -> str:
    "What every agent is told about how to work: AGENTS.md as the owner keeps it, cut at AGENTS_CHARS - the shipped text when it is empty, never none"
    return flat(store.doc(AGENTS_DOC) or '')[:AGENTS_CHARS].strip() or ONE_SENTENCE
# ...and the one rule beside it, which is security: a secret found in his files goes out only on his press (the walk, 2026-11-04)
SECRET_LINE = "Your answer, steps and summary are shown and kept in logs; a login or secret from the owner's files is kept out of them, in only the draft that needs it."
# WHAT IT MAKES FOR HIM TO LOOK AT, IT SHOWS (the owner, 2026-11-15): ONE sentence, in the show tool's own words (agenttools)
SHOW_WHAT = 'A file only saved is not in front of the owner; a shown one is.'


# A TURN STORED AS ONE CALL'S RAW OBJECT (until 2026-11-13 a quick answer was one JSON object, and a few were filed whole, fenced or cut
# short - the owner, 2026-11-03): a database still holds them, and they read back as the report they hold wherever the chat is read
RAW = re.compile(r'^\s*(?:```(?:json)?\s*)?\{\s*"(?:report|draft|question|done|escalate|why)"\s*:', re.I)
def is_raw(text) -> bool: return bool(RAW.match(str(text or '')))

_REPORT = re.compile(r'"report"\s*:\s*"((?:[^"\\]|\\.)*)', re.S)
def report_of(text) -> str:
    "The report a raw stored answer holds - or the text as it is, when it is not one."
    t = str(text or '')
    if not is_raw(t): return t
    body = re.sub(r'^\s*```(?:json)?\s*|\s*```\s*$', '', t)
    try: d = json.loads(body)
    except ValueError: d = None
    if isinstance(d, dict) and d.get('report'): return str(d['report']).strip()
    m = _REPORT.search(body)                       # cut short: the report as far as it got, its last escape whole or dropped
    if not m: return ''
    try: return json.loads('"' + re.sub(r'\\u?[0-9a-fA-F]{0,3}$|\\$', '', m.group(1)) + '"').strip()
    except ValueError: return m.group(1).replace('\\n', '\n').strip()


