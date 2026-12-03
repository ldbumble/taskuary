"""HIS PRESS ON "POST VIA THE BROWSER" IS THE SITE'S OWN POST, DONE ON ITS CARD (locked rule 1: "that one press is his yes for the site's own
Post of exactly those words"; rule 2: "His press does the act on the card where it can ... What cannot finish on the card moves on at once").
His live app, 2026-12-02: the press handed a Reddit post to its agent, which handed it back to him as a sign-in, then pressed the composer's
Video button for its Post, then asked his Approve a second time.

Taskuary opens the network's own composer (its post action's `compose` page in the catalogue) and reads it by its structure alone
(signin.COMPOSER, the one script every road reads a composer with): writes exactly the card's words in its words box and its title in the box
the page marks as the title, gives it the card's picture through its file box, and presses the one control that sends it - a form's submit
control, or on a page with no form the one control the words turned on - never a control's words. It is "posted" only once the page shows
the post (confirmed); sent and not yet seen, its agent checks it (cardqueue.unfinished). Not signed in: the sign-in is his step on that same
card, and the post goes on by itself once it is past (resume). Anything else moves on to the agent at once with what is left (hand_post)."""
import json, threading, time
from loguru import logger

from . import browserview, cardqueue as cq, signin
from .say import said
from .signin import COMPOSER, DEEP, SignInError

SEND_WAIT = 30.0                # a picture the site still uploads keeps its send greyed this long at most
WENT_WAIT = 25.0                # the page after its send: its words gone from the composer
LOAD_WAIT = 20.0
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
# ...and after it: whether the composer still holds the words, and whether the page shows them as its own text - no box of it holding them
SHOWN = "((words) => { " + DEEP + r""" const flat = (x) => String(x || '').replace(/\s+/g, ' ').trim(), want = flat(words).slice(0, 80);
  const boxes = deepAll('textarea, input, [contenteditable]').filter((e) => e.isConnected && !(e.parentElement && e.parentElement.isContentEditable));
  const held = boxes.some((e) => flat(e.isContentEditable ? e.innerText : e.value).includes(want));
  return { href: location.href, held, shown: !held && !!want && flat(document.body.innerText).includes(want) }; })"""


def pick(before: dict, now: dict) -> list:
    "The controls that send the composer: a form's submit controls; on a page with no form, the ones its words turned on (off before, on now)."
    if (now or {}).get('form'): return list(now.get('list') or [])
    was = {s['i']: s['off'] for s in (before or {}).get('list') or []}
    return [s for s in (now or {}).get('list') or [] if was.get(s['i']) and not s['off']]


def shown(c, words) -> dict:
    "{href, held, shown} of the page connection `c` is on, for post words `words` (SHOWN)."
    return c.js(f'({SHOWN})({json.dumps(str(words or ""))})') or {}


def on(c, words) -> bool:
    """Is the post of `words` up on the page connection `c` is on: the page shows them as its own text, no box holding them, and it is no
    sign-in page (a redirect to a login or an error page is never "posted")."""
    return bool(shown(c, words).get('shown')) and not signin.signing(c)
def confirmed(sid: str, words) -> bool:
    "on, for the page of session `sid` - False where it cannot be read."
    try:
        c = signin.connect(sid)
        try: return on(c, words)
        finally: c.close()
    except Exception as e: logger.debug(f'sitepost: the page of {sid} could not be read for its post - {e}'); return False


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


def _note(store, rid: int, **got) -> dict:
    "Write `got` into the result of post `rid` as it stands (None takes a key out). -> the post."
    p = cq._pressed(store.get_review(int(rid)) or {})
    res = {k: v for k, v in {**(p.get('result') or {}), **got}.items() if v is not None}
    store.review_result(int(rid), json.dumps({**p, 'result': res}))
    return {**p, 'result': res}


def start(store, rid: int) -> bool:
    """His press on post `rid` is put up on its site by Taskuary, on its own thread - False where it cannot begin here (no page of its network
    to write it on, no browser on this computer): its agent takes it, as before."""
    r = store.get_review(int(rid)) or {}
    if not ((page := compose(p := cq._pressed(r))) and can()): return False
    _note(store, rid, posting=page, sid=session(r['TaskId']))
    threading.Thread(target=run, args=(store, int(rid)), daemon=True, name=f'sitepost-{rid}').start()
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
    threading.Thread(target=run, args=(store, int(r['ReviewId'])), daemon=True, name=f'sitepost-{r["ReviewId"]}').start()
    return True


# A RESTART IN THE MIDDLE OF A POST (locked rule 7): the thread that put it up is gone, and its card would read "posting" for good. As Taskuary
# starts, each post still posting moves on to its agent at once, with what is left - whether its Post went is for its check to settle
RESTARTED = 'Taskuary restarted while it was putting it up, so whether its Post went is not known'
def sweep(store) -> list:
    "Every post left posting by a process that is gone, moved on to its agent (_left). -> their ids."
    rows = store._rows("SELECT * FROM review WHERE Kind='action' AND Status IN ('approved','edited') AND FinalText LIKE '%\"posting\"%'")
    out = [r['ReviewId'] for r in rows if cq.posting(r) and not (cq._pressed(r).get('result') or {}).get('signin')]
    for rid in out: _left(store, rid, RESTARTED)
    return out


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
        href = (shown(c, words)).get('href')
        _click(c, at['x'], at['y'])
        end, s = time.time() + WENT_WAIT, shown(c, words)
        while s.get('held') and time.time() < end: time.sleep(.5); s = shown(c, words)
        up = not s.get('held') and on(c, words)
    finally: c.close()
    if s.get('held'): return _left(store, rid, f"after its Post was pressed {net}'s composer still holds the words, so it may not have gone", typed=True)
    url = str(s.get('href') or '') if s.get('href') != href else ''
    if up and cq.went_up(store, store.get_review(int(rid)) or {}, url, pic):
        from . import general
        general.approved(store, tid, '', '', 'owner', review=int(rid))          # ...wakes its agent only where a step follows (card.carries_on)
        cq.bring_back(store, tid)                                              # ...the tabs it moved off its card stand again
        browserview.done_with(store, tid, sid)                                 # ...and with nothing left waiting, its browser closes
        return
    # ...SENT, NOT YET SEEN ON THE SITE: its Post was pressed and the words left the composer, but the page does not show the post (a redirect to
    # a sign-in or an error page reads so too) - its agent checks it, and its check settles it (cardqueue.unfinished)
    _note(store, rid, acted=time.strftime('%Y-%m-%d %H:%M:%S'), url=url or None, picture=pic)
    _left(store, rid, f"its Post was pressed and the words left the composer, but the page{' at ' + url if url else ''} does not show the post", typed=True)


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
    signin.needs(store, int(r['TaskId']), sid, signin.site_of(browserview.state(sid, fresh=True).get('url')), what=f'Sign in to {net}', ended=False)
    pagestep.sync(store, int(r['TaskId']))


def _left(store, rid: int, why: str, typed: bool = False) -> None:
    "What cannot be done on the card moves on to its agent at once, with what is left (locked rule 2)."
    from .proposals import hand_post
    hand_post(store, int(rid), left=f"{'Taskuary wrote it in the composer, but ' if typed else 'Taskuary could not put it up on the card: '}{why}.")
