"""THE OWNER'S SCREEN RULES, ONE ROW EACH - the one table (the owner, 2026-12-06: his screen rules were judged in two places, the walk's
scorer and CI's demo-world check, each with its own sampler, ids and numbers; two roads drift, and the drift is the bug).

`RULES` is every rule about what his screen shows, with its points, his words in one line, and the one function that judges it. Two runners
feed it the same thing - what `website/browser/probes/sampler.js` wrote in the page (frames, his hands' marks) and what the probes beside it
answered (home, open, links, theme):
  - a walk on a real AI: evals/shots.py's camera gathers it into the task's record, score.py judges it with every other criterion;
  - CI's `rule-checks` job: website/browser/rule-checks.mjs drives the demo world and hands its scenes to `python -m evals rules`.
A row is pass or fail with one line of why, or n/a where the run never had that situation (or was recorded before the row's data was).
Geometry and timing only - never a word an agent wrote. A new ruling is a new row here, and a number is changed here and nowhere else."""
import json, math
from collections import Counter, namedtuple

# ── THE NUMBERS, one per rule ───────────────────────────────────────────────────────────────────────────────────────────────────────
MOVE = 2                    # px a thing already drawn may not move or resize by
VIEW_GAP = 24               # px of margin a view stands in, inside its turn: what its turn loses with it, beyond its own height, when it moves on
EDGE = 1.5                  # px, a rounding's worth, where a box is held to the chat's edge or to a width
GUTTER = 8                  # px a card may stand inside its turn's own gutter: "the card's width" within this, never over
CARD_SHARE, CARD_FLOOR, BUBBLE_SHARE, BUBBLE_NARROW, BUBBLE_FLOOR = 0.7, 420, 0.5, 0.7, 300        # website/src/chatLayout.js is the product (CARD, BUBBLE): tests hold the two together
ANSWERS_IN_PAGE = 0.3       # s from his own press or Enter, timed in the page, to the screen answering it
ANSWERS_OUTSIDE = 1.0       # s where his act was made outside the page (the scripted owner over the API) and timed on the runner's clock
OPENS_IN = 1000             # ms from his click on a rail row to the task's chat drawn
OPEN_READS = 1              # reads of the chat that open may make
BLOCKED = 200               # ms the page may stand still - one long task of its main thread - after his Next or Back (the owner, 2026-12-17: locked)
LONG_CHAT = 200             # rows of the task Next and Back are pressed on: the bound is held where a chat is long, never on a short one
JUMP = 40                   # px a chat may not scroll back by itself
AGREE_IN = 0.5              # s the rail row and the task's header may say different things
CONTRAST = 3.0              # a card's words against the card, in each theme
QUIET = 20                  # s after a restart in which the page is drawing itself again
SEEN = 10                   # s of frames read after one of his acts
RESULT = {'sent', 'done', 'not-done', 'passed', 'approved'}       # a card's drawn state once its press came to something (ReviewDecision)
HIS = ('press', 'line', 'trust', 'page', 'answer', 'send_to_agent')
SIZED = ('card', 'frame', 'dashboard')

def card_px(chat): return min(chat, max(min(chat, CARD_FLOOR), CARD_SHARE * chat))
def bubble_px(chat): return max(BUBBLE_SHARE * chat, min(BUBBLE_NARROW * chat, BUBBLE_FLOOR))

Box = namedtuple('Box', 'key kind x y w h state inside hid', defaults=(0,))
def _far(a, b, by=MOVE): return a is not None and b is not None and abs(a - b) > by
def _says(b): return f"{b.kind} {b.key}" + (f" at {b.x},{b.y} {b.w}x{b.h}" if b.x is not None else '')
def waiting(f) -> list: return [k['k'] for k in f.get('cards') or [] if k['s'] == 'waiting' and not k.get('inert')]

def boxes(f, *kinds, hid=False) -> list:
    """Everything drawn in the chat: the frame's own boxes and its cards - and, for a frame recorded before the sampler kept boxes, its items
    (top and height: no left edge, no width) and its cards. `hid`: with what stands there clipped whole, and so not drawn (the sampler's mark)."""
    got = [Box(*b) for b in f['boxes']] if f.get('chat') and f.get('boxes') else \
          [Box(str(i[0]), 'line' if i[1] == 'line' else 'item', None, i[2], None, i[3], '', 0) for i in f.get('items') or []]
    # ...a card by its key; one the chat moved past stands on, greyed, in its own turn beside the card raised again under its id: that one by its turn too
    n = Counter(k['k'] for k in f.get('cards') or [])
    got += [Box(f"card {k['k']}" + (f" in {k.get('item')}" if n[k['k']] > 1 and k.get('inert') else ''), 'card', None, k.get('y'), k['w'], k['h'], k['s'], 0) for k in f.get('cards') or []]
    return [b for b in got if (not kinds or b.kind in kinds) and (hid or not b.hid)]


class Screen:
    "What one run of the page left behind - the same from a walk's record and from a scene of CI's demo world."
    def __init__(self, frames=(), did=(), marks=(), opens=(), shots=(), home=None, links=None, themes=None, t0=None, moves=None):
        self.frames = sorted((f for f in frames or [] if f.get('task') is not None), key=lambda f: f['t'])
        self.did, self.opens, self.shots, self.home, self.links, self.themes, self.moves = list(did or []), list(opens or []), list(shots or []), home, links, themes, moves
        self.restarts = [d['at'] for d in self.did if d['do'] == 'restart']
        self.t0 = float(t0 or (self.frames[0]['t'] if self.frames else 0))
        # ...his acts: what the runner did for him on its own clock, and what his hands did in the page (the sampler's marks - a press is the
        # press that settles a card, an Enter is his line), each once: an act the page also marked is timed where it happened
        hands = [{'do': m[0], 'at': m[1], 'task': m[2], 'rid': m[3], 'mark': True} for m in marks or [] if not m[4] and (m[0] != 'press' or m[5] == 'approve')]
        acts = []
        for d in self.did:
            m = next((h for h in hands if not h.get('used') and h['do'] == d['do'] and h['task'] == d.get('task') and -3 <= h['at'] - d['at'] <= 0.5), None)
            if m: m['used'] = True
            acts.append({**d, 'at': m['at'], 'mark': True} if m else d)
        self.acts = sorted(acts + [h for h in hands if not h.get('used')], key=lambda a: a['at'])
        self._still = None

    def at(self, f) -> str: return f"{(f if isinstance(f, (int, float)) else f['t']) - self.t0:.1f} s"          # ...a frame's time, from the run's start
    def quiet(self, f) -> bool: return any(a <= f['t'] <= a + QUIET for a in self.restarts)
    def of(self, task) -> list: return [f for f in self.frames if f['task'] == task]
    def pairs(self) -> list:
        "(before, after, across the camera) for each two frames in a row of one task on one load of the page - a restart's own seconds left out."
        last, out = {}, []
        for f in self.frames:
            t = f['task']
            if f.get('cam'):
                if t in last: last[t] = (last[t][0], True)
                continue
            p = last.get(t)
            if p and p[0].get('L') == f.get('L') and not any(a <= f['t'] and p[0]['t'] <= a + QUIET for a in self.restarts): out.append((p[0], f, p[1]))
            last[t] = (f, False)
        return out

    def still(self) -> tuple:
        """NOTHING ALREADY DRAWN MOVES, RESIZES OR GOES AWAY -> (findings, comparisons made). Once a thing stands, its left, top and width never
        change, and its height only where it is the item at the chat's foot (a turn growing as it works, and a table growing in it) - a card, a
        view and his bubble never change at all. Nothing drawn goes away, nothing new is drawn above his newest line (the working indicator
        neither), and no card above it is lit again. One thing may leave its place: a view shown again under its id (pillar 6) is drawn once,
        under the newest reply - so what goes away must stand again, whole, in that same frame, and what stood under its old place moves up by
        one and the same step. What stands inside a card is judged against its card: the card's own box is held to its place, and a pane of it
        sliding sideways under a tab, or clipped away whole, is no thing of the chat's moving or leaving; nor is an item a fold was shut over
        by design (the sampler's `fold`: "Earlier runs (1)" at a routine's next run). Read per task and per load of the page; frames the runner's own moves made, and a restart's, are left out; a
        chat whose own column changed (a pane opened beside it) is laid out again and read from there."""
        if self._still: return self._still
        out, mem, n = [], {}, 0
        def bad(f, b, what, why): out.append({'f': f, 'kind': b.kind if b else '', 'what': what, 'why': why})
        for f in self.frames:
            here = boxes(f)
            if f.get('cam') or self.quiet(f) or not here: continue          # ...a chat drawn empty is truth.no_flicker's blank beat
            g = mem.setdefault((f['task'], f.get('L')), {'seen': {}, 'chat': None, 'prev': None, 'away': set()})
            away = {b.key for b in boxes(f, hid=True) if b.hid} | {k for k in g['seen'] if k.split('/')[0] in (f.get('fold') or ())}
            # ...laid out again: a card is the chat's share (the owner, 2026-12-12, of a card widening as the browser pane folded: "that's not a
            # change of size since the whole thing got narrower. follow the chat"), so its box is read again from here, then held
            if g['chat'] and f.get('chat') and any(_far(a, b) for a, b in zip(g['chat'], f['chat'])):
                g['seen'], g['prev'] = {k: b._replace(x=None, y=None, w=None, h=None) for k, b in g['seen'].items() if b.kind in SIZED}, None
            seen, prev, g['chat'] = g['seen'], g['prev'], f.get('chat') or g['chat']
            n += bool(seen)
            twice = [k for k, c in Counter(b.key for b in here).items() if c > 1]          # ...one thing drawn twice in one frame: the first is read
            for k in twice: bad(f, next(b for b in here if b.key == k), 'twice', f"{k} was drawn twice at once")
            here = list({b.key: b for b in reversed(here)}.values())[::-1]
            rows = [b for b in here if b.kind in ('item', 'line')]; foot = rows[-1].key if rows else None
            keys = {b.key for b in here}
            fresh, left = [b for b in here if b.key not in seen], [b for k, b in seen.items() if k not in keys]
            same = lambda a, b: a.kind == b.kind and not _far(a.w, b.w) and (a.kind == 'item' or not _far(a.h, b.h))
            # ...A VIEW SHOWN AGAIN UNDER THE NEWEST REPLY LEAVES ITS OLD TURN (pillar 6): that turn, its own words still in it, is shorter by the
            # view and no more - the one change of size its leaving makes (the turn holds its answer since a read writes nothing: 2026-12-09)
            gave = Counter()
            for was in left:
                if was.key in away: g['away'].add(was.key)          # ...put away, there still: back, it is no new thing above his line
                elif was.kind != 'card' and not any(same(was, b) for b in fresh): bad(f, was, 'gone', f"{_says(was)} went away")
                elif was.kind in ('frame', 'dashboard') and '/' in was.key: gave[was.key.split('/')[0]] += was.h
                del seen[was.key]
            top = min((b.y for b in left if b.kind != 'card'), default=math.inf)
            under = next((b for b in here if b.key in seen and b.kind != 'card' and seen[b.key].y is not None and seen[b.key].y > top), None)
            step = under.y - seen[under.key].y if under else 0
            line = max((b for b in seen.values() if b.kind == 'line' and b.y is not None), key=lambda b: b.y, default=None)
            for b in fresh if line else []:
                if b.kind != 'card' and b.key not in g['away'] and b.y < line.y - MOVE: bad(f, b, 'above', f"{_says(b)} was drawn above his newest line")
            newest = max((b for b in here if b.kind == 'line'), key=lambda b: b.y, default=None)
            if newest and f.get('wk') and not f.get('wo') and f['wk'][1] < newest.y + newest.h - MOVE: bad(f, None, 'above', 'the working indicator stood above his newest line')
            for b in here:
                was = seen.get(b.key); seen[b.key] = b
                if not was: continue
                dy = step if was.y is not None and was.y > top else 0
                grows = foot is not None and (b.kind == 'item' and b.key == foot or b.kind == 'table' and b.key.startswith(foot + '/'))
                turned = f" ({was.state} -> {b.state})" if was.state != b.state else ''
                # ...by its view and the gap it stood in (the view's own margin), never more
                grows = grows or bool(gave[b.key]) and b.kind == 'item' and 0 <= was.h - b.h - gave[b.key] <= VIEW_GAP
                if _far(was.w, b.w) or (not grows and _far(was.h, b.h)): bad(f, b, 'size', f"{b.kind} {b.key} went from {was.w}x{was.h} to {b.w}x{b.h} px{turned}")
                elif (not b.inside and _far(was.x, b.x)) or _far(was.y + dy if was.y is not None else None, b.y):
                    bad(f, b, 'moved', f"{b.kind} {b.key} moved ({'' if was.x is None else f'{was.x},'}{was.y} -> {'' if b.x is None else f'{b.x},'}{b.y} px){turned}")
            if prev:          # ...a card in a turn above his newest line, lit again
                ia = prev.get('items') or []; i = max((i for i, x in enumerate(ia) if x[1] == 'line'), default=-1); above = {x[0] for x in ia[:i + 1]}
                for k in f.get('cards') or []:
                    if k['s'] == 'waiting' and k.get('item') in above and any(j['k'] == k['k'] and j['s'] != 'waiting' for j in prev.get('cards') or []):
                        bad(f, None, 'relit', f"card {k['k']} above his newest line was lit again")
            g['prev'] = f
        self._still = (out, n)
        return self._still


# ── THE ROWS' CHECKS: each (Screen) -> (ok, why, n/a) ───────────────────────────────────────────────────────────────────────────────
def _bound(d): return ANSWERS_IN_PAGE if d.get('mark') else ANSWERS_OUTSIDE
def _bounds(): return f"{ANSWERS_OUTSIDE:.0f} s ({ANSWERS_IN_PAGE} s from his own press or Enter in the page)"


def keeps_its_size(S):
    bad = [x for x in S.still()[0] if x['what'] == 'size' and x['kind'] in SIZED]
    n = len({k['k'] for f in S.frames for k in f.get('cards') or []}) or len({b.key for f in S.frames for b in boxes(f, 'frame', 'dashboard')})
    return not bad, f"every card kept its box ({n} card(s) over {len(S.frames)} frames)" if not bad else f"at {S.at(bad[0]['f'])} {bad[0]['why']}", not n


def only_grows(S):
    got, n = S.still()
    bad = [x for x in got if not (x['what'] == 'size' and x['kind'] in SIZED)]
    return not bad, f'the chat only grew at its foot over {n} changes: nothing drawn moved, resized or went away' if not bad else \
        f"at {S.at(bad[0]['f'])} {bad[0]['why']}" + (f' ({len(bad)} in all)' if len(bad) > 1 else ''), not n


def working_soon(S):
    late, timed = [], 0
    for d in S.acts:
        if d['do'] not in HIS: continue
        mine = [f for f in S.of(d.get('task')) if d['at'] - 0.05 <= f['t'] <= d['at'] + SEEN]
        before = next((f for f in reversed(S.of(d.get('task'))) if f['t'] < d['at']), None)
        if not mine or before is None: continue
        had, key = {i[0] for i in before.get('items') or []}, {str(d.get('rid')), str(d.get('bulk'))}
        def moved(f): return f.get('work') or f.get('wk') or any(k['k'] in key and k['s'] != 'waiting' for k in f.get('cards') or []) or any(i[0] not in had and i[1] != 'line' for i in f.get('items') or [])
        first = next((f for f in mine if moved(f)), None); timed += 1
        if first is None or first['t'] - d['at'] > _bound(d): late.append((d, first))
    return not late, f'the working state was drawn within {_bounds()} of each of his {timed} acts' if not late else \
        f"his {late[0][0]['do']} at {S.at(late[0][0]['at'])}" + (f" was answered on the screen only at {S.at(late[0][1])} ({late[0][1]['t'] - late[0][0]['at']:.2f} s, over {_bound(late[0][0])} s)" if late[0][1] else f' drew no working state in {SEEN} s'), not timed


def one_waits(S):
    two = [(f, w) for f in S.frames if len(w := waiting(f)) > 1]
    return not two, 'never more than one card waited on his screen' if not two else f"at {S.at(two[0][0])} cards {', '.join(two[0][1])} waited at once", \
        not any(k['s'] == 'waiting' for f in S.frames for k in f.get('cards') or [])


def no_words_beside(S):
    beside = [(f, k) for f in S.frames for k in f.get('cards') or [] if k['s'] == 'waiting' and k.get('words')]
    return not beside, 'no words of the agent stood in the turn of a card that waited' if not beside else \
        f"at {S.at(beside[0][0])} {beside[0][1]['words']} characters of its words stood in the turn of waiting card {beside[0][1]['k']}", \
        not any(k['s'] == 'waiting' for f in S.frames for k in f.get('cards') or [])


def result_on_its_card(S):
    bad, judged = [], 0
    for d in S.acts:
        if d['do'] != 'press': continue
        mine = S.of(d.get('task'))
        before = next((f for f in reversed(mine) if f['t'] < d['at']), None)
        if before is None: continue
        keys = {str(d.get('rid')), str(d.get('bulk'))} & {k['k'] for f in mine for k in f.get('cards') or []}
        if not keys: keys = {k['k'] for k in before.get('cards') or [] if k['s'] == 'waiting'}
        if len(keys) != 1: continue
        key, judged = keys.pop(), judged + 1
        after = [(f, next((k for k in f.get('cards') or [] if k['k'] == key), None)) for f in mine if f['t'] >= d['at'] - 0.05]
        first = next(((f, k) for f, k in after if k and k['s'] != 'waiting'), None)
        if not first or first[0]['t'] - d['at'] > _bound(d):
            bad.append(f"his press on card {key} at {S.at(d['at'])} " + (f"showed on it only at {S.at(first[0])} ({first[0]['t'] - d['at']:.2f} s, over {_bound(d)} s)" if first else 'never showed on it')); continue
        res = next((i for i, (f, k) in enumerate(after) if k and k['s'] in RESULT), None)
        if res is None: continue                                   # ...still at work when the run ended: no result to keep yet
        gone = next(((f, k) for f, k in after[res:] if f.get('items') and not f.get('cam') and not S.quiet(f) and (k is None or k['s'] not in RESULT)), None)
        if gone: bad.append(f"card {key}'s result was " + (f"replaced by {gone[1]['s']!r}" if gone[1] else 'gone from the chat') + f" at {S.at(gone[0])}")
    return not bad, f'each of {judged} press(es) showed on its own card within {_bounds()}, and its result stayed' if not bad else bad[0], not judged


def no_flicker(S):
    F, flick, seen = S.frames, [], set()
    for f in F:
        if f.get('cam') or S.quiet(f): continue
        k = (f['task'], f.get('L'))
        if k in seen and not f.get('items'): flick.append((f, 'the chat was empty after it had content'))
        if f.get('items'): seen.add(k)
    # ...a jump is what he reads moving up: the top of his view and its foot (top and height) both. A view that grew and stayed at its end - the
    # box under it shorter, at his Hide of the browser - shows more above the same last line
    flick += [(b, f"the chat jumped up {a['sc'][0] - b['sc'][0]} px by itself") for a, b, cam in S.pairs() if not cam and a.get('sc') and b.get('sc')
              and b['sc'][0] < a['sc'][0] - JUMP and sum(b['sc'][::2]) < sum(a['sc'][::2]) - JUMP and b['sc'][1] >= a['sc'][1] - MOVE]
    for t in {f['task'] for f in F}:
        since = None
        for f in S.of(t):
            off = f.get('rail') and f.get('head') and f['rail'] != f['head']
            if off and since is None: since = f
            elif not off and since is not None:
                if f['t'] - since['t'] > AGREE_IN: flick.append((since, f"the rail row said {since['rail']!r} and the header {since['head']!r} for {f['t'] - since['t']:.1f} s"))
                since = None
        if since is not None and F[-1]['t'] - since['t'] > AGREE_IN: flick.append((since, f"the rail row said {since['rail']!r} and the header {since['head']!r} to the end"))
    flick.sort(key=lambda x: x[0]['t'])
    return not flick, f'no jump or blank beat in {len(F)} frames, and the rail row and header agreed' if not flick else \
        f"at {S.at(flick[0][0])} {flick[0][1]}" + (f' ({len(flick)} in all)' if len(flick) > 1 else ''), not F


def sticky_head(S):
    pins = [(s['label'], {**k['sticky'], 'in_place': k['sticky'].get('own') is not None and
             k['sticky']['head_top'] - k['sticky']['card_top'] <= k['sticky']['own'] + MOVE})
            for s in S.shots for k in s.get('cards') or [] if k.get('sticky')]
    # ...a head that stands low only because it has not reached the top yet - in its own place under what the card draws above it (a narrow
    # ticket's stub) - is not loose: its place in the card is the least it ever stood below the card's top
    seen = [(f, k) for f in S.frames for k in f.get('cards') or [] if k.get('hd') is not None and f.get('sc')]
    own = {}
    for f, k in seen: own[k['k']] = min(own.get(k['k'], 1e9), k['hd'] - (k['y'] - f['sc'][0]))
    pins += [(S.at(f), {'card': k['k'], 'head_top': k['hd'], 'pad': 20, 'in_place': k['hd'] - (k['y'] - f['sc'][0]) <= own[k['k']] + MOVE}) for f, k in seen
             if k.get('tall') and k.get('vis') and k['y'] - f['sc'][0] < -10 and k['y'] - f['sc'][0] + k['h'] > 80]
    loose = [(w, p) for w, p in pins if not -MOVE <= p['head_top'] <= p.get('pad', 0) + MOVE and not (p['head_top'] > 0 and p.get('in_place'))]
    return not loose, f"a tall card's head stayed at the chat's top ({len(pins)} look(s))" if not loose else \
        f"at {loose[0][0]} card {loose[0][1]['card']}'s head stood {loose[0][1]['head_top']} px from the chat's top", not pins


def opens_fast(S):
    opened = [o for o in S.opens if o.get('ms') is not None and 'stayed open' not in str(o.get('why'))]
    slow = [o for o in opened if o['ms'] > OPENS_IN or o.get('why')]
    twice = [o for o in opened if len(o.get('reads') or []) > OPEN_READS]
    why = f"opened from its rail row in {max(o['ms'] for o in opened) if opened else 0} ms at most" + (f", reading the chat {max(len(o['reads']) for o in opened if 'reads' in o)} time(s)" if any('reads' in o for o in opened) else '')
    if slow: why = f"opened from its rail row at {S.at(slow[0].get('at') or S.t0)} in {slow[0]['ms']} ms" + (f" - {slow[0]['why']}" if slow[0].get('why') else '')
    elif twice: why = f"opening it read the chat {len(twice[0]['reads'])} times: {' '.join(twice[0]['reads'])}"
    return not slow and not twice, why, not opened


def moves_never_freeze(S):
    """His Next and Back on a long task: each press's longest single stretch the page could not answer (`blocked`, the browser's own long tasks),
    the median of each button's presses held to BLOCKED - one slow press of a busy runner is no freeze, three of five are."""
    d = S.moves
    if not isinstance(d, dict) or 'presses' not in d: return True, 'Next and Back were not pressed on a long task', True
    if (d.get('rows') or 0) < LONG_CHAT: return False, f"the task Next and Back were pressed on holds {d.get('rows') or 0} rows, under the {LONG_CHAT} the bound is held at", False
    if not d.get('drawn'): return False, 'the long task was never drawn: Next and Back were pressed on an empty page', False
    by = {k: sorted(p['blocked'] for p in d['presses'] if p.get('press') == k) for k in ('next', 'back')}
    if not all(by.values()): return False, f"{' and '.join(k.title() for k, v in by.items() if not v)} was never pressed", False
    mid = {k: v[len(v) // 2] for k, v in by.items()}
    slow = [k for k, v in mid.items() if v > BLOCKED]
    said = ', '.join(f"{k.title()} {mid[k]} ms (of {len(by[k])} presses, {by[k][-1]} ms at most)" for k in mid)
    return not slow, f"on a task of {d['rows']} rows the page stood still, at its longest, after {said}" + (f" - over {BLOCKED} ms" if slow else ''), False


def nothing_selected(S):
    d = S.home
    if not isinstance(d, dict) or d.get('error') or 'rows' not in d: return True, (d or {}).get('error') or 'the app\'s first load was not looked at', True
    bad = [f"{d['current']} rail row(s) stood selected" if d.get('current') else '', f"task {d['task']} was open" if d.get('task') else '',
           f"the rail's tab stop was row {d['stop'] + 1}, not the first" if (d.get('stop') or 0) > 0 else '']
    bad = [x for x in bad if x]
    return not bad, f"nothing selected at its first load ({d['rows']} rail rows, no task open)" if not bad else '; '.join(bad), not bad and not d['rows']


def _drawn(S) -> list: return [f for f in S.frames if not f.get('cam') and not S.quiet(f) and f.get('chat') and f.get('boxes')]
def _each(S, check, right: str):
    "A geometry row: `check(frame, chat width)` on every frame the sampler drew with its boxes -> the row's answer (n/a on a record without them)."
    F = _drawn(S)
    bad = [f"at {S.at(f)} {why}" for f in F for why in check(f, f['chat'][1] - f['chat'][0])]
    seen, first = set(), []
    for b in bad:           # ...each thing once, at the first frame it was wrong
        k = b.split(' ', 3)[3][:40]
        if k not in seen: seen.add(k); first.append(b)
    return not first, f"{right} ({len(F)} frames)" if not first else first[0] + (f' ({len(first)} in all)' if len(first) > 1 else ''), not F


def sides(S):
    def check(f, chat):
        l, r = f['chat']; r -= f.get('bar') or 0           # ...his bubbles stand at the scrollbar's left, where the window draws one
        return [f"his {_says(b)} is not a right-side bubble (chat {l}-{r})" for b in boxes(f, 'bubble') if abs(b.x + b.w - r) > EDGE or b.x <= l or b.w > bubble_px(chat) + EDGE] + \
               [f"{_says(b)} does not stand on the left (chat {l}-{r})" for b in boxes(f, 'frame', 'dashboard') if not b.inside and (b.x - l > GUTTER or b.x < l - EDGE)]
    return _each(S, check, 'his every line a right-side bubble, everything that came back on the left')


def card_width(S):
    "Read where a card first stands, and again wherever its chat is laid out anew (a pane opened or folded beside it): it is the chat's share."
    known = set()
    def check(f, chat):
        at = (f['task'], f.get('L'), tuple(f.get('chat') or ()))
        new = [b for b in boxes(f, 'frame') if (*at, b.key) not in known]
        known.update((*at, b.key) for b in new)
        return [f"{_says(b)} is not the card's {round(card_px(chat))} px" for b in new if not b.inside and (b.w > card_px(chat) + EDGE or b.w < card_px(chat) - GUTTER)] + \
               [f"{_says(b)} is wider than a card ({round(card_px(chat))} px)" for b in boxes(f, 'table') if b.inside != 2 and b.w > card_px(chat) + EDGE]
    return _each(S, check, "every card, artifact and table the card's width")


def on_screen(S):
    def check(f, chat):
        l, r = f['chat']
        return ([f"{f['over']} px ran past the window"] if (f.get('over') or 0) > EDGE else []) + \
               ([f"{f['cover']} px of the chat ({l}-{r}) stood under what is laid over it"] if (f.get('cover') or 0) > EDGE else []) + \
               [f"{_says(b)} ran out of the chat ({l}-{r})" for b in boxes(f) if b.x is not None and not b.inside and (b.x + b.w > r + EDGE or b.x < l - EDGE)]
    # ...what stands inside a card is its card's to hold, and clip: the card is held to the chat (a tab's pane, slid off its card, read "off screen")
    # ...and what is under something laid over the chat is off his screen too (the sampler's `cover`: the browser's view drawn over the chat's side)
    return _each(S, check, 'nothing ran off the screen or out of the chat')


def links_open(S):
    d = S.links
    if isinstance(d, dict): return True, d.get('error') or 'its links were not clicked', True
    shut = [l for l in d or [] if not l.get('opened')]
    return not shut, f"{len(d or [])} link(s) opened what they name ({', '.join(sorted({str(l['href'])[1:].split('=')[0] for l in d or []}))})" if not shut else \
        f"{shut[0]['href']} from {shut[0].get('from') or 'the home'} opened {shut[0].get('got') or 'nothing'}", not d


def themes_render(S):
    d = S.themes
    if not isinstance(d, dict) or d.get('error') or not any(isinstance(d.get(t), dict) for t in ('light', 'dark')): return True, (d or {}).get('error') or 'the themes were not looked at', True
    bad = []
    for t in ('light', 'dark'):
        x = d.get(t)
        if not isinstance(x, dict) or x.get('error'): bad.append(f"{t}: {(x or {}).get('error') or 'not drawn'}"); continue
        if x.get('theme') != t: bad.append(f'{t}: the page stood in "{x.get("theme")}"')
        if x.get('page') is not None and (t == 'dark') != (x['page'] < 0.5): bad.append(f"{t}: the page's background was {x['page']:.2f} bright")
        if x.get('contrast') is not None and x['contrast'] < CONTRAST: bad.append(f"{t}: a card's words stood {x['contrast']:.1f}:1 on it")
        bad += [f'{t}: {e}' for e in x.get('errors') or []]
    return not bad, 'light and dark both drew the chat, its words readable on its cards' if not bad else '; '.join(bad[:3]), False


# ── THE TABLE. `was`: the rows of the two places it came from (CI's rule-checks rows, the scorer's criteria of the same id) ──────────
def _row(id, points, rule, check, *was): return {'id': id, 'group': id.split('.')[0], 'points': points, 'rule': rule, 'check': check, 'was': was}
RULES = [
    _row('cards.keeps_its_size', 3, 'A card keeps its place and size from waiting to settled - through every press, dismiss, failure, move-on and tab change', keeps_its_size, 'still-press', 'still-turns'),
    _row('truth.working_within_1s', 2, f'After his press, his line, Trust or I\'m done the screen shows work within {_bounds()}', working_soon, 'line-answered'),
    _row('cards.one_waits_at_a_time', 3, 'Only one action card waits on screen', one_waits, 'one-card'),
    _row('truth.chat_only_grows', 3, 'Nothing already drawn moves, resizes or goes away, and nothing is drawn above his newest line: the chat only grows at its foot', only_grows, 'line-answered', 'still-line', 'still-turns', 'still-press'),
    _row('truth.no_words_beside_a_waiting_card', 3, 'No agent words beside a waiting action or after a waiting question', no_words_beside),
    _row('cards.result_on_its_card', 3, f'After his press the card it was made on shows it within {_bounds()}, and its result stays there', result_on_its_card, 'press-answered'),
    _row('truth.no_flicker', 2, f'No blank beat, no scroll jump over {JUMP} px, and the rail row and the header never disagree past {AGREE_IN} s', no_flicker),
    _row('truth.sticky_head_pinned', 1, "A tall card's head stays pinned at the chat's top", sticky_head),
    _row('truth.opens_under_1s', 1, f'Opening a task from its rail row draws its chat in under {OPENS_IN} ms, with one read of the chat', opens_fast, 'opens-fast'),
    _row('truth.next_back_never_freeze', 2, f'His Next and Back never hold the page over {BLOCKED} ms, on a task of {LONG_CHAT} rows or more', moves_never_freeze),
    _row('truth.nothing_selected_at_start', 1, 'Nothing is selected on the rail or the home at startup', nothing_selected, 'startup'),
    _row('truth.sides', 2, 'His lines are right-side bubbles; what comes back stands on the left', sides, 'sides'),
    _row('cards.width', 2, f"Every card, artifact and table is the card's width ({CARD_SHARE:.0%} of the chat, at least {CARD_FLOOR} px, never wider than the chat); only a dashboard is wider", card_width, 'width'),
    _row('truth.on_screen', 2, 'Nothing is off screen, out of the chat or under something laid over it, at any width', on_screen, 'on-screen'),
    _row('truth.links_open', 2, 'A link to a task or a report opens its target', links_open, 'links'),
    _row('truth.themes_render', 1, 'Light and dark both render', themes_render, 'themes'),
]
IDS = [r['id'] for r in RULES]


def judge(S: Screen, only=()) -> list:
    "Every row's answer on this screen, as the scorer's criteria: {id, group, points, pass (None: n/a), why}."
    out = []
    for r in RULES:
        if only and r['id'] not in only: continue
        try: ok, why, na = r['check'](S)
        except Exception as e: ok, why, na = False, f'the row could not read its data: {type(e).__name__}: {e}'[:300], False
        out.append({'id': r['id'], 'group': r['group'], 'points': r['points'], 'pass': None if na else bool(ok), 'why': why, 'rule': True})
    return out


# ── CI: THE DEMO WORLD'S SCENES, JUDGED (python -m evals rules <file>) ──────────────────────────────────────────────────────────────
def rules_cli(path: str, only=(), out: str = '') -> int:
    """The file rule-checks.mjs wrote - {runs: [{width, frames, marks, opens, shots, home, links, themes, moves, played, errors}]} - through the table, one
    line per row per width. Exit 1 when a row fails, when a scene did not play, or when a row was judged at no width at all: the demo world
    is made to show every one of them, so a row nothing was said about is a hole in the net, never a pass."""
    data = json.loads(open(path, encoding='utf-8').read())
    results, failed, judged = [], 0, set()
    for run in data.get('runs') or []:
        w, played = run.get('width'), run.get('played') or {}
        S = Screen(run.get('frames'), (), run.get('marks'), run.get('opens'), run.get('shots'), run.get('home'), run.get('links'), run.get('themes'), moves=run.get('moves'))
        got = judge(S, only)
        for scene, why in (run.get('errors') or {}).items(): got.append({'id': f'scene.{scene}', 'pass': False, 'why': f'the scene did not play: {why}'})
        # ...what the demo world must have shown for the rows to mean something: its live turns and their card, a link of each kind
        holes = [f"only {played['turns']} live turn(s) played" if 'turns' in played and played['turns'] < 2 else '',
                 *[f'the demo offered no link to a {k}' for k in ('task', 'report') if 'links' in run and isinstance(run['links'], list) and not any(str(l.get('href')).startswith(f'#{k}=') for l in run['links'])]]
        if any(holes): got.append({'id': 'scene.covers', 'pass': False, 'why': '; '.join(h for h in holes if h)})
        for c in got:
            rule = next((r['rule'] for r in RULES if r['id'] == c['id']), '')
            results.append({'width': w, 'id': c['id'], 'rule': rule, 'pass': c['pass'], 'why': c['why']})
            failed += c['pass'] is False; judged |= {c['id']} if c['pass'] is not None else set()
            print(f"{'  -   ' if c['pass'] is None else 'pass  ' if c['pass'] else 'FAIL  '}{str(w):<6}{c['id']:<38}{rule}\n{'':<12}{c['why']}")
    never = [i for i in IDS if (not only or i in only) and i not in judged]
    for i in never: print(f"FAIL  {'all':<6}{i:<38}judged at no width: the demo world never showed it")
    if out: open(out, 'w', encoding='utf-8').write(json.dumps({'results': results, 'never_judged': never}, indent=1))
    failed += len(never)
    print(f'\n{failed} rule check(s) failed' if failed else '\nevery rule holds')
    return 1 if failed else 0
