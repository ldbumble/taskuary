"""HIS PRESS ON "POST VIA THE BROWSER" IS THE SITE'S OWN POST, DONE ON ITS CARD (locked rule 1: "that one press is his yes for the site's own
Post of exactly those words"; rule 2: "His press does the act on the card where it can ... What cannot finish on the card moves on at once").
His live app, 2026-12-02: the press handed a Reddit post to its agent, which handed it back to him as a sign-in, then pressed the composer's
Video button for its Post, then asked his Approve a second time.

Taskuary opens the network's own composer (its post action's `compose` page in the catalogue) and reads it by its structure alone
(signin.COMPOSER, the one script every road reads a composer with): writes exactly the card's words in its words box and its title in the box
the page's structure makes the title, gives it the card's picture through its file box, and presses the one control that sends it - a form's
submit control, or on a page with no form the one control the words turned on - never a control's words. It is "posted" only once the words
left the composer and a post carrying them appeared that was not there before (SEEN); sent and not yet seen, its agent checks it
(cardqueue.unfinished). Not signed in: the sign-in is his step on that same card, and the post goes on by itself once it is past (resume).
Anything else moves on to the agent at once with what is left (hand_post)."""
import json, threading, time
from loguru import logger

from . import browserview, cardqueue as cq, signin
from .say import said
from .signin import COMPOSER, DEEP, SignInError

SEND_WAIT = 30.0                # a picture the site still uploads keeps its send greyed this long at most
WENT_WAIT = 25.0                # the page after its send: its words gone from the composer
PICK = "((title) => { " + COMPOSER + r"""
  deepAll('[data-tq-post]').forEach((e) => e.removeAttribute('data-tq-post'));
  const w = wordsBox(); if (!w) return { words: false };
  const t = title ? titleBox(w) : null;
  w.setAttribute('data-tq-post', 'words'); if (t) t.setAttribute('data-tq-post', 'title');
  return { words: true, title: !!t }; })"""
FOCUS = "((k) => { " + DEEP + r""" const e = deepAll('[data-tq-post="' + k + '"]')[0]; if (!e) return false;
  e.scrollIntoView({ block: 'center' }); e.focus();
  if (e.isContentEditable) { const r = document.createRange(); r.selectNodeContents(e); const s = getSelection(); s.removeAllRanges(); s.addRange(r); }
  else { try { e.select(); } catch (_) {} } return true; })"""
READ = "((k) => { " + DEEP + r""" const e = deepAll('[data-tq-post="' + k + '"]')[0]; return e ? String(e.isContentEditable ? e.innerText : e.value) : null; })"""
_WORDS = " const w = deepAll('[data-tq-post=\"words\"]')[0];"
FILE_BOX = "(() => { " + COMPOSER + _WORDS + " return w ? fileBox(w) : null; })()"
FILES = "(() => { " + COMPOSER + _WORDS + " const f = w && fileBox(w); return f ? f.files.length : 0; })()"
# ...the composer's send controls as they stand, each marked once, so a read before the words and one after name the same control (pick)
SENDS = "(() => { " + COMPOSER + _WORDS + r""" if (!w) return { form: false, list: [] };
  const s = sendsOf(w); let n = deepAll('[data-tq-send]').length;
  return { form: s.form, list: s.list.map((b) => { if (!b.hasAttribute('data-tq-send')) b.setAttribute('data-tq-send', String(n++));
    return { i: b.getAttribute('data-tq-send'), off: !!b.disabled || b.getAttribute('aria-disabled') === 'true' }; }) }; })()"""
AT = "((i) => { " + DEEP + r""" const b = deepAll('[data-tq-send="' + i + '"]')[0]; if (!b) return null;
  b.scrollIntoView({ block: 'center' }); const r = b.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; })"""
# ...AND WHAT CAME OF IT, BY THE PAGE'S STRUCTURE (the code judge, 2026-12-02: "posted" was the body holding the words' first 80 characters, its
# link any change of address): before the press every element already carrying the words is marked (MARK); after it, whether a box still holds
# them, and the first post carrying them that is new - its own permalink, else none
_HELD = r""" const boxes = deepAll('textarea, input, [contenteditable]').filter((e) => e.isConnected && !(e.parentElement && e.parentElement.isContentEditable));
  const held = boxes.some((e) => bare(e.isContentEditable ? e.innerText : e.value).includes(bare(words)));"""
# ...AND A PAGE IT WENT TO AFTER THE SEND IS ITS LINK where the post carries none of its own (walk 5: X's Post led to /@alex/2, the card read
# "Posted" with no link): the address before the press is kept on the document (data-tq-at) - a new document, or another address, is a move
MARK = "((words) => { " + COMPOSER + r""" carrying(words).forEach((e) => e.setAttribute('data-tq-was', ''));
  document.documentElement.setAttribute('data-tq-at', location.href); return true; })"""
SEEN = "((words) => { " + COMPOSER + _HELD + r"""
  const fresh = held ? null : carrying(words).find((e) => !e.hasAttribute('data-tq-was'));
  const at = document.documentElement.getAttribute('data-tq-at'), moved = at !== location.href && /^https?:/.test(location.href);
  return { held, fresh: !!fresh, link: fresh ? permalink(fresh) || (moved ? location.href : '') : '' }; })"""


# ...the words its composer holds now, by its structure (the words box COMPOSER finds)
WORDS = "(() => { " + COMPOSER + r""" const w = wordsBox(); return w ? String(w.isContentEditable ? w.innerText : w.value || '') : ''; })()"""


def pick(before: dict, now: dict) -> list:
    "The controls that send the composer: a form's submit controls; on a page with no form, the ones its words turned on (off before, on now)."
    if (now or {}).get('form'): return list(now.get('list') or [])
    was = {s['i']: s['off'] for s in (before or {}).get('list') or []}
    return [s for s in (now or {}).get('list') or [] if was.get(s['i']) and not s['off']]

# ...AND ON A PAGE ITS AGENT OPENED TO CHECK IT: no box holding the words, and an item carrying exactly them with its own permalink - its link
# the evidence, never the address the page is on
SHOWN = "((words) => { " + COMPOSER + _HELD + r"""
  const e = held ? null : carrying(words).find((x) => !x.hasAttribute('data-tq-was')); return { held, link: e ? permalink(e) || '' : '' }; })"""


def shown(c, words) -> str:
    "The permalink of a post carrying exactly `words` on the page connection `c` is on - '' where none is, a box still holds them, or it is a sign-in page."
    s = c.js(f'({SHOWN})({json.dumps(str(words or ""))})') or {}
    return '' if s.get('held') or signin.signing(c) else str(s.get('link') or '')


def mark(c, words) -> None: c.js(f'({MARK})({json.dumps(str(words or ""))})')
def seen(c, words) -> dict:
    """{held, fresh, link} of the page connection `c` is on, for post words `words` (SEEN) - and `up`: the post is up, the words gone from every
    box and a new post carrying them there, on no sign-in page (a redirect to a login is never "posted")."""
    s = c.js(f'({SEEN})({json.dumps(str(words or ""))})') or {}
    return {**s, 'up': bool(s.get('fresh')) and not s.get('held') and not signin.signing(c)}


def can() -> bool: return browserview.installed()
def opened(sid: str, page: str):
    "Session `sid`'s browser up on the composer `page`: its DevTools connection. ValueError says why where it cannot be."
    if not browserview.start(sid): raise ValueError(f"the browser did not open ({browserview.FAILED.get(sid) or 'no reason given'})")
    try: browserview.navigate(sid, page)
    except ValueError as e: raise ValueError(f'{page} did not open ({e})') from None
    return signin.connect(sid)


def compose(p: dict) -> str:
    "The page of its network where post `p` is written - '' where its catalogue names none, or one its card leaves unfilled (a subreddit)."
    from .connectorcatalog import action_for
    page = str((action_for(p.get('type')) or {}).get('compose') or '')
    try: return page.format(**{k: str(v).strip() for k, v in p.items() if isinstance(v, str)})
    except (KeyError, IndexError): return ''


def session(tid: int) -> str:
    "The browser the post is written in: its agent's, where one is on the task - else one of the task's own."
    from . import workerstate as ws
    return str(getattr(ws._live(int(tid)), 'sid', '') or f'post{int(tid)}')


def _note(store, rid: int, post: str = None, **got) -> dict:
    "Write `got` into the result of post `rid` as it stands (None takes a key out) - and where it stands now (`post`, cardqueue's). -> the post."
    p = cq._pressed(store.get_review(int(rid)) or {})
    res = {k: v for k, v in {**(p.get('result') or {}), **got}.items() if v is not None}
    store.review_result(int(rid), json.dumps({**p, 'result': res}), post)
    return {**p, 'result': res}


def start(store, rid: int) -> bool:
    """His press on post `rid` is put up on its site by Taskuary, on its own thread - False where it cannot begin here (no page of its network
    to write it on, no browser on this computer): its agent takes it, as before."""
    r = store.get_review(int(rid)) or {}
    if not ((page := compose(p := cq._pressed(r))) and can()): return False
    _note(store, rid, cq.POSTING, sid=session(r['TaskId']))
    return _launch(store, int(rid))


def _launch(store, rid: int) -> bool:
    try: threading.Thread(target=run, args=(store, int(rid)), daemon=True, name=f'sitepost-{rid}').start()
    except RuntimeError: return False
    return True


def resume(store, tid: int, rid: str) -> bool:
    """The sign-in `rid` is past (his I'm done, or the saved sign-in went in): where it was the step of a post his press began on its card - the
    post its step card names (pagestep, its `card`) - that post goes on by itself, the ask closed here and nothing said to the agent. -> True then."""
    from . import pagestep, workerstate as ws
    sp = store.get_review(c) if (c := pagestep.card_id(store, int(tid), rid)) else None
    own = str(cq._p(sp).get('card') or '') if sp else ''
    r = store.get_review(int(own)) if own.isdigit() else None
    if not (r and cq.handed(r) and (cq._pressed(r).get('result') or {}).get('signin')): return False
    p = _note(store, r['ReviewId'], signin=None)
    ws.record(store, int(tid), p['result'].get('sid') or session(tid), 'answered', request_id=rid, text=signin.DONE, source='api')
    pagestep.sync(store, int(tid))
    if not _launch(store, int(r['ReviewId'])):
        _left(store, r['ReviewId'], 'the browser worker could not start after sign-in, so nothing was pressed')
    return True


# A RESTART IN THE MIDDLE OF A POST (locked rule 7): the thread that put it up is gone, and its card would read "posting" for good - one that
# waited on his sign-in too, its browser closed under the step (the code judge, 2026-12-02). As Taskuary starts, each post still posting moves
# on to its agent at once, with what is left, said as it stood (the code judge, 2026-12-03: "whether its Post went is not known" of one that
# only waited on his sign-in): pressed (its `sent`, written before the click) and not known, or nothing pressed - and the sign-in it waited on,
# that post's own (its browser, its step card), is closed with it; another's stays his
RESTARTED = {'signin': 'Taskuary restarted while it waited on your sign-in, so nothing was pressed',
             'sent': 'Taskuary restarted after its Post was pressed, so whether it went is not known',
             'writing': 'Taskuary restarted while it was writing it in the composer, so nothing was pressed'}
def sweep(store) -> list:
    """Every post left posting by a process that is gone, moved on to its agent (_left), the sign-in it waited on closed. -> their ids. ONE WHOSE
    POST WAS PRESSED STAYS ONE WHOSE POST RAN (the owner, 2026-12-13): a restart is no leave to post it again, so it covers no second Post
    (browsergate._card_out) and its agent's turn ends it not confirmed - and one the restart caught unconfirmed, its turn gone, is not confirmed."""
    from . import pagestep, workerstate as ws
    for r in store._rows("SELECT ReviewId FROM review WHERE Kind='action' AND Status IN ('approved','edited') AND Post=?", (cq.UNCONFIRMED,)):
        store.review_post(r['ReviewId'], cq.NOT_SEEN, was=(cq.UNCONFIRMED,))
    rows = store._rows("SELECT * FROM review WHERE Kind='action' AND Status IN ('approved','edited') AND Post=?", (cq.POSTING,))
    for r in rows:
        tid, res = int(r['TaskId']), cq._pressed(r).get('result') or {}
        why = RESTARTED['signin' if res.get('signin') else 'sent' if res.get('sent') else 'writing']
        if res.get('sent'): cq.went_up(store, r, seen=False)
        own = lambda q: q['Sid'] == res.get('sid') and ((c := pagestep.card_id(store, tid, q['RequestId'])) is None
                                                        or str(cq._p(store.get_review(c) or {}).get('card')) == str(r['ReviewId']))
        for q in ws.open_requests(ws.events(store, tid)) if res.get('signin') else ():
            if str(q['RequestId']).startswith(signin.PREFIX) and own(q): ws.record(store, tid, q['Sid'], 'answered', request_id=q['RequestId'], text=why)
        _left(store, r['ReviewId'], why); pagestep.sync(store, tid)
    return [r['ReviewId'] for r in rows]


def run(store, rid: int) -> None:
    "Put post `rid` up on its site; what cannot be done here is handed to its agent with what is left (_left)."
    try: _run(store, rid)
    except Exception as e:
        logger.warning(f'sitepost: rv{rid} was not put up on the card - {e}')
        _left(store, rid, said(e))


def _run(store, rid: int) -> None:
    from . import outputs
    r = store.get_review(int(rid)) or {}
    p, tid = cq._pressed(r), int(r['TaskId'])
    page, sid, net = compose(p), str((p.get('result') or {}).get('sid') or session(tid)), cq.tab(store, r) or 'the site'
    words = str(p.get('text') or p.get('body') or '')
    try: c = opened(sid, page)
    except ValueError as e: return _left(store, rid, str(e))
    try:
        if not (got := c.js(f'({PICK})({json.dumps(bool(p.get("title")))})') or {}).get('words'):
            # ...no box for the words: the site wants him signed in first - his step on this card, the post going on once it is past
            if signin.signing(c): return _sign_in(store, rid, sid, net)
            return _left(store, rid, f'{page} shows no box to write the post in')
        if p.get('title') and not got.get('title'): return _left(store, rid, f'{page} shows no box the page marks for its title')
        before = c.js(SENDS) or {}
        for k, w in (('title', p.get('title')), ('words', words)):
            if w and not _type(c, k, str(w)): return _left(store, rid, f"its {'title' if k == 'title' else 'words'} did not go into {net}'s box as written")
        pic = None
        if p.get('image'):
            f = outputs.folder(tid) / p['image']
            if not f.is_file(): return _left(store, rid, f"its picture {p['image']} is not in the task's files", typed=True)
            if not (pic := _attach(c, f)): return _left(store, rid, f"{net}'s page took no file for its picture", typed=True)
        end, sends = time.time() + SEND_WAIT, []
        while True:
            sends = pick(before, c.js(SENDS) or {})
            if len(sends) == 1 and not sends[0]['off'] or len(sends) > 1 or time.time() >= end: break
            time.sleep(.5)
        if len(sends) != 1: return _left(store, rid, f"{net}'s page has no one control that sends what was written, so nothing was pressed", typed=True)
        if sends[0]['off']: return _left(store, rid, f"{net}'s Post stayed greyed for {SEND_WAIT:.0f} s, so nothing was pressed", typed=True)
        if not (at := c.js(f'({AT})({json.dumps(sends[0]["i"])})')): return _left(store, rid, f"{net}'s Post left the page before it was pressed", typed=True)
        mark(c, words); _note(store, rid, sent=True)          # ...pressed from here: a restart now cannot say nothing went (RESTARTED)
        _click(c, at['x'], at['y'])
        end = time.time() + WENT_WAIT
        while not (s := seen(c, words))['up'] and time.time() < end: time.sleep(.5)
    finally: c.close()
    if s.get('held'): return _left(store, rid, f"after its Post was pressed {net}'s composer still holds the words, so it may not have gone", typed=True)
    if s['up'] and went(store, rid, s.get('link') or '', pic): return
    # ...SENT, NOT YET SEEN ON THE SITE: its Post was pressed and the words left the composer, but the page does not show the post (a redirect to
    # a sign-in or an error page reads so too) - its agent checks it, and its check settles it (cardqueue.unfinished)
    cq.went_up(store, store.get_review(int(rid)) or {}, '', pic, seen=False)
    _left(store, rid, "its Post was pressed and the words left the composer, but the page does not show the post", typed=True)


def went(store, rid: int, link: str, pic) -> bool:
    "Post `rid` is up on its site at `link`: its record says so, and the one wake its row is owed. False where its record did not take it."
    if not cq.went_up(store, store.get_review(int(rid)) or {}, link, pic): return False
    # ...its call gone, its agent is woken once with what came of it (verdicts.told) - a set's tabs together, once the last is settled
    from . import verdicts
    verdicts.told(store, store.get_review(int(rid)))
    return True


def _type(c, k: str, words: str) -> bool:
    "Write `words` into the box marked `k`, in place of what it holds - a line at a time, each break the box's own Enter. True when it reads them back."
    if not c.js(f'({FOCUS})({json.dumps(k)})'): return False
    for i, line in enumerate(words.replace('\r\n', '\n').split('\n')):
        if i: c.enter()
        if line: c.call('Input.insertText', {'text': line})
    return ' '.join(str(c.js(f'({READ})({json.dumps(k)})') or '').split()) == ' '.join(words.split())


def _attach(c, f) -> bool:
    "Give the composer's file box the picture `f`. True once the box holds it."
    try:
        box = c.call('Runtime.evaluate', {'expression': FILE_BOX, 'returnByValue': False}).get('result') or {}
        if not box.get('objectId'): return False
        c.call('DOM.setFileInputFiles', {'files': [str(f.resolve())], 'objectId': box['objectId']})
    except SignInError: return False
    return (c.js(FILES) or 0) > 0


def _click(c, x, y) -> None:
    for t in ('mouseMoved', 'mousePressed', 'mouseReleased'):
        c.call('Input.dispatchMouseEvent', {'type': t, 'x': x, 'y': y, 'button': 'left', **({'clickCount': 1} if t != 'mouseMoved' else {})})


def _sign_in(store, rid: int, sid: str, net: str) -> None:
    "Not signed in: the sign-in is his step on this card (pagestep) - or the saved one goes in by itself; the post goes on once it is past (resume)."
    from . import pagestep
    r = store.get_review(int(rid)) or {}
    _note(store, rid, signin=True)
    signin.needs(store, int(r['TaskId']), sid, signin.site_of(browserview.state(sid, fresh=True).get('url')), what=f'Sign in to {net}')
    pagestep.sync(store, int(r['TaskId']))


def _left(store, rid: int, why: str, typed: bool = False) -> None:
    "What cannot be done on the card moves on to its agent at once, with what is left (locked rule 2)."
    from .proposals import hand_post
    hand_post(store, int(rid), left=f"{'Taskuary wrote it in the composer, but ' if typed else 'Taskuary could not put it up on the card: '}{why}.")
