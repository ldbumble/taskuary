"""HIS PRESS ON "POST VIA THE BROWSER" IS THE SITE'S OWN POST, DONE ON ITS CARD (locked rule 1: "that one press is his yes for the site's own
Post of exactly those words"; rule 2: "His press does the act on the card where it can ... What cannot finish on the card moves on at once").
His live app, 2026-12-02: the press handed a Reddit post to its agent, which handed it back to him as a sign-in, then pressed the composer's
Video button for its Post, then asked his Approve a second time.

Taskuary opens the network's own composer (its post action's `compose` page in the catalogue), writes exactly the card's words in the
boxes of that page's form - the last box of many lines takes the words, the box before it the title - gives the form the card's picture
through its file box, and presses the one control that sends that form (signin.FORM's `sends`, by the page's structure, never a control's
words). What came of it is kept on the card (cardqueue.went_up). Not signed in: the sign-in is his step on that same card, and the post goes
on by itself once it is past (resume). Anything else moves on to the agent at once with what is left (proposals.hand_post)."""
import json, threading, time
from loguru import logger

from . import browserview, cardqueue as cq, signin
from .say import said
from .signin import DEEP, SignInError

SEND_WAIT = 30.0                # a picture the site still uploads keeps its send greyed this long at most
WENT_WAIT = 25.0                # the page after its send: gone to the post's own page, or the composer emptied
LOAD_WAIT = 20.0
PICK = "((title) => { " + DEEP + r"""
  const vis = (e) => { const s = getComputedStyle(e), r = e.getBoundingClientRect(); return !e.disabled && !e.readOnly && s.visibility !== 'hidden' && s.display !== 'none' && r.width > 4 && r.height > 4; };
  const top = (e) => e.isContentEditable && !(e.parentElement && e.parentElement.isContentEditable);
  deepAll('[data-tq-post]').forEach((e) => e.removeAttribute('data-tq-post'));
  const boxes = deepAll('textarea, input, [contenteditable]').filter((e) => vis(e) && (e.tagName === 'TEXTAREA' || top(e) || e.tagName === 'INPUT' && ['text', ''].includes(e.type)));
  const many = boxes.filter((e) => e.tagName === 'TEXTAREA' || e.isContentEditable), words = many[many.length - 1];
  if (!words) return { words: false };
  const head = title ? boxes.slice(0, boxes.indexOf(words)).pop() : null;
  words.setAttribute('data-tq-post', 'words'); if (head) head.setAttribute('data-tq-post', 'title');
  return { words: true, title: !!head }; })"""
FOCUS = "((k) => { " + DEEP + r""" const e = deepAll('[data-tq-post="' + k + '"]')[0]; if (!e) return false;
  e.scrollIntoView({ block: 'center' }); e.focus();
  if (e.isContentEditable) { const r = document.createRange(); r.selectNodeContents(e); const s = getSelection(); s.removeAllRanges(); s.addRange(r); }
  else { try { e.select(); } catch (_) {} } return true; })"""
READ = "((k) => { " + DEEP + r""" const e = deepAll('[data-tq-post="' + k + '"]')[0]; return e ? String(e.isContentEditable ? e.innerText : e.value) : null; })"""
FORM_OF = r"""const formOf = (e) => { if (e.form) return e.form; for (let n = e; n; n = n.parentNode || n.host) if (n.tagName === 'FORM') return n; return null; };
  const w = deepAll('[data-tq-post="words"]')[0], f = w && formOf(w);"""
# ...the file box of that form - or the page's only one - as the element itself, for DevTools to give it the file
FILE_BOX = "(() => { " + DEEP + FORM_OF + r""" const all = deepAll('input[type=file]'), mine = f ? all.filter((e) => formOf(e) === f) : [];
  return (mine.length ? mine : all.length === 1 ? all : [])[0] || null; })()"""
FILES = "(() => { " + DEEP + FORM_OF + r""" const all = deepAll('input[type=file]'), mine = f ? all.filter((e) => formOf(e) === f) : [];
  const e = (mine.length ? mine : all.length === 1 ? all : [])[0]; return e ? e.files.length : 0; })()"""
# ...and the one control that sends it: a submit control of the form the words are in (signin.FORM's `sends`) - where it is the only one
SEND = "(() => { " + DEEP + FORM_OF + r""" if (!f) return { n: 0 };
  const vis = (e) => { const r = e.getBoundingClientRect(); return r.width > 2 && r.height > 2; };
  const bs = deepAll('button, input[type=submit], input[type=image]').filter((b) => b.type === 'submit' && formOf(b) === f && vis(b));
  if (bs.length !== 1) return { n: bs.length };
  const b = bs[0]; b.scrollIntoView({ block: 'center' }); const r = b.getBoundingClientRect();
  return { n: 1, off: !!b.disabled || b.getAttribute('aria-disabled') === 'true', x: r.left + r.width / 2, y: r.top + r.height / 2 }; })()"""
WENT = "(() => { " + DEEP + r""" const e = deepAll('[data-tq-post="words"]')[0];
  return { href: location.href, held: !!e && e.isConnected && String(e.isContentEditable ? e.innerText : e.value).trim().length > 0 }; })()"""


def compose(p: dict) -> str:
    "The page of its network where post `p` is written - '' where its catalogue names none, or one its card leaves unfilled (a subreddit)."
    from .connectorcatalog import action_for
    page = str((action_for(p.get('type')) or {}).get('compose') or '')
    try: return page.format(**{k: str(v).strip().removeprefix('r/') for k, v in p.items() if isinstance(v, str)})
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
    if not ((page := compose(p := cq._pressed(r))) and browserview.installed()): return False
    _note(store, rid, posting=page, sid=session(r['TaskId']))
    threading.Thread(target=run, args=(store, int(rid)), daemon=True, name=f'sitepost-{rid}').start()
    return True


def resume(store, tid: int, rid: str = '') -> bool:
    """Its sign-in is past (his I'm done, or the saved sign-in went in): the post that waited on it goes on, by itself - True where one did.
    `rid`: the ask the sign-in answered, closed here - nothing of it is said to the agent."""
    r = next((x for x in store._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status IN ('approved','edited')", (int(tid),))
              if cq.handed(x) and (cq._pressed(x).get('result') or {}).get('signin')), None)
    if not r: return False
    p = _note(store, r['ReviewId'], signin=None)
    if rid:
        from . import pagestep, workerstate as ws
        ws.record(store, int(tid), p['result'].get('sid') or session(tid), 'answered', request_id=rid, text=signin.DONE, source='api')
        pagestep.sync(store, int(tid))
    threading.Thread(target=run, args=(store, int(r['ReviewId'])), daemon=True, name=f'sitepost-{r["ReviewId"]}').start()
    return True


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
    if not browserview.start(sid): return _left(store, rid, f"the browser did not open ({browserview.FAILED.get(sid) or 'no reason given'})")
    try: browserview.navigate(sid, page)
    except ValueError as e: return _left(store, rid, f'{page} did not open ({e})')
    c = signin.connect(sid)
    try:
        if not (got := c.js(f'({PICK})({json.dumps(bool(p.get("title")))})') or {}).get('words'):
            # ...no box for the words: the site wants him signed in first - his step on this card, the post going on once it is past
            if signin.signin_form(sid): return _sign_in(store, rid, sid, net)
            return _left(store, rid, f'{page} shows no box to write the post in')
        if p.get('title') and not got.get('title'): return _left(store, rid, f'{page} shows no box for its title')
        for k, words in (('title', p.get('title')), ('words', p.get('text') or p.get('body'))):
            if words and not _type(c, k, str(words)): return _left(store, rid, f"its {'title' if k == 'title' else 'words'} did not go into {net}'s box as written")
        pic = None
        if p.get('image'):
            f = outputs.folder(tid) / p['image']
            if not f.is_file(): return _left(store, rid, f"its picture {p['image']} is not in the task's files", typed=True)
            if not (pic := _attach(c, f)): return _left(store, rid, f"{net}'s page took no file for its picture", typed=True)
        end, s = time.time() + SEND_WAIT, {}
        while time.time() < end and (s := c.js(SEND) or {}).get('n') == 1 and s.get('off'): time.sleep(.5)
        if s.get('n') != 1: return _left(store, rid, f"{net}'s page has no one control of its form that sends it, so nothing was pressed", typed=True)
        if s.get('off'): return _left(store, rid, f"{net}'s Post stayed greyed for {SEND_WAIT:.0f} s, so nothing was pressed", typed=True)
        before = (c.js(WENT) or {}).get('href')
        _click(c, s['x'], s['y'])
        end, w = time.time() + WENT_WAIT, {}
        while time.time() < end:
            w = c.js(WENT) or {}
            if w.get('href') != before or not w.get('held'): break
            time.sleep(.5)
        if w.get('href') == before and w.get('held'):
            return _left(store, rid, f"after its Post was pressed {net}'s page still holds the words - it may not have gone; look before posting again", typed=True)
    finally: c.close()
    url = str(w.get('href') or '') if w.get('href') != before else ''
    if cq.went_up(store, store.get_review(int(rid)) or {}, url, pic):
        from . import general
        general.approved(store, tid, '', '', 'owner', review=int(rid))          # ...wakes its agent only where a step follows (card.carries_on)
        cq.bring_back(store, tid)                                              # ...the tabs it moved off its card stand again
        browserview.done_with(store, tid, sid)                                 # ...and with nothing left waiting, its browser closes


def _type(c, k: str, words: str) -> bool:
    "Write `words` into the box marked `k`, in place of what it holds - a line at a time, each break the box's own Enter. True when it reads them back."
    if not c.js(f'({FOCUS})({json.dumps(k)})'): return False
    for i, line in enumerate(words.replace('\r\n', '\n').split('\n')):
        if i: c.enter()
        if line: c.call('Input.insertText', {'text': line})
    return ' '.join(str(c.js(f'({READ})({json.dumps(k)})') or '').split()) == ' '.join(words.split())


def _attach(c, f) -> bool:
    "Give the form's file box the picture `f`. True once the box holds it."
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
