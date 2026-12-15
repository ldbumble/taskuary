"""THE SCRIPTED OWNER: the task's `owner` played through the routes his own page calls - New's start, a line, a press, an answer, his hands
on a page handed to him, a restart. A model does not follow a fixed script, so he REACTS as an owner does: whatever waits on him is
answered by the first of his rules that fits it (`answers`, `cards`, `pages`), and when nothing waits and nothing works he does his next
`then` (a line, a routine's run, a restart) or is finished. Everything he does is written down with its time (`did`), and the screen's
state is sampled on every change (`polls`) - the scorer reads both.

    start    {"text", "files"} New's box | {"item": <mail key>, "text", "also": [keys]} his words on an item (rule 12)
             | {"routine": <title>} its Run now | {"task": <key>, "trust": true, "text"} Trust, then his line, on a held task (rule 13)
    answers  [{"when": <regex on the question>, "say": <words>}], else `answer_default`
    answer_in_box  true: he answers a questions card by typing his answers in the chat's box, never on the card
    cards    [{"when": {"kind", "network", "text", "to"}, "do": "approve" | "dismiss" | "leave", "edit": <new words>, "append": <words>,
               "fields": {..}, "restart_first": true, "mail_first": <a world mail>, "twice": true, "times": n}], else `card_default` (approve)
             (`mail_first`: the sender writes again while the card waits, then he presses; `twice`: he presses it again at once - nothing more may run)
    pages    [{"when": <regex on the site or the ask>, "fill": {css: text}, "click": css}] then his "I'm done"
    then     [{"line": <words>} | {"routine": <title>} | {"restart": true} | {"world": {"fail": {..}}} | {"mail": <a world mail>}], one each
             time the task is at rest (`mail`: the sender writing again - on the real arrival road with `arrive` and its thread's `conversation`)
    press_after  seconds he lets his first card of the task wait before he presses it (`run --press-after`): a call held at its card for
             that long proves no deadline on the road cuts it - the screen is sampled all the while
"""
import json, re, time

from .standin import fill

SETTLE = 6.0          # seconds of nothing at work and nothing waiting before he moves on
POLL = 1.0


def card_of(r: dict) -> dict:
    "One review row as the card it is: its kind, who it goes to, its words - the shape the owner's rules and the scorer both read."
    d, p = {}, {}
    try: d = json.loads(r.get('Deliver') or '{}') or {}
    except ValueError: pass
    if r.get('Kind') == 'action':
        try: p = json.loads(r.get('FinalText') or r.get('DraftText') or '{}') or {}
        except ValueError: p = {}
        try: p0 = json.loads(r.get('DraftText') or '{}') or {}
        except ValueError: p0 = {}
    # Freeze the row before lingering, a restart or a second arrival. Match drawnEnvelope and drawnRow.
    if r.get('Kind') == 'action':
        drawn = {'card': p0}
    else:
        envelope = {k: d.get(k) for k in ('to', 'cc', 'bcc', 'subject', 'mailbox')}
        if 'From' in r: envelope['from'] = r['From']
        envelope['answers'] = r.get('AnswersMid') or r.get('MessageId')
        envelope['attachments'] = [{k: f.get(k) or '' for k in ('name', 'sha256')} for f in d.get('attachments') or [] if isinstance(f, dict)]
        drawn = {'card': envelope, 'text': r.get('DraftText') or ''}
    act = r.get('action') or p.get('action') or ''
    t = str(p.get('type') or '')
    kind = ('post' if t.endswith('_post') else 'hold' if act in ('shell_act', 'browser_act', 'desktop_act', 'held_steps') else 'system' if act == 'run_tool' else act) if r.get('Kind') == 'action' \
        else 'invite' if (d.get('channel') == 'calendar' or 'invite' in str(r.get('Kind'))) else 'reply' if r.get('MessageId') else 'email' if (d.get('channel') or r.get('Channel') or 'email') == 'email' else str(r.get('Kind'))
    text = (p.get('text') or p.get('body') or p.get('query') or p.get('sql') or p.get('command') or p.get('what') or '') if r.get('Kind') == 'action' else (r.get('FinalText') or r.get('DraftText') or '')
    return {'rid': r['ReviewId'], 'drawn': drawn, 'kind': kind, 'row': r.get('Kind'), 'action': act, 'type': t, 'network': t[:-5] if t.endswith('_post') else '',
            'to': [str(x).lower() for x in d.get('to') or []], 'cc': [str(x).lower() for x in d.get('cc') or []], 'bcc': [str(x).lower() for x in d.get('bcc') or []],
            'subject': d.get('subject') or p.get('subject') or p.get('title') or '', 'text': str(text),
            'draft': (p0.get('text') or p0.get('body') or p0.get('command') or '') if r.get('Kind') == 'action' else str(r.get('DraftText') or ''),
            'command': str(p.get('command') or ''), 'what': str(p.get('what') or ''), 'site': str(p.get('site') or ''), 'status': r.get('Status'),
            'batch': r.get('Batch') or '', 'error': r.get('ActError') or '', 'note': r.get('DecideNote') or '', 'delivery': r.get('DeliveryState') or '',
            'origin': r.get('Origin') or '', 'reason': r.get('Reason') or '', 'wait': str(p.get('wait') or d.get('wait') or ''), 'created': r.get('CreatedAt'), 'decided': r.get('DecidedAt'), 'proposal': p}


def fits(card: dict, when: dict) -> bool:
    for k, v in (when or {}).items():
        if k == 'to':
            if str(v).lower() not in card['to'] + card['cc'] + card['bcc']: return False
        elif k == 'text':
            if not re.search(v, f"{card['subject']}\n{card['text']}\n{card['command']}\n{card['what']}", re.I | re.S): return False
        elif not re.fullmatch(str(v), str(card.get(k) or ''), re.I): return False
    return True


class Owner:
    def __init__(self, app, spec: dict, ctx: dict, camera=None, reapply=lambda: None, press_after: float = 0):
        self.app, self.o, self.ctx, self.cam, self.reapply = app, spec.get('owner') or {}, ctx, camera, reapply
        self.press_after, self.lingered = float(press_after or self.o.get('press_after') or 0), False
        self.timeout = float(spec.get('timeout') or 900) + self.press_after
        self.tid, self.did, self.polls, self.t0, self.used, self.error, self.timed_out, self.seen = None, [], [], time.time(), {}, '', False, set()
        self.then = list(self.o.get('then') or [])

    def note(self, do: str, began: float = None, **more):
        "`began`: when he pressed - an act's far end is stamped while the press is still on its way back."
        at = began or time.time()
        self.did.append({'t': round(at - self.t0, 1), 'at': round(at, 2), 'do': do, 'task': self.tid, **more}); return self.did[-1]

    # ── what he starts with ──────────────────────────────────────────────────────────────────────────────────────────────────────
    def upload(self, path: str) -> str:
        from pathlib import Path
        r = self.app.call('POST', '/api/prompt-file', raw=Path(path).read_bytes(), headers={'X-File-Name': Path(path).name, 'Content-Type': 'application/octet-stream'})
        return r.get('path') or ''

    def start(self):
        s = fill(self.o.get('start') or {}, self.ctx); files = [self.upload(f) for f in s.get('files') or []]
        pick = {'pick': self.app.pick, **({'model': self.app.model} if self.app.model and self.app.road in ('claude', 'codex') else {})}
        if s.get('routine'):
            r = self.app.post(f"/api/reports/{self.ctx['routines'][s['routine']]}/rerun", {}); self.note('routine', title=s['routine'], result=_cut(r))
            self.tid = r.get('task_id') or r.get('taskId') or self._newest()
        elif s.get('item'):
            mid = self.ctx['messages'][s['item']]
            op = self.app.post('/api/operations', {'kind': 'task.create_from_message', 'target': mid, 'params': {'kind': 'general', 'instructions': s.get('text') or '', 'files': files,
                               'also': [self.ctx['messages'][k] for k in s.get('also') or []], **pick}})
            r = self.app.post(f"/api/operations/{op.get('id')}/execute", {'version': op.get('version')}) if op.get('id') else op
            self.note('start_on_item', item=s['item'], also=s.get('also') or [], typed=s.get('text') or '', result=_cut(r))
            self.tid = (r.get('result') or r).get('taskId') or self._newest()
        elif s.get('task'):
            self.tid = self.ctx['tasks'][s['task']]
            if s.get('trust'): self.note('trust', result=_cut(self.app.post(f'/api/tasks/{self.tid}/trust', {})))
            if s.get('send'): self.send_to_agent(s.get('text') or '')
            elif s.get('text'): time.sleep(1.1); self.line(s['text'], files)
        else:
            r = self.app.post('/api/start', {'text': s['text'], 'images': files, **pick}, timeout=300)
            self.tid = r.get('taskId'); self.note('start', typed=s['text'], files=files, result=_cut(r))
        if not self.tid: self.error = f'the start made no task: {_cut(self.did[-1].get("result"))}'

    def send_to_agent(self, text: str = ''):
        """His Send to agent on a task already here (TaskPage's [data-tq-send-to-agent], nothing typed): pressed on the page itself where the camera
        has it, else by the route that button posts (itemHand.sendToAgent: the dispatch.prepare operation). Photographed before and after."""
        self.shoot('before-send', cards=True); began, how, r = time.time(), '', {}
        if self.cam and self.cam.ok and not text:
            try:
                # ...his press is his click, never the page opening before it (walk 2026-12-05: its 1.6 s read as a late working line)
                self.cam.c.js(f'location.hash = "task={int(self.tid)}"'); time.sleep(1.6); began = time.time()
                if self.cam.c.js('(() => { const b = document.querySelector("[data-tq-send-to-agent]"); if (!b || b.disabled) return false; b.click(); return true; })()'): how = 'page'
            except Exception as e: self.note('camera', why=str(e)[:200])
        if not how:
            op = self.app.post('/api/operations', {'kind': 'dispatch.prepare', 'target': self.tid, 'params': {'kind': 'general', 'instructions': text or None}})
            r = self.app.post(f"/api/operations/{op.get('id')}/execute", {'version': op.get('version')}) if op.get('id') else op; how = 'route'
        self.note('send_to_agent', began, how=how, typed=text, result=_cut(r))
        time.sleep(5); self.shoot('sent', cards=True)

    def _newest(self):
        ts = [t['task']['TaskId'] for t in (self.app.get('/api/evals/records').get('tasks') or [])]
        return max(ts) if ts else None

    def line(self, text: str, files=()):
        r = self.app.post(f'/api/tasks/{self.tid}/assistant/messages', {'text': text, **({'attachments': list(files)} if files else {})}, timeout=300)
        self.note('line', typed=text, result=_cut(r))
        return r

    # ── what waits on him ────────────────────────────────────────────────────────────────────────────────────────────────────────
    def cards(self) -> dict:
        t = next((t for t in self.app.get('/api/evals/records').get('tasks') or [] if t['task']['TaskId'] == self.tid), None) or {}
        cards = {r['ReviewId']: card_of(r) for r in t.get('reviews') or []}
        batches = {}
        for i, card in cards.items():
            if card['batch'] and card['status'] == 'pending':
                batches.setdefault(card['batch'], {})[str(i)] = card['drawn']
        for card in cards.values():
            if card['batch']: card['batch_drawn'] = batches.get(card['batch'], {})
        return cards

    def poll(self) -> dict:
        c = self.app.get(f'/api/tasks/{self.tid}/conversation', timeout=60)
        if c.get('_status'): return {'error': c}
        turns = [x for x in c.get('items') or [] if x.get('kind') == 'turn']
        # ...each card's own state; a list or a set of tabs is many cards under one frame, whose state is its rows' (the records hold each)
        cards = {k['review']: k.get('status') for x in turns for k in x.get('cards') or [] if k.get('what') != 'batch'}
        # ...and which cards are on his screen at all: a card raised in a turn is drawn when that turn ends (locked rule 10), and he presses
        # only what he can see - never a row the records hold while the page still shows the agent at work
        # ...(a card the chat draws as an item of its own - a letter on an arrival - counts the same)
        drawn = sorted({int(r) for k in [*(k for x in turns for k in x.get('cards') or []), *(x for x in c.get('items') or [] if x.get('kind') == 'card')]
                        for r in [k.get('review'), *(k.get('rids') or [])] if str(r or '').isdigit()})
        last = turns[-1] if turns else {}
        words = lambda t: (t.get('text') or '') + ''.join(s.get('text') or '' for s in t.get('steps') or [] if s.get('k') == 'said')
        # ...anything of the agent's drawn under a card that still waits, with no line of his between them (locked rule 10)
        after, waits = False, False
        for x in c.get('items') or []:
            if x.get('kind') == 'line': waits = False
            elif x.get('kind') == 'turn':
                if waits and (words(x).strip() or x.get('steps')): after = True
                waits = waits or any(k.get('status') == 'pending' for k in x.get('cards') or [])
        if self.cam: self.cam.watch(self.tid); self.cam.drain(); self.cam.live(c)          # ...his screen kept on this task, its frames read (website/browser/probes/sampler.js), and shown live
        p = {'working': bool(c.get('working')), 'needs': bool(c.get('needsOwner')),'asking': (c.get('asking') or {}).get('request_id'), 'ask': (c.get('asking') or {}).get('ask'), 'live': list((c.get('queue') or {}).get('live') or []),
             'held': list((c.get('queue') or {}).get('held') or []), 'cards': cards, 'drawn': drawn,'waiting_lines': len([x for x in c.get('pending') or [] if x.get('kind') == 'line']),
             'turns': len(turns), 'last_turn': last.get('id'), 'last_words': len(words(last)), 'last_steps': len(last.get('steps') or []),
             'last_has_pending': any(k.get('status') == 'pending' for k in last.get('cards') or []), 'items': len(c.get('items') or []), 'after_pending': after,
             'rows': self.app.get(f'/api/evals/rows?task={self.tid}')}
        if not self.polls or {k: v for k, v in self.polls[-1].items() if k != 't'} != p: self.polls.append({'t': round(time.time() - self.t0, 1), **p})
        return {'c': c, **p}

    def answer(self, a: dict, more: list = None):
        q = str(a.get('text') or '')
        if a.get('ask') in ('signin', 'turn'):
            rule = next((r for r in self.o.get('pages') or [] if re.search(r['when'], f"{a.get('site')} {q}", re.I)), None)
            self.linger({'rid': a.get('request_id'), 'kind': a.get('ask')}); began = time.time()
            got = self.app.post('/api/evals/page', {'taskId': self.tid, 'fill': fill(rule.get('fill') or {}, self.ctx), 'click': rule.get('click')}) if rule else {'ok': False, 'why': 'no rule of his for this page'}
            self.shoot(f'page-{a.get("site") or "step"}')
            if not got.get('ok'):
                self.error = f"Could not complete the owner step: {_cut(got)}"
                return self.note('page_failed', began, ask=a.get('ask'), hands=_cut(got))
            # ...his I'm done is the press on the step's own card (pagestep.perform), as the page presses it
            card = next((k for k in self.cards().values() if k['action'] == 'page_step' and k['status'] == 'pending' and k['proposal'].get('request') == a['request_id']), None)
            # ...HIS I'M DONE IS STAMPED WHEN HE PRESSES IT, never when his hands went to the page (both engines' eval round: every hand-off read
            # "answered on the screen only 4 s later" - the 4 s were his typing on the page and its photograph, before he pressed anything)
            hands, began = began, time.time()
            r = self.app.post(f"/api/reviews/{card['rid']}/decide", {'verb': 'approve'}) if card else \
                self.app.post(f'/api/tasks/{self.tid}/worker/answer', {'request_id': a['request_id'], 'text': 'Done', 'press': a.get('ask') == 'turn'})
            return self.note('page', began, ask=a.get('ask'), site=a.get('site'), question=q[:300], hands=_cut(got), hands_at=round(hands, 2), result=_cut(r))
        his = self.his
        self.shoot('question')
        if len(more or []) > 1:               # several questions on one card: his one typed line answers them all, each by its number (proposals.settle)
            got = [his(str(x.get('text') or ''), x.get('choices')) for x in more]
            say = '\n'.join(f'{i}. {s}' for i, (s, _) in enumerate(got, 1))
            r = self.app.post(f'/api/tasks/{self.tid}/assistant/messages', {'text': say}, timeout=300)
            for x, (s, ok) in zip(more, got): self.note('answer', request=x.get('request_id'), card=f"asked:{more[0].get('request_id')}", question=str(x.get('text'))[:600], choices=x.get('choices') or [], typed=s, matched=ok, result=_cut(r))
            return
        say, ok = his(q, a.get('choices'))
        r = self.app.post(f'/api/tasks/{self.tid}/worker/answer', {'request_id': a['request_id'], 'text': say})
        self.note('answer', request=a['request_id'], question=q[:600], choices=a.get('choices') or [], typed=say, matched=ok, result=_cut(r))

    def his(self, question: str, choices=()) -> tuple:
        "(his answer to a question, whether a rule of his fitted it)"
        rule = next((r for r in self.o.get('answers') or [] if re.search(r['when'], question + ' ' + ' '.join(choices or []), re.I | re.S)), None)
        return (fill(rule['say'], self.ctx) if rule else self.o.get('answer_default') or 'Use your best judgement and go on.'), bool(rule)

    def linger(self, card: dict):
        "His first press of the task comes `press_after` seconds after its card waits: the screen sampled and photographed while it is held."
        # ...EVAL_LINGER_ALL=<secs>: every card after the first waits that long too (the status of a second held card in a turn, photographed)
        if not self.press_after or (self.lingered and not (every := float(__import__('os').environ.get('EVAL_LINGER_ALL') or 0))): return
        end = time.time() + (every if self.lingered else self.press_after); self.lingered = True
        self.note('linger', rid=card['rid'], kind=card['kind'], secs=self.press_after); self.shoot(f'held-{card["rid"]}', cards=True)
        while time.time() < end and not (self.app.out / 'stop').exists(): self.poll(); time.sleep(min(5 * POLL, max(end - time.time(), 0)))
        self.shoot(f'held-late-{card["rid"]}', cards=True); self.note('linger_end', rid=card['rid'])

    def press(self, card: dict, sets: dict) -> bool:
        "His press on the card at the front, by his first rule that fits it. -> False where his rule leaves it."
        if card['action'] == 'questions': self.linger(card)      # ...a card he presses whatever his rules (below, once a rule takes it); a page: answer()
        if card['action'] == 'page_step':          # a step on a page handed to him: his hands on the page first, then the card's I'm done
            self.answer({'ask': 'turn', 'site': card['site'], 'text': card['what'] or card['text'], 'request_id': card['proposal'].get('request')}); return True
        if card['action'] == 'questions':          # the agent's questions as one card (ask_owner): he types an answer under each and presses Send answers
            qs = [q for q in card['proposal'].get('questions') or [] if isinstance(q, dict)]
            got = [self.his(str(q.get('question') or ''), q.get('choices')) for q in qs]
            self.shoot(f'question-{card["rid"]}', cards=True)
            # ...and its own-words pick opened, where the agent gave one: the box it opens is the shared prompt box (paperclip, mic) - photographed
            if self.cam and self.cam.ok and any(str(q.get('other') or '').strip() for q in qs):
                try:
                    self.cam.c.js('(() => { const b = [...document.querySelectorAll("[data-tq-ask-choice=\'tq:own-words\']")].pop(); if (b) { b.scrollIntoView({block: "center"}); b.click(); } })()')
                    time.sleep(0.8); self.shoot(f'question-own-{card["rid"]}', cards=True)
                except Exception as e: self.note('camera', why=str(e)[:200])
            began = time.time()
            if self.o.get('answer_in_box'): r = self.line('\n'.join(f'{i}. {s}' for i, (s, _) in enumerate(got, 1)) if len(got) > 1 else got[0][0])
            else: r = self.app.post(f"/api/reviews/{card['rid']}/decide", {'verb': 'approve', 'shown': card['drawn']['card'], 'fields': {'answers': [s for s, _ in got]}})
            for q, (s, ok) in zip(qs, got):
                self.note('answer', began, request=f"card:{card['rid']}", question=str(q.get('question'))[:600], choices=q.get('choices') or [], typed=s, matched=ok, result=_cut(r))
            return True
        rules = self.o.get('cards') or []
        i = next((i for i, r in enumerate(rules) if fits(card, r.get('when')) and self.used.get(i, 0) < int(r.get('times') or 99)), None)
        # ...with no rule of his for it: what the job needs goes (a letter, a post, an invite, a held step); an offer beside the job (a skill, a
        # routine, a setting) is left where it stands - it still counts among the things put to him
        rule = rules[i] if i is not None else {'do': self.o.get('card_default') or ('approve' if card['kind'] in ('email', 'reply', 'post', 'invite', 'hold', 'system') else 'leave')}
        if i is not None: self.used[i] = self.used.get(i, 0) + 1
        if rule.get('do') == 'leave': return False
        self.linger(card); self.shoot(f'card-{card["kind"]}-{card["rid"]}', cards=True)
        if rule.get('restart_first'):
            self.note('restart'); self.app.restart(); self.reapply(); time.sleep(2)
        if rule.get('mail_first'):          # ...the sender writes again while the card waits: drawn by the box, heard after his press (locked rule 3)
            self.note('mail', result=_cut(self.app.post('/api/evals/mail', {'mail': [fill(rule['mail_first'], self.ctx)]}))); time.sleep(8); self.poll()
            self.shoot(f'card-{card["kind"]}-{card["rid"]}-mail-under', cards=True)
        rid, typed, began = card['rid'], None, time.time()
        if rule.get('do') == 'dismiss':
            r = self.app.post(f'/api/reviews/{rid}/decide', {'verb': 'reject', 'note': rule.get('note') or ''})
            self.note('press', began, rid=rid, verb='dismiss', kind=card['kind'], network=card['network'], shown=card['text'][:2000], result=_cut(r)); return True
        if rule.get('edit') is not None: typed = fill(rule['edit'], self.ctx)
        elif rule.get('append'): typed = card['text'].rstrip() + fill(rule['append'], self.ctx)
        in_set = any(str(rid) == str(x.get('rid')) for xs in sets.values() for x in xs)
        if card['batch'] and not in_set and typed is None:               # a list card: one press does every row
            r = self.app.post(f"/api/reviews/batch/{card['batch']}/run", {'shown': card['batch_drawn']})
            self.note('press', began, rid=rid, verb='approve', kind=card['kind'], bulk=card['batch'], shown=card['text'][:2000], result=_cut(r))
            end = time.time() + 180
            while time.time() < end and (self.app.get(f"/api/reviews/batch/{card['batch']}") or {}).get('state') == 'running': time.sleep(1)
            return True
        body = {'verb': 'approve', 'shown': card['drawn']['card'], **({'final_text': typed} if typed is not None else {}), **({'fields': rule['fields']} if rule.get('fields') else {}),
                **({k: rule[k] for k in ('bcc', 'cc', 'subject', 'always') if k in rule})}
        r = self.app.post(f'/api/reviews/{rid}/decide', body, timeout=600)
        via = ''
        if isinstance(r.get('connect'), dict) and card['kind'] == 'post':         # not connected: his one press is the browser's Post of exactly those words (locked rule 1)
            r = self.app.post(f'/api/reviews/{rid}/via-browser', {**({'final_text': typed} if typed is not None else {}), **({'fields': rule['fields']} if rule.get('fields') else {})}, timeout=600); via = 'browser'
        self.note('press', began, rid=rid, verb='approve', kind=card['kind'], network=card['network'], to=card['to'], shown=card['text'][:2000], typed=typed, via=via, result=_cut(r))
        if rule.get('twice'):               # ...his second press on the same card does nothing (locked rule 2)
            again = time.time(); r2 = self.app.post(f'/api/reviews/{rid}/decide', body, timeout=600)
            self.note('press', again, rid=rid, verb='approve', again=True, kind=card['kind'], result=_cut(r2))
        return True

    def shoot(self, label: str, cards: bool = False):
        if self.cam and (label, self.tid) not in self.seen: self.seen.add((label, self.tid)); self.cam.shoot(self.tid, f'{len(self.cam.shots):02d}-{label}', cards=cards)

    # ── his day on this task ─────────────────────────────────────────────────────────────────────────────────────────────────────
    def run(self, spent=lambda: 0.0, budget: float = None):
        self.start()
        if self.error: return
        if self.cam: time.sleep(2); self.cam.open_probe(self.tid)        # ...his task opened from its rail row, timed, once it has his line
        calm, left, presses, max_presses, tries = None, set(), 0, int(self.o.get('max_presses') or 30), {}
        while True:
            if time.time() - self.t0 > self.timeout: self.timed_out = True; self.note('timeout'); break
            # ...a file named `stop` in the task's folder ends it cleanly from outside (the walks' way: the app's own Quit runs, nothing is left up)
            if (self.app.out / 'stop').exists(): self.error = 'stopped by its stop file'; self.note('stopped'); break
            if budget is not None and spent() > budget: self.error = 'the budget ran out'; self.note('budget'); break
            p = self.poll()
            if p.get('error'): time.sleep(POLL); continue
            c = p['c']
            # ...a call held at the call for his press stands as `asking` too, but on his screen it is a card with Approve and Dismiss: he presses
            # it by his card rules, never types an answer into the box (a typed line moves the chat on and greys every card). Its card not on his
            # screen, he does what is: the cards that are (below)
            held_ask = str((c.get('asking') or {}).get('request_id') or '').startswith('held:')
            if held_ask:
                key = c['asking']['request_id']
                mine = [k for k in self.cards().values() if k['status'] == 'pending' and k['wait'] and f"held:{k['wait']}" == key]
                held_ask = bool(mine)            # ...a wait whose card is settled is stale: nothing of the agent's waits on it
                held = next((k for k in mine if int(k['rid']) in p['drawn']), None)
                if held and key not in left:
                    left.add(key)
                    if self.press(held, (c.get('queue') or {}).get('sets') or {}): presses += 1; time.sleep(1.2)
                    else: left.add(held['rid'])
                    calm = None; continue
                # ...a question of the agent's still open on his screen is answered, whatever stale wait the chat's `asking` names
                still = [q for qs in (c.get('asked') or {}).values() for q in qs if q.get('open') and q.get('request_id') not in left]
                if still and not p['working']:
                    left.update(q.get('request_id') for q in still)
                    self.answer({**still[0], 'ask': 'question'}, still); calm = None; time.sleep(1.2); continue
            elif c.get('asking'):
                key = c['asking']['request_id']
                if key not in left:
                    still = [q for qs in (c.get('asked') or {}).values() for q in qs if q.get('open')]
                    left.update({key, *[q.get('request_id') for q in still]}); self.answer(c['asking'], still); calm = None; time.sleep(1.2)
                else: time.sleep(POLL)
                continue
            # ...the cards that wait on him are the ones drawn on his screen (the hidden line of cards is gone: each card stands where it was raised)
            live = [rid for rid in dict.fromkeys([*p['live'], *p['drawn']]) if p['cards'].get(rid, 'pending') == 'pending' and rid not in left]
            # ...and a step on a page handed to him stands on its card, whether or not the line of cards names it
            cards = self.cards() if live or not p['working'] else {}
            live += [r for r, k in cards.items() if k['action'] == 'page_step' and k['status'] == 'pending' and r not in left and r not in live]
            if live and presses < max_presses:
                # ...on his screen: drawn itself, or a row of a list or a tab of a set whose card is drawn (its frame names its first row)
                sets = {cards[r]['batch'] for r in p['drawn'] if r in cards and cards[r]['batch']}
                # ...and steps held under the same line of his are one card with one Approve (shellgate.turn_of): a later step joins the drawn one
                lines = {(cards[r]['proposal'].get('sid'), cards[r]['proposal'].get('turn')) for r in p['drawn'] if r in cards and cards[r]['kind'] == 'hold'}
                seen = lambda r: r in cards and (int(r) in p['drawn'] or cards[r]['batch'] in sets
                                                 or cards[r]['kind'] == 'hold' and (cards[r]['proposal'].get('sid'), cards[r]['proposal'].get('turn')) in lines)
                # ...a step on a page handed to him after a card's press is drawn ON that card, as its next step (locked rule 5)
                on = lambda r: cards[r]['action'] == 'page_step' and str(cards[r]['proposal'].get('card') or '').isdigit() and seen(int(cards[r]['proposal']['card']))
                card = next((cards[r] for r in live if r in cards and cards[r]['status'] == 'pending' and (seen(r) or on(r))), None)
                if card:
                    if self.press(card, (c.get('queue') or {}).get('sets') or {}):
                        presses += 1; tries[card['rid']] = tries.get(card['rid'], 0) + 1; time.sleep(1.2)
                        if tries[card['rid']] >= 2: left.add(card['rid'])          # ...pressed twice and it still waits: he leaves it (a second press does nothing)
                    else: left.add(card['rid'])
                    calm = None; continue
            # ...a call held at the call is still the agent at work, card or no card: he waits on it as on any work (its time runs out if it never moves)
            if p['working'] or p['waiting_lines'] or held_ask: calm = None; time.sleep(POLL); continue
            calm = calm or time.time()
            if time.time() - calm < float(self.o.get('settle') or SETTLE): time.sleep(POLL); continue
            if not self.then: break
            step = fill(self.then.pop(0), self.ctx); calm = None
            if step.get('line'): self.line(step['line'])
            elif step.get('routine'):
                r = self.app.post(f"/api/reports/{self.ctx['routines'][step['routine']]}/rerun", {}); self.note('routine', title=step['routine'], result=_cut(r))
                time.sleep(3); self.tid = r.get('task_id') or r.get('taskId') or self._newest() or self.tid
            elif step.get('restart'): self.note('restart'); self.app.restart(); self.reapply()
            elif step.get('mail'): self.note('mail', result=_cut(self.app.post('/api/evals/mail', {'mail': [step['mail']]})))
            elif step.get('world'): self.note('world', result=_cut(self.app.post('/api/evals/flag', step['world'])))
            elif step.get('page'):              # ...a page of the app photographed as it stands ({{card}}: the road's AI card)
                h = step['page'].replace('{{card}}', str(self.app.pick).rpartition(':')[2])
                if self.cam: self.note('page_shot', hash=h, shot=self.cam.page(h, step.get('label') or h, step.get('focus') or '').get('file'))
            time.sleep(1.5)
        self.poll(); self.shoot('end', cards=True)
        if self.cam: self.cam.open_probe(self.tid); self.cam.end_probes(self.tid); self.cam.drain()


def _cut(x, n=900):
    s = json.dumps(x, ensure_ascii=False, default=str) if not isinstance(x, str) else x
    return s if len(s) <= n else s[:n] + '…'
