"""THE RAIL'S RULES, read from lanes.json - the same file the page reads (website/src/lanes.js). Which section a row is in, what
counts as on you, what each kind of row is called: each was a hand-kept tuple in three to eight places (funnel, welcome,
processing_unread, remote_assistant, concierge, assistant, and the page's copies of each) and they had drifted - the opener
counted waiting-on-them as on you and the greeting did not, the header's "on you" left out the lane worded "on you". It
imports nothing of the package but processing_order (which imports nothing): funnel, welcome and processing_unread all read it,
and it must never pull one into another."""
import json
from pathlib import Path

from .processing_order import attention_band

VOCAB = json.loads(Path(__file__).with_name('lanes.json').read_text(encoding='utf-8'))
LANE = {l['key']: l for l in VOCAB['lanes']}
SECTIONS = tuple(VOCAB['sections'])
SECTION = {s['key']: s for s in SECTIONS}
LEVEL_ORDER = tuple(s['key'] for s in SECTIONS)
SECTION_WORDS = {s['key']: s['word'] for s in SECTIONS}
LEVEL_OF_BAND = {s['band']: s['key'] for s in SECTIONS if s['band']}
# URGENT IS A SHADE, NOT A SECTION (the owner, 2026-10-22): its band is drawn in Tasks, at its arrival place
URGENT = VOCAB['urgent']
LEVEL_OF_BAND[URGENT['band']] = URGENT['section']
ALERT_MIN = URGENT['minutes']
ON_YOU_SECTIONS = tuple(s['key'] for s in SECTIONS if s.get('on_you'))
TO_READ_SECTIONS = tuple(s['key'] for s in SECTIONS if s.get('to_read'))
# blocked on the owner's answer or yes: what leads the walk, and what a new walk raises again
WAITS = tuple(k for k, l in LANE.items() if l.get('waits'))
# the owner's move on the rail - Tasks by its lane - which Next leaves on the rail rather than dropping
OWNER_LANES = tuple(k for k, l in LANE.items() if l.get('section') == 'task')
KIND = VOCAB['item_kinds']
MAIL_KINDS = tuple(k for k, v in KIND.items() if v.get('mail'))
AGENT_KINDS = tuple(k for k, v in KIND.items() if v.get('agent'))
AGENT_CARD_LANES = {'blocked', 'stopped', 'queued', 'working', 'saved'}


def agent_card(row):
    return row.get('lane') in AGENT_CARD_LANES or row.get('kind') in AGENT_KINDS


IDEA = VOCAB['idea_kinds']
# EVERY STATE'S WORD, once - a lane's, a kind's that overrides it, or a closed row's (lanes.json `states`): "agent finished" or "ready
# to send" is read here, never retyped where a sentence needs it (the cleanup round, 2026-10-18)
WORD = {r['key']: r['word'] for g in ('lanes', 'kinds', 'states') for r in VOCAB[g]}
def word(key: str) -> str: return WORD.get(key, '')
MARK = {r['key']: r.get('mark') or '' for g in ('lanes', 'kinds', 'states') for r in VOCAB[g]}     # ...and its emoji
# ...and its sentence, which the page's header chip shows as its hover: a row's line that says the same state reads it here (funnel)
HINT = {r['key']: r.get('hint') or '' for g in ('lanes', 'kinds', 'states') for r in VOCAB[g]}
def hint(key: str) -> str: return HINT.get(key, '')


def lane_section(lane) -> str: return (LANE.get(lane) or {}).get('section') or 'task'   # a lane this build does not know is work, never buried


def not_yet(item: dict) -> bool:
    """A meeting on the timeline with nothing to say about it YET: it enters at ALERT_MIN, with its notification (2026-11-09)."""
    if item.get('kind') != 'meeting': return False
    if 'calendar_ready' in item: return not item['calendar_ready']
    return item.get('mins') is not None and item['mins'] > ALERT_MIN


def band_of(item: dict) -> int:
    """The attention band (processing_order.attention_band) of a row, from its lane's entry. The server stamps it as order_band;
    a row that came without one (an old persisted card) gets the same answer here, not a second table's."""
    lane, kind = item.get('lane'), item.get('kind')
    if kind == 'meeting': return attention_band(urgent=not not_yet(item), actionable=True)
    l, sec = LANE.get(lane) or {}, lane_section(lane)
    # a task an agent FINISHED stays in Tasks, in its task lane at its arrival place, until it is read - Next reads it and it leaves (the
    # owner, 2026-11-02; it was under Reports from 2026-10-30); an unjudged row the retry gave up on is nobody's to judge now, so it is the owner's
    return attention_band(urgent=bool(l.get('urgent') or (l.get('urgent_request') and item.get('urgent_request'))),
                          owner_wait=bool(l.get('waits')),
                          actionable=sec == 'task' or (lane == 'unjudged' and bool(item.get('held'))),
                          result=sec == 'reports')


def stamped_band(item: dict) -> int:
    band = item.get('order_band')
    # ...a stamp from before working agents joined Tasks (band 5, "Agents working") is read again, never taken as fyi
    return band if isinstance(band, int) and 1 <= band <= 4 else band_of(item)


def is_urgent(item: dict) -> bool:
    """URGENT - a meeting inside ALERT_MIN, an ask triage called urgent, an escalated sender: no section of its own (the owner,
    2026-10-22), it sits in Tasks at its arrival place, shaded, and Next walks it in its place (railwalk.line). lanes.js isUrgent."""
    return stamped_band(item) == URGENT['band']


def level_of(item: dict) -> str:
    """The rail section a row is drawn in - website/src/lanes.js levelOf is the same rule, and tests/fixtures/rail_levels.json
    holds both to the same answers."""
    band = stamped_band(item)
    # A GOAL is one row and never gone - and it STAYS IN TASKS (the owner, 2026-10-22): it moved to For later once Next walked past it
    # or it had no news (spec 2026-10-12), and the rail-order rule wins - a row moves only by leaving its section. Its news decides
    # whether the walk brings it back as yours (processing_unread `back`), never its section; Remind me puts it For later like any task.
    # FOR LATER IS WHAT YOU PUT THERE WITH A DATE - Remind me - never a card merely shown (the owner, 2026-10-08: "it moved 1003
    # automatically to later?"), and no longer Next either: Next moves the walk on and the task stays in Tasks, where it was
    # (the owner, 2026-10-21). The walk never skips it: Next is the row below, whatever was shown (2026-10-30).
    # WATCHING (the owner, 2026-11-01): a task that is not theirs, kept open with Watch it while somebody else handles it - its own small
    # group at the foot of Tasks, back in Tasks when its thread moves or after a quiet week (watch.py) - and WALKED after Tasks (the owner,
    # 2026-11-02: Watch it "should keep it on the walk"; railwalk.line)
    if band in (1, 2) and item.get('watching'): return 'watching'
    if band in (1, 2) and item.get('deferred'): return 'later'      # ...an urgent row too: Remind me puts it away like any task
    if band == 4 and item.get('kind') == 'idea': return 'ideas'
    return LEVEL_OF_BAND.get(band, 'fyi')


def waits_on_you(item: dict) -> bool: return bool((LANE.get(item.get('lane')) or {}).get('waits'))


# A STATE THAT IS NOT HIS MOVE (lanes.json `on_you: false` on a lane, a kind or a state): waiting on them, an agent working, trying again, his
# answer given, closed - every other state of a task is his
NOT_ON_YOU = {r['key'] for g in ('lanes', 'kinds', 'states') for r in VOCAB[g] if r.get('on_you') is False}
def key_on_you(key: str) -> bool: return bool(key) and key not in NOT_ON_YOU


def on_you(item: dict, level: str = None) -> bool:
    """ON YOU, the one answer the opener's headline, the greeting, the header and the census all give: drawn under Tasks, and its state
    the owner's move - its task's (State.on_you, taskstate.status) where it has one, else its lane's. Waiting on THEM, or an agent working,
    sits under Tasks as the owner's task, but it is on somebody else."""
    if item.get('settling'): return False
    st = item.get('State') or {}
    return (level or level_of(item)) in ON_YOU_SECTIONS and (st['on_you'] if 'on_you' in st else item.get('lane') not in NOT_ON_YOU)


def census(items) -> dict:
    """ONE COUNT FOR EVERY SURFACE (the design, phase A): "N on you", the end of the walk and the rail's Tasks heading each counted their
    own way, and 12 sat beside 13 (the 2026-10-22 UX walk). {'tasks': rows drawn under Tasks, 'on_you': those that are the owner's move,
    'to_read': rows to read} - lanes.js census is the same rule."""
    live = [i for i in items or [] if not i.get('settling')]
    lv = [(i, level_of(i)) for i in live]
    return {'tasks': sum(1 for _i, l in lv if l == 'task'), 'on_you': sum(1 for i, l in lv if on_you(i, l)),
            'to_read': sum(1 for i, l in lv if to_read(i, l))}


def to_read(item: dict, level: str = None) -> bool:
    return not item.get('settling') and (level or level_of(item)) in TO_READ_SECTIONS


def is_mail(item: dict) -> bool: return item.get('kind') in MAIL_KINDS


def kind_says(kind, n: int) -> str:
    """'2 drafts to approve' - a kind counted in the owner's words, never its internal name."""
    k = KIND.get(str(kind or '')) or KIND['other']
    return f"{n} {k['one' if n == 1 else 'many']}"


def idea_word(kind) -> str: return (IDEA.get(str(kind or '')) or IDEA['idea'])['word']
def idea_section(kind) -> str: return (IDEA.get(str(kind or '')) or IDEA['idea'])['section']
def idea_counted(kind) -> str: return (IDEA.get(str(kind or '')) or IDEA['idea'])['counted']
