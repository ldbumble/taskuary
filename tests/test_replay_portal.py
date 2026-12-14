import json
import pytest
from taskuary import agenttools
from contextlib import closing
from unittest.mock import patch

from taskuary import browsergate, browserview, general, signin, terminal, verdicts, webtools
from taskuary.store import MemoryStore


class FakePortal:
    """In-process destination and browser adapter for a private form."""

    form_url = 'https://portal.example/request'
    login_url = 'https://portal.example/sign-in'
    receipt_url = 'https://portal.example/received'

    def __init__(self):
        self.signed_in = False
        self.generation = 0
        self.opened = []
        self.submissions = []
        self.url = ''
        self.note = ''
        self.form_visible = False

    def start(self, sid, url):
        assert url == self.form_url
        self.opened.append(url)
        self.generation += 1
        self.url = url if self.signed_in else self.login_url
        self.note = ''
        self.form_visible = False
        return True

    def owner_signs_in(self):
        assert self.url == self.login_url
        self.signed_in = True
        self.url = self.form_url
        self.form_visible = True

    def stop_browser(self):
        self.url = ''
        self.note = ''
        self.form_visible = False

    def state(self, sid, fresh=False):
        return {'open': bool(self.url), 'url': self.url}

    def active_tab(self, sid):
        return f'tab-{self.generation}' if self.url else ''

    def pages(self, sid):
        return [{'id': self.active_tab(sid), 'url': self.url}] if self.url else []

    def connect(self, sid):
        assert self.url
        return self

    def close(self):
        pass

    def js(self, expression):
        if expression == 'document.readyState':
            return 'complete'
        if expression == 'location.href':
            return self.url
        if expression == signin.FORM:
            return {'fields': [{'k': 'note', 't': 'text', 'f': 0, 'v': self.note}]
                    if self.form_visible and self.note else []}
        if expression.startswith(signin.REFILL + '('):
            fields = json.loads(expression[len(signin.REFILL) + 1:-1])
            if not self.form_visible:
                return 0
            field = next(f for f in fields if f['k'] == 'note')
            assert field['k'] == 'note'
            self.note = field['v']
            return 1
        return None

    def run(self, sid, args, wait, tag, **kwargs):
        if args[0] == 'snapshot':
            if self.url == self.receipt_url:
                return 0, '- heading "Request received"'
            if not self.form_visible:
                # The private form mounts after document.readyState is complete.
                assert self.url == self.form_url and self.signed_in
                self.form_visible = True
                return 0, '- status "Loading request form"'
            submit = 'e12' if self.generation == 1 else 'e31'
            return 0, ('- form\n  - textbox "Note" [ref=e3]\n'
                       f'  - button "Submit request" [ref={submit}]')
        if args[:2] == ['fill', '@e3'] and self.form_visible:
            self.note = args[2]
            return 0, 'Done'
        if args == ['get', 'value', '@e3'] and self.form_visible:
            return 0, self.note
        submit = '@e12' if self.generation == 1 else '@e31'
        if args == ['click', submit] and self.signed_in and self.url == self.form_url and self.form_visible:
            self.submissions.append({'note': self.note})
            self.url = self.receipt_url
            self.form_visible = False
            return 0, 'Done'
        raise AssertionError(f'Unexpected browser command: {args}')


@pytest.mark.parametrize('cancel', [False, True])
def test_disconnected_service_form_after_restart(monkeypatch, cancel):
    portal = FakePortal()
    for name in ('start', 'state', 'active_tab', 'pages'):
        monkeypatch.setattr(browserview, name, getattr(portal, name))
    monkeypatch.setattr(browserview, 'installed', lambda: True)
    monkeypatch.setattr(browsergate, '_run', portal.run)
    monkeypatch.setattr(signin, 'connect', portal.connect)
    monkeypatch.setattr(general, 'to_agent', lambda *args, **kwargs: None)
    monkeypatch.setattr(browsergate, 'REOPEN_WAIT', 2)

    with closing(MemoryStore()) as store, patch.dict(terminal.SESSIONS, {}, clear=True):
        tid = store.create_task({'Title': 'Submit a synthetic request', 'Kind': 'general'}, 'owner')
        with patch('taskuary.connectorcatalog.connected', return_value=[]):
            services = agenttools.connected_now(store, tid)
        assert 'Connected now: none' in services and 'browser' in services
        sid = 'test-portal'
        portal.start(sid, portal.form_url)
        assert portal.url == portal.login_url
        portal.owner_signs_in()
        note = 'Deliver two sample envelopes'
        webtools.browse(store, tid, {'act': 'fill', 'fields': [{'ref': 'e3', 'text': note}]}, sid)
        webtools.browse(store, tid, {'act': 'click', 'ref': 'e12', 'wait': True}, sid)
        [card] = store._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))
        assert json.loads(card['DraftText'])['fields'] == [{'k': 'note', 't': 'text', 'f': 0, 'v': note}]
        assert portal.submissions == []

        portal.stop_browser()
        rid = card['ReviewId']
        with patch.dict(browsergate._PAGES, {}, clear=True), patch.dict(browsergate.VISITED, {}, clear=True):
            assert store.get_review(rid)['Status'] == 'pending'
            assert portal.submissions == []
            if cancel:
                verdicts.decide(store, card, 'reject')
                assert store.get_review(rid)['Status'] == 'rejected'
                verdicts.decide(store, card, 'approve')
                assert portal.submissions == []
                return
            result = verdicts.decide(store, store.get_review(rid), 'approve')
            assert portal.submissions == [{'note': note}], result
            assert result['ok'], result
            assert portal.url == portal.receipt_url
            assert portal.opened == [portal.form_url, portal.form_url]
            assert store.get_review(rid)['Status'] == 'approved'
            verdicts.decide(store, card, 'approve')
            assert portal.submissions == [{'note': note}]


@pytest.mark.parametrize('change', ['tail', 'incomplete', 'attachment', 'key', 'form', 'checkbox', 'unreadable', 'unreadable_empty'])
def test_same_card_summary_cannot_authorize_a_different_form(monkeypatch, change):
    url = FakePortal.form_url
    field = dict(k='note', t='textarea', f=0, v='Review ' * 50 + 'two')
    held = dict(sid='review', args=['click', '@e12'], url=url, fields=[field])
    fields = [field.copy()]
    if change == 'tail': fields[0]['v'] = 'Review ' * 50 + 'three'
    if change == 'attachment':
        field.update(t='file', v='invoice.pdf', files=[dict(sha256='abc')])
        fields[0] = dict(field, files=[dict(sha256='def')])
    if change == 'key': fields[0]['k'] = 'public_post'
    if change == 'form': fields[0]['f'] = 1
    if change == 'checkbox': fields.append(dict(k='subscribe', t='checkbox', f=0, v='on'))
    if change == 'unreadable_empty': held['fields'] = fields = []
    assert browsergate.holds(held) == browsergate.holds({'fields': fields})
    monkeypatch.setattr(browserview, 'state', lambda *a, **kw: {'open': True, 'url': url})
    monkeypatch.setattr(browsergate, 'held_tab', lambda *a: '')
    monkeypatch.setattr(signin, 'form_state', lambda sid: {} if change.startswith('unreadable') else {'fields': fields, 'incomplete': change == 'incomplete'})
    with closing(MemoryStore()) as store, pytest.raises(RuntimeError, match='nothing was pressed'):
        browsergate._perform(store, 1, held, run=lambda *_: pytest.fail('unexpected submission'))


def test_expired_session_does_not_refill_the_sign_in_page(monkeypatch):
    portal = FakePortal()
    monkeypatch.setattr(browserview, 'start', portal.start)
    monkeypatch.setattr(signin, 'connect', portal.connect)
    real_js = portal.js
    def js(expression):
        if expression.startswith(signin.REFILL):
            pytest.fail('wrote to sign-in page')
        return real_js(expression)
    monkeypatch.setattr(portal, 'js', js)
    held = dict(url=portal.form_url, fields=[dict(k='note', t='text', f=0, v='For the portal only')])
    with pytest.raises(RuntimeError):
        browsergate.reopened('review', held, ['press', 'Enter'])


def test_restart_retries_a_partly_loaded_form_when_submit_appears(monkeypatch):
    portal = FakePortal()
    portal.signed_in = True
    monkeypatch.setattr(browserview, 'start', portal.start)
    monkeypatch.setattr(signin, 'connect', portal.connect)
    real_js = portal.js
    def js(expression):
        if expression.startswith(signin.REFILL) and not portal.form_visible:
            return 1  # Only the first field has mounted.
        return real_js(expression)
    monkeypatch.setattr(portal, 'js', js)
    def page(sid):
        portal.form_visible = True
        return {'elements': '- button "Submit request" [ref=e31]'}
    monkeypatch.setattr(browsergate, 'page', page)
    fields = [dict(k='first', t='text', f=0, v='First'), dict(k='note', t='text', f=0, v='Second')]
    held = dict(url=portal.form_url, fields=fields, control=dict(role='button', name='Submit request'))
    browsergate.reopened('review', held, ['click', '@e12'])
    assert portal.note == 'Second'


@pytest.mark.parametrize('failure', ['timeout', 'lost_process', 'driver_timeout', 'refused_connection', 'plain_error', 'post_step'])
def test_lost_browser_ack_cannot_repeat_the_press_after_restart(monkeypatch, tmp_path, failure):
    from taskuary import presspolicy, proposals
    from taskuary.store import SQLiteStore
    db = str(tmp_path / 'portal.db')
    portal = FakePortal()
    portal.signed_in = True
    portal.start('test', portal.form_url)
    portal.form_visible = True
    portal.note = 'Reviewed order'
    for name in ('start', 'state', 'active_tab', 'pages'):
        monkeypatch.setattr(browserview, name, getattr(portal, name))
    monkeypatch.setattr(signin, 'connect', portal.connect)
    monkeypatch.setattr(general, 'to_agent', lambda *a, **kw: None)
    monkeypatch.setattr(browserview, 'ended_on', lambda *a, **kw: None)
    attempts = []
    def driver(sid, args, *a, **kw):
        if args[0] == 'snapshot': return portal.run(sid, args, *a, **kw)
        if failure in ('refused_connection', 'plain_error'):
            if not attempts:
                attempts.append('not connected')
                if failure == 'plain_error': raise RuntimeError('disconnected')
                raise ConnectionRefusedError()
            attempts.append(portal.note)
            return 0, 'confirmed'
        attempts.append(portal.note)
        if failure == 'lost_process': raise SystemExit()
        if failure == 'driver_timeout': return 124, 'driver exit'
        raise TimeoutError('lost acknowledgement')
    monkeypatch.setattr(browsergate, '_run', driver)
    with closing(SQLiteStore(db)) as store:
        tid = store.create_task(dict(Title='Place one order', Kind='general'), 'owner')
        payload = dict(action='browser_act', sid='test', args=['click', '@e12'], command='agent-browser click @e12',
                       url=portal.form_url, site='portal.example', what='Submit request', keys=['fixture-order'],
                       fields=portal.js(signin.FORM)['fields'], control=dict(role='button', name='Submit request'))
        if failure == 'post_step':
            post = json.dumps(dict(action='run_tool', type='x_post', text='New hours'))
            parent = store.add_review(dict(TaskId=tid, Kind='action', Status='pending', DraftText=post))
            store.decide_review(parent, 'approved', post, 'owner', post='handed')
        rid = proposals.queue(store, tid, payload, 'agent')['reviewId']
        if failure == 'plain_error':
            with pytest.raises(RuntimeError) as refused:
                browsergate.perform(store, tid, {**payload, 'review': rid})
            store.review_act_failed(rid, str(refused.value), 'owner')
            row = store.get_review(rid)
            assert row['Status'] == 'pending' and not row['DeliveryAttemptedAt']
            assert verdicts.decide(store, row, 'approve')['ok']
            assert attempts == ['not connected', portal.note]
            return
        if failure == 'lost_process':
            with pytest.raises(SystemExit): verdicts.decide(store, store.get_review(rid), 'approve')
        else:
            result = verdicts.decide(store, store.get_review(rid), 'approve')
            if failure == 'refused_connection':
                assert result.get('retry'), result
                assert verdicts.decide(store, store.get_review(rid), 'approve')['ok']
                assert attempts == ['not connected', 'Reviewed order']
                return
            assert not result['ok'] and not result.get('retry'), result
    with closing(SQLiteStore(db)) as store:
        verdicts.decide(store, store.get_review(rid), 'approve')
        assert attempts == ['Reviewed order']
        assert 'fixture-order' not in presspolicy._yes(store, tid)
        from taskuary import card, cardqueue
        r = store.get_review(rid)
        if failure == 'post_step':
            assert not r['Post'] and card.uncertain(r)
            assert store.get_review(parent)['Post'] == cardqueue.NOT_SEEN
        assert not r['Post'] and not r['ActRetry'] and card.uncertain(r)
        assert not cardqueue.check(store, rid)
        assert attempts == [portal.note]
