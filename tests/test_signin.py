"""SIGNING IN FOR THE BROWSER AGENT (signin.py): the page's own origin decides where a password goes, never the agent's word or a
mail's; a fill link works once and not for long; nothing typed reaches a prompt, a log, the audit or a comment; a sign-in is kept only
when the owner ticks it, sealed, and filled by itself next time; Remove takes the password and the site's cookies with it."""
import json, os, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock
import pytest
from fastapi.testclient import TestClient
from loguru import logger

from taskuary import browserview, chatlog, config, selfclose, server, signin, vault, workerstate as ws
from taskuary.card import drawn as card_drawn
from taskuary.store import MemoryStore
from taskuary.testing import Factory
from tests.waiting import until, stays

PW, USER = 'correct-horse-9!', 'alex@northwind.example'
c = TestClient(server.app)
AGENT = {'X-Taskuary-Token': config.load()['server']['agent_token']}


class FakeKeyring:
    def __init__(self): self.d = {}
    def set_password(self, s, k, v): self.d[(s, k)] = v
    def get_password(self, s, k): return self.d.get((s, k))
    def delete_password(self, s, k): self.d.pop((s, k), None)


# a saved sign-in is sealed somewhere real: DPAPI on Windows, an in-memory keychain elsewhere (CI's Linux and macOS have none)
def setUpModule():
    if sys.platform != 'win32':
        p = mock.patch.object(vault, '_keyring', return_value=FakeKeyring()); p.start(); unittest.addModuleCleanup(p.stop)


def on_page(url): return mock.patch.object(browserview, 'state', return_value={'open': True, 'url': url, 'port': 1})


class Sites(unittest.TestCase):
    def test_a_name_under_the_site_is_the_site(self):
        self.assertTrue(signin.on_site('https://login.bank.example/auth?x=1', 'bank.example'))
        self.assertTrue(signin.on_site('https://bank.example/', 'bank.example'))
        self.assertEqual(signin.site_of('https://www.bank.co.uk/login'), 'bank.co.uk')       # not co.uk: that would be every UK site

    def test_a_page_of_the_browsers_own_is_on_no_site(self):
        "Walk 10, 2026-11-23: a step read 'tried to open \"billing.payworth.example\" on chromewebdata' - Chrome's error page named as a site."
        for url in ('chrome-error://chromewebdata/', 'about:blank', 'chrome://newtab/'): self.assertEqual(signin.site_name(url), '', url)
        self.assertEqual(signin.site_name('https://billing.payworth.example/pay'), 'payworth.example')

    def test_a_lookalike_is_another_site(self):
        for url in ('https://bank.example.evil.example/', 'https://bank-example.example/', 'https://evilbank.example/',
                    'https://xn--bnk-sna.example/', 'https://bаnk.example/',              # a Cyrillic а: its punycode is another name
                    'https://bank.example@evil.example/'):                                 # the user-info is not the host
            self.assertFalse(signin.on_site(url, 'bank.example'), url)

    def test_only_https_and_a_local_app_are_places_a_password_goes(self):
        self.assertEqual(signin.site_of('http://bank.example/login'), '')
        self.assertEqual(signin.site_of('javascript:alert(1)'), '')
        self.assertEqual(signin.site_of('file:///C:/x.html'), '')
        self.assertEqual(signin.site_of('http://127.0.0.1:8765/'), '127.0.0.1')

    def test_shared_hosting_siblings_are_not_one_site(self):
        self.assertEqual(signin.site_of('https://alice.github.io/'), 'alice.github.io')
        self.assertFalse(signin.on_site('https://mallory.github.io/', 'alice.github.io'))
        self.assertEqual(signin.registrable('co.uk'), '')                                  # a bare suffix belongs to nobody


class Links(unittest.TestCase):
    def setUp(self): self.s = MemoryStore(); self.tid = Factory(self.s).task('Pay the toll')

    def test_a_link_works_once_and_only_its_hash_is_kept(self):
        tok = signin.mint(self.s, self.tid, 'sid1', 'bank.example', 'signin:bank.example')
        self.assertEqual(signin.peek(self.s, tok)['Site'], 'bank.example')
        self.assertEqual(signin.peek(self.s, tok)['Site'], 'bank.example')               # reading does not spend it
        self.assertIsNotNone(signin.take(self.s, tok))
        self.assertIsNone(signin.take(self.s, tok))
        self.assertIsNone(signin.peek(self.s, tok))
        self.assertNotIn(tok, json.dumps(self.s._rows('SELECT * FROM signin_token')))

    def test_a_link_expires(self):
        tok = signin.mint(self.s, self.tid, 'sid1', 'bank.example', 'signin:bank.example')
        with mock.patch.object(signin, '_now', return_value=time.time() + signin.TTL + 1):
            self.assertIsNone(signin.peek(self.s, tok))
            self.assertIsNone(signin.take(self.s, tok))
        self.assertIsNone(signin.take(self.s, 'not-a-token'))

    def test_two_presses_at_once_spend_it_once(self):
        tok = signin.mint(self.s, self.tid, 'sid1', 'bank.example', 'signin:bank.example')
        got = []
        ts = [threading.Thread(target=lambda: got.append(signin.take(self.s, tok))) for _ in range(6)]
        for t in ts: t.start()
        for t in ts: t.join()
        self.assertEqual(sum(1 for g in got if g), 1)


class FakePage:
    """A stand-in for the browser tab: where it is, what it has, and everything typed into it."""
    def __init__(self, href='https://login.bank.example/', password=True, user=True, top=True, frames=(), moves_to=None, two_step=False):
        self.href, self.pw, self.user, self.top, self.frames_, self.moves_to, self.two_step = href, password, user, top, list(frames), moves_to, two_step
        self.typed, self.focus, self.looks = [], None, 0
    def fields(self, want=''):
        self.looks += 1
        if want: self.focus = want
        return {'href': self.href, 'origin': self.href, 'top': self.top, 'password': self.pw, 'user': self.user, 'frames': self.frames_,
                'focused': bool(want) and (self.pw if want == 'password' else self.user)}
    def js(self, expr):
        if self.moves_to: self.href = self.moves_to                 # the page navigated after the box was focused
        return {'href': self.href, 'password': self.focus == 'password'}
    def type(self, text): self.typed.append((self.focus, text))
    def enter(self):
        self.typed.append((self.focus, '<enter>'))
        if self.two_step and self.focus == 'user': self.pw = True


class Filling(unittest.TestCase):
    def test_it_types_into_the_pinned_site(self):
        p = FakePage()
        signin.fill_page(p, 'bank.example', USER, PW)
        self.assertEqual(p.typed, [('user', USER), ('password', PW), ('password', '<enter>')])

    def test_a_two_step_sign_in_waits_for_its_password_page(self):
        p = FakePage(password=False, two_step=True)
        with mock.patch.object(signin.time, 'sleep'): signin.fill_page(p, 'bank.example', USER, PW, wait=5)
        self.assertEqual(p.typed, [('user', USER), ('user', '<enter>'), ('password', PW), ('password', '<enter>')])

    def test_another_site_gets_nothing(self):
        for p in (FakePage(href='https://bank.example.evil.example/'), FakePage(href='https://evil.example/'), FakePage(top=False),
                  FakePage(href='http://bank.example/')):
            with self.assertRaises(signin.SignInError): signin.fill_page(p, 'bank.example', USER, PW)
            self.assertEqual(p.typed, [])

    def test_a_pinned_origin_gets_it_and_no_other_port_scheme_or_name(self):
        for href in ('http://localhost:18742/login', 'https://localhost:18741/login', 'http://127.0.0.1:18741/login'):
            p = FakePage(href=href)
            with self.assertRaises(signin.SignInError): signin.fill_page(p, 'http://localhost:18741', USER, PW)
            self.assertEqual(p.typed, [], href)
        p = FakePage(href='http://localhost:18741/login', moves_to='http://localhost:18742/login')     # ...nor one that moves to another port
        with self.assertRaises(signin.SignInError): signin.fill_page(p, 'http://localhost:18741', USER, PW)
        self.assertNotIn(PW, [t for _, t in p.typed])
        p = FakePage(href='http://localhost:18741/login')
        signin.fill_page(p, 'http://localhost:18741', USER, PW)
        self.assertIn(('password', PW), p.typed)

    def test_a_site_that_answers_the_sign_in_with_a_refusal_did_not_take_it(self):
        """The walk's portal answered the typed sign-in with 401 and a page with no password box - read as "signed in"."""
        class Page:
            def __init__(self, status): self.status = status
            def fields(self, want=''): return {'top': True, 'href': 'http://localhost:18742/login', 'password': False, 'status': self.status}
        with mock.patch.object(signin.time, 'sleep'):
            self.assertFalse(signin.accepted(Page(401), 'localhost', wait=0)); self.assertFalse(signin.accepted(Page(403), 'localhost', wait=0))
            self.assertTrue(signin.accepted(Page(200), 'localhost', wait=0))

    def test_a_page_that_moves_under_the_password_gets_no_password(self):
        p = FakePage(moves_to='https://evil.example/')
        with self.assertRaises(signin.SignInError): signin.fill_page(p, 'bank.example', USER, PW)
        self.assertNotIn(PW, [t for _, t in p.typed])

    def test_a_form_that_also_asks_for_a_third_box_says_so_instead_of_blaming_the_password(self):
        """A portal's sign-in asked for a Customer ID beside the email and password; Taskuary keeps two, the form stayed up, and the
        saved password was called wrong (the browser-agent walk, 2026-11-04). The box it also needs is named."""
        p = FakePage(); f = p.fields
        p.fields = lambda want='': {**f(want), 'others': ['Customer ID']}
        out = signin.fill_page(p, 'bank.example', USER, PW)
        self.assertEqual(out['others'], ['Customer ID'])
        said = signin.refused('bank.example', out['others'])
        self.assertIn("bank.example also asks for 'Customer ID'", said); self.assertNotIn('did not accept that password', said)
        self.assertEqual(signin.refused('bank.example', []), 'bank.example did not accept that password')

    def test_a_saved_sign_in_with_no_user_name_says_so_instead_of_blaming_the_password(self):
        """A sign-up whose user name no box named (a wizard asked the email a page earlier) is kept with its password alone. Signing in with
        it, only the password went in, the form stayed up, and the owner was told "The saved password ... did not work" - it was right."""
        class Page(FakePage):
            def __init__(self): super().__init__(); self.cleared = False
            def js(self, expr): return {} if expr == signin.CLEAR else super().js(expr)
            def close(self): pass
        s = MemoryStore(); tid = Factory(s).task('Market data'); signin.save(s, 'https://login.bank.example', '', PW)
        with mock.patch.object(signin, 'connect', return_value=Page()), mock.patch.object(browserview, 'filling', mock.MagicMock()), \
             mock.patch.object(signin, 'SETTLE', 0), mock.patch.object(signin, 'accepted', return_value=False), \
             mock.patch.object(signin, 'asks_code', return_value=False):
            asked = []
            signin._auto(s, tid, 'sess1', 'bank.example', 'signin:bank.example', signin.type_in, lambda said=None: asked.append(said), origin='https://login.bank.example')
        said = ' '.join(c['Body'] for c in s.list_comments(tid))
        self.assertIn('user name', said); self.assertNotIn('did not work', said)
        self.assertEqual(asked, [], 'a saved sign-in the site refused goes back to the agent, never to him')

    def test_a_third_box_the_vault_keeps_is_filled_by_its_label_before_the_user_name(self):
        p = FakePage(); f = p.fields
        def fields(want=''):
            d = f(want if not want.startswith('other:') else '')
            if want.startswith('other:'): p.focus = want; d['focused'] = True
            return {**d, 'others': [] if any(w == 'other:Account code' for w, _ in p.typed) else ['Account code']}
        p.fields = fields
        out = signin.fill_page(p, 'bank.example', USER, PW, extra={'account CODE': 'NW-0042'})
        self.assertEqual(p.typed[:3], [('other:Account code', 'NW-0042'), ('user', USER), ('password', PW)])
        self.assertEqual(out['others'], [])

    def test_a_post_form_is_never_typed_into_or_sent_by_the_saved_sign_in(self):
        """Walk 11 (2026-11-23): on a news site's submit page - title, address and text boxes, a user-name box elsewhere, no password - the saved
        user name went into the title and Enter sent the post. A form that asks more than a sign-in (FIELDS `loose`) gets nothing typed."""
        p = FakePage(href='https://news.example/submit', password=False, user=True, two_step=True); f = p.fields
        p.fields = lambda want='': {**f(want), 'loose': 3}
        with mock.patch.object(signin.time, 'sleep'), self.assertRaises(signin.SignInError) as e: signin.fill_page(p, 'news.example', USER, PW, wait=1)
        self.assertEqual(p.typed, []); self.assertIn('nothing was typed or sent', str(e.exception))

    def test_a_password_form_that_also_holds_a_post_body_is_never_sent(self):
        """A sign-in box and a post's body in ONE form: nothing typed. The last look before the press reads the focused box's form too - a body
        that appears there under the fill stops it before Enter."""
        p = FakePage(); f = p.fields
        p.fields = lambda want='': {**f(want), 'loose': 1}
        with self.assertRaises(signin.SignInError): signin.fill_page(p, 'bank.example', USER, PW)
        self.assertEqual(p.typed, [])
        p = FakePage(); js = p.js
        p.js = lambda expr: {**js(expr), 'loose': True}
        with self.assertRaises(signin.SignInError): signin.fill_page(p, 'bank.example', USER, PW)
        self.assertNotIn(PW, [t for _, t in p.typed]); self.assertNotIn('<enter>', [t for _, t in p.typed])

    def test_a_real_sign_in_form_still_fills_from_the_vault(self):
        p = FakePage(); f = p.fields
        p.fields = lambda want='': {**f(want), 'loose': 0}
        signin.fill_page(p, 'bank.example', USER, PW)
        self.assertEqual(p.typed, [('user', USER), ('password', PW), ('password', '<enter>')])

    def test_only_a_password_or_a_code_box_makes_a_sign_in_page_and_an_unreadable_one_is_none(self):
        class Page:
            def __init__(self, f): self.f = f
            def fields(self, want=''): return self.f
        self.assertFalse(signin.shows_signin('s1', conn=Page({'top': True, 'user': True})), 'a box that reads as a user name is no sign-in')
        self.assertTrue(signin.shows_signin('s1', conn=Page({'top': True, 'password': True})))
        self.assertTrue(signin.shows_signin('s1', conn=Page({'top': True, 'otp': True})))
        class Gone:
            def fields(self, want=''): raise signin.SignInError('the page did not let Taskuary look at it')
        self.assertIsNone(signin.shows_signin('s1', conn=Gone()))

    def test_a_form_inside_another_sites_frame_is_refused_and_said(self):
        p = FakePage(password=False, user=False, frames=['https://idp.evil.example/login'])
        with self.assertRaises(signin.SignInError) as e: signin.fill_page(p, 'bank.example', USER, PW)
        self.assertIn('frame from another site', str(e.exception))
        self.assertEqual(p.typed, [])


class Asking(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore(); self.tid = Factory(self.s).task('Pay the toll'); self.sid = 'sess1'
        signin._TRIED.clear()
        self.logs = []; self.h = logger.add(lambda m: self.logs.append(str(m)), level='DEBUG')

    def tearDown(self): logger.remove(self.h)

    def everything_written(self) -> str:
        rows = [self.s._rows(f'SELECT * FROM {t}') for t in ('audit', 'comment', 'worker_event', 'signin_token')]
        vault_rows = self.s._rows('SELECT * FROM signin_vault')
        return json.dumps(rows, default=str) + json.dumps(vault_rows, default=str) + '\n'.join(self.logs)

    def wait_for(self, pred, secs=5):
        self.assertTrue(until(pred, secs))

    def test_the_site_is_the_pages_not_the_agents_word(self):
        with on_page('https://login.bank.example/'): out = signin.needs(self.s, self.tid, self.sid, 'evil.example')
        self.assertEqual(out, {'site': 'bank.example', 'auto': False})
        req = ws.status(self.s, self.tid)['requests'][-1]
        self.assertEqual((req['request_id'], req['text']), ('signin:bank.example', 'Sign in to bank.example to continue'))
        self.assertEqual(signin.pending(self.s, self.tid)['site'], 'bank.example')
        self.assertEqual(signin.phone_line(self.s, self.tid), 'Sign in to bank.example on your PC to continue')

    def test_a_page_that_makes_accounts_asks_for_one_where_none_is_saved(self):
        """Walk 12: a hand-over on a page with a sign-in form beside a create-account form read "Sign in to ... to continue" - there was no
        account. The ask says the step the page shows: an account to make where nothing is saved, the code where it asks a code."""
        class Shape:
            def __init__(self, f): self.f = f
            def fields(self, want=''): return self.f
            def close(self): pass
        two_forms = {'top': True, 'password': True, 'user': True, 'fresh': True}
        with on_page('https://news.example/login'), mock.patch.object(signin, 'connect', return_value=Shape(two_forms)):
            signin.needs(self.s, self.tid, self.sid, 'news.example', watch=None)
        self.assertEqual(signin.pending(self.s, self.tid)['text'], 'Make an account on news.example (or sign in, if you have one) to continue')
        self.assertEqual(signin.phone_line(self.s, self.tid), 'Make an account on news.example (or sign in, if you have one) on your PC to continue')
        self.assertEqual(signin.step_words(self.sid, 'news.example', conn=Shape({'top': True, 'otp': True})), 'Type the code news.example asks for to continue')
        signin.save(self.s, 'news.example', 'alexd', PW)
        self.assertEqual(signin.step_words(self.sid, 'news.example', signin.saved(self.s, 'news.example'), conn=Shape(two_forms)), 'Sign in to news.example to continue')

    def test_a_sign_in_he_saved_by_the_sites_name_is_typed_on_its_login_page_under_it(self):
        """The owner, 2026-12-17: he saved a portal's sign-in under its name, told the agent it was in the vault, and was asked to sign in
        again - the login page is on a name under the site, and the saved sign-in was kept for the bare name's address alone."""
        class Shape:
            def fields(self, want=''): return {'top': True, 'password': True, 'user': True, 'fresh': True}
            def close(self): pass
        signin.save(self.s, 'portal.example', 'alexd', PW, origin=signin.origin_from('portal.example'))
        typed = []
        with on_page('https://login.portal.example/sign-in'), mock.patch.object(signin, 'connect', return_value=Shape()):
            out = signin.needs(self.s, self.tid, self.sid, 'portal.example', fill=lambda *a, **k: typed.append(k.get('origin')), watch=None)
            out['typed'].wait(5)
        self.assertTrue(out['auto']); self.assertEqual(typed, ['https://login.portal.example'])
        self.assertIsNone(signin.usable(self.s, 'portal.example', 'http://login.portal.example'), 'never on plain http')
        self.assertIsNone(signin.usable(self.s, 'portal.example', 'https://portal.example.evil.example'), 'never on a lookalike')
        signin.save(self.s, 'https://app.portal.example/login', 'alexd', PW)        # ...one kept from an address stays on that address
        self.assertIsNone(signin.usable(self.s, 'portal.example', 'https://login.portal.example'))

    def test_a_saved_sign_in_the_site_took_is_typed_again_when_asked_and_a_refused_one_is_not(self):
        """His clock-out, 2026-12-30: the password went in, the phone check after it timed out, and three times he said to do it again he was handed
        "your step" instead of the saved sign-in being typed."""
        class Shape:
            def fields(self, want=''): return {'top': True, 'password': True, 'user': True}
            def close(self): pass
        signin.save(self.s, 'https://login.bank.example', USER, PW); typed, asked, real = [], [], signin._ask
        def took(*a, **k): typed.append('took')
        def not_taken(*a, **k): typed.append('refused'); raise signin.NotAccepted('the form stayed up')
        def ask(fill):
            with on_page('https://login.bank.example/signin'), mock.patch.object(signin, 'connect', return_value=Shape()), \
                    mock.patch.object(signin, '_ask', side_effect=lambda *a: (asked.append(a[5]), real(*a))):
                out = signin.needs(self.s, self.tid, self.sid, 'bank.example', fill=fill, watch=None)
                if out['auto']: self.assertTrue(out['typed'].wait(10))
            return out['auto']
        self.assertEqual([ask(took), ask(took), ask(not_taken), ask(took)], [True, True, True, False])
        self.assertEqual(typed, ['took', 'took', 'refused'])
        self.assertIn('did not go in minutes ago, so it was not typed again', ' '.join(asked))

    def test_a_password_a_sign_up_only_sent_is_never_typed_as_a_sign_in(self):
        """Walk 13: a sign-up the site never took left the password it was sent kept, unconfirmed; the agent then handed over "Create the account"
        on the same page, and the app typed that password as the saved sign-in - for an account that did not exist - the band reading "Taskuary
        is signing in". Only a sign-in a site has let past is typed; once the site takes the form it is one."""
        from taskuary import ledger
        class Shape:
            def fields(self, want=''): return {'top': True, 'password': True, 'user': True, 'fresh': True}
            def close(self): pass
        signin.save(self.s, 'https://news.example', 'nwfin_seats', PW, by='taskuary', task=self.tid)
        typed = []
        with on_page('https://news.example/login'), mock.patch.object(signin, 'connect', return_value=Shape()):
            out = signin.needs(self.s, self.tid, self.sid, 'news.example', fill=lambda *a, **k: typed.append(a), what='Create the account', watch=None)
            self.assertFalse(out['auto']); self.assertEqual(typed, [])
            self.assertEqual(signin.pending(self.s, self.tid)['text'], f'{ws.NAMED_STEP} on news.example: Create the account')
            self.assertIsNone(signin.usable(self.s, 'news.example'))
            self.assertTrue(signin.step_words(self.sid, 'news.example', signin.usable(self.s, 'news.example'), conn=Shape()).startswith('Make an account'))
        ledger.account(self.s, 'news.example', 'nwfin_seats', signin.MADE, self.tid)
        self.assertIsNotNone(signin.usable(self.s, 'news.example'), 'a sign-up form the site took is a sign-in to try')

    def test_no_sign_in_page_no_fill_ever(self):
        with on_page('http://bank.example/'): out = signin.needs(self.s, self.tid, self.sid, 'bank.example')
        self.assertEqual(out['site'], '')
        self.assertIsNone(signin.pending(self.s, self.tid))
        with self.assertRaises(LookupError): signin.link(self.s, self.tid)

    def test_save_is_ticked_and_a_sign_in_that_did_not_go_in_is_not_kept(self):
        # the owner, 2026-12-17: "of course it should save in cookies and in the vault both"
        self.assertNotIn('name="save"', signin.form_html('bank.example', 15))        # ...no choice: it is always kept
        with on_page('https://login.bank.example/'): signin.needs(self.s, self.tid, self.sid)
        typed = []
        tok = signin.link(self.s, self.tid)['url'].rsplit('/', 1)[1]
        out = signin.by_owner(self.s, tok, USER, PW, False, fill=lambda *a, **k: typed.append(a))
        self.assertEqual((out['saved'], typed), (False, [(self.sid, 'bank.example', USER, PW)]))
        self.assertIsNone(signin.saved(self.s, 'bank.example'))
        self.assertNotIn(PW, self.everything_written())

    def test_a_ticked_save_is_sealed_and_fills_by_itself_next_time(self):
        with on_page('https://login.bank.example/'): signin.needs(self.s, self.tid, self.sid)
        tok = signin.link(self.s, self.tid)['url'].rsplit('/', 1)[1]
        with on_page('https://login.bank.example/'): self.assertTrue(signin.by_owner(self.s, tok, USER, PW, True, fill=lambda *a, **k: None)['saved'])
        row = signin.saved(self.s, 'bank.example')
        self.assertTrue(vault.sealed(row['Secret']) and vault.sealed(row['User']))
        self.assertEqual(vault.unseal(row['Secret']), PW)
        # ...the agent asks again on another task, on the same site: the server types it, the owner does nothing
        t2, typed = Factory(self.s).task('Pay the next toll'), []
        with on_page('https://login.bank.example/signin'): out = signin.needs(self.s, t2, 'sess2', 'bank.example', fill=lambda *a, **k: typed.append(a))
        self.assertTrue(out['auto'])
        self.wait_for(lambda: any(r['Action'] == 'signin_fill' and r['EntityId'] == t2 for r in self.s._rows('SELECT * FROM audit')))
        self.assertEqual(typed, [('sess2', 'bank.example', USER, PW)])
        audit = [json.loads(r['Detail']) for r in self.s._rows("SELECT * FROM audit WHERE Action='signin_fill' AND EntityId=?", (t2,))]
        self.assertEqual(audit, [{'site': 'bank.example', 'how': 'vault', 'ok': True}])
        self.assertIsNotNone(signin.saved(self.s, 'bank.example')['LastUsed'])
        self.assertNotIn(PW, self.everything_written())
        self.assertNotIn(PW, json.dumps(signin.listing(self.s)))
        # ...and a site that took it and asks AGAIN minutes later has it typed again
        with on_page('https://login.bank.example/signin'): self.assertTrue(signin.needs(self.s, t2, 'sess2', fill=lambda *a, **k: typed.append(a))['auto'])

    def test_a_saved_sign_in_goes_straight_in_and_never_asks_the_owner(self):
        """The owner's ruling (2026-11-05): with the sign-in saved, the run goes straight in. An open `signin:` ask is what draws the
        browser on the owner's screen, so none is ever raised - not even for the seconds the server types."""
        signin.save(self.s, 'https://login.bank.example', USER, PW)
        class Chat:
            sid, alive, task_id = 'sess1', True, None
            def __init__(self): self.said = []
            def send_prompt(self, text, as_owner=True): self.said.append(text)
        sess, typed, raised, rec = Chat(), [], [], ws.record
        sess.task_id = self.tid
        def spy(store, tid, sid, kind, request_id=None, *a, **k):
            if kind == 'input_needed': raised.append(request_id)
            return rec(store, tid, sid, kind, request_id, *a, **k)
        def fill(*a, **k):
            raised.append(('open while typing', signin.pending(self.s, self.tid))); typed.append(a)
        with on_page('https://login.bank.example/'), mock.patch.dict('taskuary.terminal.SESSIONS', {'sess1': sess}),              mock.patch.object(ws, 'record', spy):
            self.assertTrue(signin.needs(self.s, self.tid, 'sess1', 'bank.example', fill=fill)['auto'])
            # ...the answer that handed the sign-in over is filed a moment after the ask (general._file), as the saved one goes in
            from taskuary import conversation, general
            self.s.add_comment(self.tid, 'assistant', general.ASSISTANT_TYPE, 'The sign-in page is open. Once you have signed in I will read the balance.')
            self.wait_for(lambda: sess.said)
        # ...and the agent's answer stands as it said it: Taskuary never takes it back for a line of its own (locked rule 6)
        with mock.patch.dict('taskuary.terminal.SESSIONS', clear=True):
            turn = next(x for x in reversed(conversation.items(self.s, self.tid)['items']) if x['kind'] == 'turn')
        self.assertEqual(chatlog.turn_words(turn), 'The sign-in page is open. Once you have signed in I will read the balance.')
        self.assertFalse([st for st in turn.get('steps') or [] if 'saved sign-in' in st['text']], 'no Taskuary line in its place')
        self.assertEqual(typed, [('sess1', 'bank.example', USER, PW)])
        self.assertEqual(raised, [('open while typing', None)])
        self.assertIsNone(signin.pending(self.s, self.tid))
        self.assertEqual(sess.said, ["Signed in to bank.example. Taskuary signed in with the owner's saved sign-in; the owner did nothing on the page."])

    def test_while_the_saved_sign_in_is_typed_the_chat_reads_at_work_over_the_answer_that_handed_it_over(self):
        """Recorded on the real CLI (the browser audit, 2026-11-15): the agent's turn ended asking for the sign-in, its answer was filed, and
        for the ~3 s Taskuary typed the saved one the chat's payload said nothing was at work - the header read "agent waiting on you" with
        nothing on him. A turn whose answer is filed after the newest hand-over is finished, but the typing is a hand-over on its way to the
        next turn (general.starting): the chat reads at work from the start of the typing until the agent is told."""
        import threading
        from taskuary import conversation, general
        signin.save(self.s, 'https://login.bank.example', USER, PW)
        class Chat:
            sid, alive, task_id = 'sess1', True, self.tid
            def __init__(self): self.said = []
            def send_prompt(self, text, as_owner=True): self.said.append(text)
        sess, typing, go = Chat(), threading.Event(), threading.Event()
        def fill(*a, **k): typing.set(); go.wait(10)
        def working():     # ...read as the chat reads it, the turn at work its last
            with mock.patch.dict('taskuary.terminal.SESSIONS', clear=True):
                c = conversation.items(self.s, self.tid); turn = next(x for x in reversed(c['items']) if x['kind'] == 'turn')
                return c['working'] and turn['state'] in ('starting', 'working')
        conversation.hear(self.s, self.tid, turn=True)          # ...the turn that asks for it
        with on_page('https://login.bank.example/'), mock.patch.dict('taskuary.terminal.SESSIONS', {'sess1': sess}):
            self.assertTrue(signin.needs(self.s, self.tid, 'sess1', 'bank.example', fill=fill)['auto'])
            self.s.add_comment(self.tid, 'assistant', general.ASSISTANT_TYPE, 'I need the site signed in to go on.')
            self.assertTrue(typing.wait(10))
            self.assertTrue(working(), 'at work while the saved sign-in is typed, over the answer that handed it over')
            # ...and the chat's session says so of itself, where the header and the rail read it: not parked waiting on him
            parked = general.GeneralSession.__new__(general.GeneralSession)
            parked.alive, parked.busy, parked.spoke, parked.task_id, parked.store = True, False, True, self.tid, self.s
            self.assertFalse(parked.waiting(), 'the session is not waiting on him while the saved sign-in is typed')
            go.set(); self.wait_for(lambda: sess.said)
            self.wait_for(lambda: not general.starting(self.s, self.tid), secs=15)
        self.assertTrue(parked.waiting(), 'and waits on him again once it has handed on')

    def test_while_the_saved_sign_in_is_typed_the_task_is_at_work_not_done(self):
        """Seen in the browser round (2026-11-14): for the seconds a saved sign-in was typed the agent's turn had ended and nothing of its
        own was at work, so the header read "agent done" with Mark done lit. Something IS doing the next step: the task reads at work from
        the moment the typing starts until it has handed on - to the agent's next turn, or to the owner where it did not go in."""
        import threading
        from taskuary import general
        signin.save(self.s, 'https://login.bank.example', USER, PW)
        class Chat:
            sid, alive, task_id = 'sess1', True, self.tid
            def __init__(self): self.said, self.during = [], None
            def send_prompt(s, text, as_owner=True): s.said.append(text)
            def phase(s): return 'parked'                      # told, and its turn not yet at work: the beat this holds through
        sess, typing, go = Chat(), threading.Event(), threading.Event()
        def fill(*a, **k): typing.set(); go.wait(10)
        self.assertFalse(general.starting(self.s, self.tid))
        with on_page('https://login.bank.example/'), mock.patch.dict('taskuary.terminal.SESSIONS', {'sess1': sess}), mock.patch.object(signin, 'HANDED_ON', 1.5):
            self.assertTrue(signin.needs(self.s, self.tid, 'sess1', 'bank.example', fill=fill)['auto'])
            self.assertTrue(typing.wait(10))
            self.assertTrue(general.starting(self.s, self.tid), 'at work while the saved sign-in is typed')
            self.assertTrue(general.working(self.s, self.tid))
            go.set(); self.wait_for(lambda: sess.said)
            # ...and through the beat between "signed in" told and the agent's next turn at work (2-3 s of "agent waiting on you" over a turn
            # with no words, watched on the real CLI 2026-11-15) - then let go, by itself, where no turn begins
            self.assertTrue(stays(lambda: general.starting(self.s, self.tid), .5), 'still at work in the beat after the agent is told')
            self.wait_for(lambda: not general.starting(self.s, self.tid), secs=15)
        # ...and one that does not go in hands on to the agent, to find the way past it: nothing is left reading at work
        def boom(*a, **k): raise signin.NotAccepted('bank.example kept its sign-in form up')
        signin._TRIED.clear(); sess.said.clear()
        with on_page('https://login.bank.example/'), mock.patch.dict('taskuary.terminal.SESSIONS', {'sess1': sess}):
            signin.needs(self.s, self.tid, 'sess1', fill=boom, watch=None)
            self.wait_for(lambda: sess.said, secs=15)
        self.wait_for(lambda: not general.starting(self.s, self.tid), secs=15)

    def test_a_saved_sign_in_that_does_not_go_in_goes_back_to_the_agent(self):
        """The vendor walk, 2026-11-19: "The saved sign-in for 127.0.0.7 did not work - sign in on the page" was handed to the owner for an account
        the agent itself had made minutes before - he never had its password, and the agent sat idle on him. A refused saved sign-in is the
        agent's to get past first (a reset, the emailed code, a sign-up never finished); nothing is asked of him."""
        signin.save(self.s, 'https://login.bank.example', USER, PW)
        def boom(*a, **k): raise signin.NotAccepted('bank.example kept its sign-in form up')
        class Chat:
            sid, alive, task_id = 'sess1', True, self.tid
            def __init__(self): self.said = []
            def send_prompt(s, text, as_owner=True, **k): s.said.append(text)
        sess = Chat()
        with on_page('https://login.bank.example/'), mock.patch.dict('taskuary.terminal.SESSIONS', {'sess1': sess}):
            self.assertTrue(signin.needs(self.s, self.tid, 'sess1', fill=boom, watch=None)['auto'])
            self.wait_for(lambda: sess.said)
        self.assertIsNone(signin.pending(self.s, self.tid), 'nothing is handed to him')
        self.assertIn('did not go in', sess.said[0]); self.assertIn('`browser` with act signup', sess.said[0])
        # ...told as facts, the way on its tool's - never how to work ("Find the way past it yourself first ... Only a step nobody but ...")
        self.assertNotIn('yourself', sess.said[0]); self.assertNotIn('Only a step', sess.said[0])
        # ...and a sign-in kept anew since (the agent reset it) is tried at once, never "asked again within minutes"
        typed = []
        signin.save(self.s, 'https://login.bank.example', USER, 'a-new-one-9!')
        with on_page('https://login.bank.example/'), mock.patch.dict('taskuary.terminal.SESSIONS', {'sess1': sess}):
            self.assertTrue(signin.needs(self.s, self.tid, 'sess1', fill=lambda sid, site, u, pw, **k: typed.append(pw) or {}, watch=None)['auto'])
            self.wait_for(lambda: typed)
        self.assertEqual(typed, ['a-new-one-9!'])

    def test_a_code_asked_after_the_saved_sign_in_is_the_owners_step_and_the_agent_is_not_told_it_is_signed_in(self):
        """The recorded walk, 2026-11-11: the saved password went in, the site asked for an authenticator code nobody keeps, the agent was
        told "Signed in - continue", read the code page, said so and ended its turn - with nothing asked of anyone."""
        signin.save(self.s, 'https://login.bank.example', USER, PW)
        class Chat:
            sid, alive, task_id = 'sess1', True, self.tid
            said = []
            def send_prompt(s, text, as_owner=True): s.said.append(text)
        sess = Chat()
        with on_page('https://login.bank.example/'), mock.patch.dict('taskuary.terminal.SESSIONS', {'sess1': sess}), \
             mock.patch.object(signin, 'asks_code', return_value=True):
            self.assertTrue(signin.needs(self.s, self.tid, 'sess1', 'bank.example', fill=lambda *a, **k: {}, watch=None)['auto'])
            # ...THE CODE STEP IS HIS AT ONCE, on the page: no turn of the agent's is started by Taskuary to hand it over (locked rule 3)
            self.wait_for(lambda: signin.pending(self.s, self.tid))
            self.assertEqual(sess.said, [], 'the agent is not prompted, and never told it is signed in')
        self.assertEqual(sess.said, [])

    def test_a_code_page_handed_over_with_a_saved_sign_in_is_his_step_in_the_agents_words_and_nothing_is_typed(self):
        """The walk, 2026-12-02: a sign-in he did on the page was kept; the agent then handed him the code page ("Enter the 6-digit code ...") and
        it took the saved sign-in's road - "Taskuary is signing in to the site with what it keeps" - then "took the saved sign-in and asks for a
        code", with nothing typed. A page with no sign-in form on it is his step at once, in the agent's own words."""
        signin.save(self.s, 'https://login.bank.example', USER, PW); signin._TRIED.clear()
        class Code:
            def fields(self, want): return {'top': True, 'href': 'https://login.bank.example/code', 'password': False, 'user': True, 'named': False, 'otp': True}
            def close(self): pass
        step = 'Enter the 6-digit code Payworth sent to your phone and select Continue'
        with on_page('https://login.bank.example/code'), mock.patch.object(signin, 'connect', return_value=Code()):
            out = signin.needs(self.s, self.tid, 'sess1', 'bank.example', fill=lambda *a, **k: self.fail('typed on a code page'), what=step, watch=None)
        self.assertEqual((out['site'], out['auto']), ('bank.example', False))
        self.assertTrue(signin.pending(self.s, self.tid)['text'].endswith(step), signin.pending(self.s, self.tid)['text'])

    def test_a_saved_sign_in_is_never_typed_on_another_site(self):
        signin.save(self.s, 'https://login.bank.example', USER, PW)
        typed = []
        with on_page('https://bank-example.example/login'): out = signin.needs(self.s, self.tid, self.sid, 'bank.example', fill=lambda *a, **k: typed.append(a))
        self.assertEqual((out['site'], out['auto']), ('bank-example.example', False))
        self.assertTrue(stays(lambda: typed == [], .1), typed)

    def test_a_saved_sign_in_is_typed_only_on_the_origin_it_was_saved_on(self):
        """A recorded walk: the sign-in kept for one local site (localhost, one port) was typed and sent to another (the next port) - kept by
        HOST, not origin - and the agent was told "signed in" over the site's 401. A saved sign-in is pinned to its exact origin: never another
        port, scheme or subdomain."""
        with on_page('http://localhost:18741/login'): signin.needs(self.s, self.tid, self.sid)
        tok = signin.link(self.s, self.tid)['url'].rsplit('/', 1)[1]
        with on_page('http://localhost:18741/login'): signin.by_owner(self.s, tok, USER, PW, True, fill=lambda *a, **k: None)
        self.assertEqual(signin.saved(self.s, 'localhost')['Origin'], 'http://localhost:18741')
        for i, url in enumerate(('http://localhost:18742/login', 'https://localhost:18741/login')):
            t, typed = Factory(self.s).task(f'Read the other portal {i}'), []
            with on_page(url): out = signin.needs(self.s, t, f'other{i}', fill=lambda *a, **k: typed.append(a), watch=None)
            self.assertFalse(out['auto'], url); self.assertTrue(stays(lambda: typed == [], .1), url)
        t, typed = Factory(self.s).task('Read the portal'), []
        with on_page('http://localhost:18741/home/login'):
            self.assertTrue(signin.needs(self.s, t, 'same', fill=lambda *a, **k: typed.append(k.get('origin')) or {}, watch=None)['auto'])
            self.wait_for(lambda: typed)
        self.assertEqual(typed, ['http://localhost:18741'])
        # ...nor on a sibling name under the same registrable domain
        signin.save(self.s, 'https://login.bank.example/signin', USER, PW)
        typed = []
        with on_page('https://www.bank.example/signin'): out = signin.needs(self.s, Factory(self.s).task('Pay'), 'www', fill=lambda *a, **k: typed.append(a), watch=None)
        self.assertFalse(out['auto']); self.assertTrue(stays(lambda: typed == [], .1), typed)

    def test_a_sign_in_saved_before_origins_were_kept_stays_but_is_never_typed(self):
        """Saved by an older build with its host alone: kept (he can still open it), never typed by Taskuary - his own sign-in on the page pins
        it again."""
        signin.save(self.s, 'https://login.bank.example', USER, PW)
        self.s._exec('UPDATE signin_vault SET Origin=NULL')
        typed = []
        with on_page('https://login.bank.example/'): out = signin.needs(self.s, self.tid, self.sid, fill=lambda *a, **k: typed.append(a), watch=None)
        self.assertFalse(out['auto']); self.assertTrue(stays(lambda: typed == [], .1), typed)
        self.assertIsNotNone(signin.saved(self.s, 'bank.example'))
        self.assertEqual(signin.pending(self.s, self.tid)['text'], 'Sign in to bank.example to continue')

    def test_the_agent_is_told_only_that_it_is_signed_in(self):
        class Chat:
            sid, alive, task_id = 'sess1', True, None
            def __init__(self): self.said = []
            def send_prompt(self, text, as_owner=True): self.said.append((text, as_owner))
        sess = Chat(); sess.task_id = self.tid
        with on_page('https://login.bank.example/'), mock.patch.dict('taskuary.terminal.SESSIONS', {'sess1': sess}):
            signin.needs(self.s, self.tid, 'sess1')
            self.assertFalse(ws.status(self.s, self.tid)['requests'][-1]['choices'])     # no presses: the question and its link (2026-11-03)
            tok = signin.link(self.s, self.tid)['url'].rsplit('/', 1)[1]
            signin.by_owner(self.s, tok, USER, PW, False, fill=lambda *a, **k: None)
            self.wait_for(lambda: sess.said)
            self.wait_for(lambda: not ws.status(self.s, self.tid)['requests'])
        self.assertEqual(sess.said, [('Signed in to bank.example. The owner signed in on the page themselves.', False)])

    def test_a_failed_fill_is_audited_without_the_secret(self):
        with on_page('https://login.bank.example/'): signin.needs(self.s, self.tid, self.sid)
        tok = signin.link(self.s, self.tid)['url'].rsplit('/', 1)[1]
        def boom(*a, **k): raise signin.SignInError('the page is no longer on bank.example - nothing was typed')
        with self.assertRaises(signin.SignInError): signin.by_owner(self.s, tok, USER, PW, True, fill=boom)
        self.assertIsNone(signin.saved(self.s, 'bank.example'))                        # a sign-in that did not go in is not kept
        self.assertNotIn(PW, self.everything_written())

    def test_no_keychain_no_save(self):
        with mock.patch.dict(os.environ, {'TASKUARY_VAULT': 'plain'}), self.assertRaises(ValueError): signin.save(self.s, 'https://login.bank.example', USER, PW)
        self.assertIsNone(signin.saved(self.s, 'bank.example'))


class WatchPage:
    """The task's tab as Taskuary's own DevTools connection sees it while it watches a sign-in: `pages` is what each look reads, in turn;
    `sent` is what the page's script hands over (one capture per look) - the owner's typing, sent with the form."""
    def __init__(self, pages, sent=()):
        self.pages, self.sent, self.calls = list(pages), list(sent), []
    def call(self, method, params=None, **kw): self.calls.append(method); return {}
    def js(self, expr): return None
    def fields(self, want=''): return self.pages.pop(0) if len(self.pages) > 1 else self.pages[0]
    def drain(self):
        if not self.sent: return []
        return [{'method': 'Runtime.bindingCalled', 'params': {'name': '__tqSignin', 'payload': json.dumps(self.sent.pop(0))}}]
    def close(self): pass


def form(href, password=True, user=True): return {'top': True, 'href': href, 'password': password, 'user': user, 'otp': False}


class StaleTab(unittest.TestCase):
    def test_a_tab_id_agent_browser_left_stale_falls_to_the_page_the_browser_holds(self):
        """agent-browser's .target kept a tab id after the tab was replaced: the attach reached nothing, so neither a fill nor a watch saw
        the sign-in page (the browser-agent walk, 2026-11-03)."""
        c = signin.Cdp.__new__(signin.Cdp)
        infos = [{'targetId': 'NEWTAB', 'type': 'page', 'url': 'chrome://newtab/'}, {'targetId': 'LIVE', 'type': 'page', 'url': 'https://login.bank.example/'},
                 {'targetId': 'W', 'type': 'service_worker', 'url': 'https://bank.example/sw.js'}]
        c.call = lambda m, p=None, top=False, timeout=10.0: {'targetInfos': infos}
        self.assertEqual(c.tab('GONE'), 'LIVE')
        self.assertEqual(c.tab('NEWTAB'), 'NEWTAB')                 # still there: agent-browser's word stands


class TheOwnerSignsInOnThePage(Asking):
    """The owner, 2026-11-03: no card, no Signed in press - "when we have browser it should just save what i type in". The ask is the
    question alone; the page going past the sign-in is the signal, and what the owner sent on the form is sealed to the vault for next time."""
    def ask(self, sess):
        with on_page('https://login.bank.example/signin'), mock.patch.dict('taskuary.terminal.SESSIONS', {'sess1': sess}):
            signin.needs(self.s, self.tid, 'sess1', watch=None)
        return signin.pending(self.s, self.tid)

    def chat(self):
        class Chat:
            sid, alive = 'sess1', True
            def __init__(s, tid): s.said, s.task_id = [], tid
            def send_prompt(s, text, as_owner=True): s.said.append(text); s.open_then = bool(signin.pending(self.s, self.tid))
        return Chat(self.tid)

    def test_a_password_page_still_loading_is_not_taken_for_signed_in(self):
        """The owner, 2026-11-05: between a site's user-name page and its password page, one look found no user box and no password box at
        another address - the agent was told "signed in" on the password page, and nothing watched when the owner did sign in. Past is
        past only once it stays past (PAST_STEADY looks in a row)."""
        sess = self.chat(); p = self.ask(sess)
        loading = form('https://login.bank.example/password', False, False)
        page = WatchPage([form('https://login.bank.example/signin', password=False), loading, form('https://login.bank.example/password', user=False), form('https://login.bank.example/password', user=False)]
                         + [form('https://app.bank.example/home', False, False)] * signin.PAST_STEADY)
        with mock.patch.dict('taskuary.terminal.SESSIONS', {'sess1': sess}):
            self.assertTrue(signin.watch(self.s, self.tid, 'sess1', 'bank.example', p['request_id'], conn=page, every=0))
        self.assertEqual(sess.said, [], 'his step stands until his I\'m done (locked rule 5)'); self.assertTrue(signin.pending(self.s, self.tid))
        self.assertEqual(page.pages, [form('https://app.bank.example/home', False, False)])   # ...it read through to the page past it

    def test_a_sign_in_that_gets_through_with_no_hand_over_is_kept_in_the_vault_too(self):
        """The owner, 2026-12-17: an agent signed in to a portal in its browser, the cookies were kept and the vault had nothing - the next
        chat was asked to sign in again. Any sign-in that gets past the page is sealed too, once; the same one again is not kept twice."""
        def run():
            page = WatchPage([form('https://login.bank.example/signin')] + [form('https://app.bank.example/home', False, False)] * signin.PAST_STEADY,
                             sent=[{'u': USER, 'p': PW, 'href': 'https://login.bank.example/signin'}])
            looks = iter([True] * (signin.PAST_STEADY + 3))
            signin.keep_any(self.s, self.tid, 'sess1', conn=page, every=0, open_=lambda: next(looks, False))
        # The same credentials were saved against the portal before its redirect.
        signin.save(self.s, 'https://app.bank.example', USER, PW)
        self.assertIsNone(signin.pending(self.s, self.tid)); run()
        row = signin.saved(self.s, 'bank.example')
        self.assertEqual((row['Origin'], vault.unseal(row['Secret']), vault.unseal(row['User'])), ('https://login.bank.example', PW, USER))
        n = sum('to the vault' in c['Body'] for c in self.s.list_comments(self.tid))
        self.assertEqual(n, 1); run()
        self.assertEqual(sum('to the vault' in c['Body'] for c in self.s.list_comments(self.tid)), 1)
        self.assertNotIn(PW, self.everything_written())

    def test_an_account_picked_off_a_list_is_kept_with_its_name_by_a_browser_that_had_no_page_yet(self):
        """The owner, 2026-12-31: "did not save my login to google why???" - he picked his account off the site's list and typed only the password,
        kept with no name on it; and the browser, asked once as it started, had no page to listen to, so his next sign-in was not heard at all."""
        signin.save(self.s, 'bank.example', '', PW, origin='https://login.bank.example')
        page = WatchPage([form('https://login.bank.example/pwd', user=False)] + [form('https://app.bank.example/home', False, False)] * signin.PAST_STEADY,
                         sent=[{'u': '', 'who': USER, 'p': PW, 'href': 'https://login.bank.example/pwd'}])
        looks, tries = iter([True] * (signin.PAST_STEADY + 5)), iter([signin.SignInError("the task's browser has no page open")] * 2 + [page])
        def connect(_):
            if isinstance(got := next(tries), Exception): raise got
            return got
        with mock.patch.object(signin, 'connect', connect), mock.patch.object(page, 'close', create=True): signin.keep_any(self.s, self.tid, 'sess1', every=0, open_=lambda: next(looks, False))
        rows = signin.accounts(self.s, 'bank.example')
        self.assertEqual([(vault.unseal(r['User']), vault.unseal(r['Secret'])) for r in rows], [(USER, PW)], 'one account, the nameless one now named')
        # ...what he typed is his word over what the page shows; another password with no name on it is left as it is
        signin._TYPED.pop('t', None); at = 'https://login.bank.example/x'; self.addCleanup(signin._TYPED.pop, 't', None)
        signin.heard('t', 'bank.example', {'u': 'typed', 'href': at}); signin.heard('t', 'bank.example', {'who': 'help@bank.example', 'p': PW, 'href': at})
        self.assertEqual(signin._TYPED['t']['user'], 'typed')
        signin.save(self.s, 'other.example', '', 'one'); signin.save(self.s, 'other.example', USER, 'two'); self.assertEqual(len(signin.accounts(self.s, 'other.example')), 2)

    def test_a_sign_in_done_on_the_page_keeps_it_and_leaves_his_step_until_his_im_done(self):
        """The walk, 2026-12-02: the page moving past the sign-in closed his step and told the agent "the owner signed in on the page themselves"
        - over a code page nobody had typed. What he typed is kept; his step, and what the agent is told, wait for his I'm done (locked rule 5)."""
        sess = self.chat(); p = self.ask(sess)
        page = WatchPage([form('https://login.bank.example/signin')] + [form('https://app.bank.example/home', False, False)] * signin.PAST_STEADY,
                         sent=[{'u': USER, 'p': PW, 'href': 'https://login.bank.example/signin'}])
        with mock.patch.dict('taskuary.terminal.SESSIONS', {'sess1': sess}):
            self.assertTrue(signin.watch(self.s, self.tid, 'sess1', 'bank.example', p['request_id'], conn=page, every=0))
        self.assertTrue(signin.saved(self.s, 'bank.example'), 'what he typed is kept')
        self.assertEqual(sess.said, []); self.assertEqual(signin.pending(self.s, self.tid)['request_id'], p['request_id'], 'his step stands')

    def test_a_sign_in_typed_on_the_page_is_kept_under_the_name_the_site_kept(self):
        """Walk 12: a create-account box that already held a name was typed into; "northwind_finonorthwind_finopsps" was kept as the user,
        the site's own top bar named the account "northwind_finon". Kept under the name the signed-in page shows; one it shows is kept as typed."""
        for typed, bar, kept in (('northwind_finonorthwind_finopsps', 'news | northwind_finon (1) | logout', 'northwind_finon'),
                                 ('alexdoyle', 'Hacker News | alexdoyle (1) | logout', 'alexdoyle'), (USER, 'Welcome, Alex', USER)):
            sess = self.chat(); p = self.ask(sess)
            page = WatchPage([form('https://login.bank.example/signin')] + [form('https://app.bank.example/home', False, False)] * signin.PAST_STEADY,
                             sent=[{'u': typed, 'p': PW, 'href': 'https://login.bank.example/signin'}])
            page.js = lambda expr, bar=bar: bar if expr == signin.PAGE_TEXT else None
            with mock.patch.dict('taskuary.terminal.SESSIONS', {'sess1': sess}):
                self.assertTrue(signin.watch(self.s, self.tid, 'sess1', 'bank.example', p['request_id'], conn=page, every=0))
            self.assertEqual(vault.unseal(signin.saved(self.s, 'bank.example')['User']), kept); signin.remove(self.s, 'bank.example')

    def test_taskuary_types_into_a_box_in_place_of_what_it_holds(self):
        "...and Taskuary's own typing never lands at the caret of a box that holds text: the box is taken whole first."
        c = signin.Cdp.__new__(signin.Cdp); did = []
        c.js = lambda expr: did.append('empty' if expr == signin.EMPTY else expr)
        c.call = lambda method, params=None, **k: did.append((method, (params or {}).get('text')))
        c.type('northwind_ops')
        self.assertEqual(did, ['empty', ('Input.insertText', 'northwind_ops')])

    def test_a_two_step_sign_in_typed_on_the_page_is_seen_saved_and_used_next_time(self):
        sess = self.chat(); p = self.ask(sess)
        self.assertEqual((p['text'], ws.status(self.s, self.tid)['requests'][-1]['choices']), ('Sign in to bank.example to continue', []))
        page = WatchPage([form('https://login.bank.example/signin', password=False), form('https://login.bank.example/signin', user=False),
                          form('https://login.bank.example/signin', user=False), form('https://app.bank.example/home', False, False)],
                         sent=[{'u': USER, 'p': '', 'o': {'Account code': 'NW-0042'}, 'href': 'https://login.bank.example/signin'},
                               {'u': '', 'p': PW, 'href': 'https://login.bank.example/signin'}])
        with mock.patch.dict('taskuary.terminal.SESSIONS', {'sess1': sess}):
            self.assertTrue(signin.watch(self.s, self.tid, 'sess1', 'bank.example', p['request_id'], conn=page, every=0))
        self.assertIn('Runtime.addBinding', page.calls)
        self.assertEqual(sess.said, [], "nothing is told before his I'm done"); self.assertTrue(ws.status(self.s, self.tid)['requests'])
        with mock.patch.dict('taskuary.terminal.SESSIONS', {'sess1': sess}): signin.signed_in(self.s, self.tid, p['request_id'])     # ...his I'm done
        self.assertEqual(len(sess.said), 1); self.assertFalse(ws.status(self.s, self.tid)['requests'])
        # ...and the site asking AGAIN on this session (it signed the session out, it wants a code) is a new ask: the first one's answer
        # closed every later ask of the same site, so nothing was shown and nothing lit
        with on_page('https://login.bank.example/signin'), mock.patch.dict('taskuary.terminal.SESSIONS', {'sess1': sess}):
            signin._TRIED[(self.tid, 'bank.example')] = signin._now(); signin.needs(self.s, self.tid, 'sess1', watch=None)
        # ...asked again, it is an ask of its own (round 3, 2026-11-22: under the answered id it was never shown - a dead end), for the same site
        again = (signin.pending(self.s, self.tid) or {}).get('request_id')
        self.assertEqual((again, signin.ask_site(again)), ('signin:bank.example~2', 'bank.example'))
        ws.record(self.s, self.tid, 'sess1', 'answered', request_id=again, text='Signed in', source='owner')
        # ...and his sign-in is no line of the chat: its step's card says it (pagestep.fact)
        from taskuary import general
        self.assertEqual(general.press_lines(self.s, self.tid), [])
        row = signin.saved(self.s, 'bank.example')
        self.assertEqual((vault.unseal(row['User']), vault.unseal(row['Secret'])), (USER, PW))
        self.assertEqual(signin.extra_of(row), {'Account code': 'NW-0042'})          # ...and the other box it typed, by its label
        said = ' '.join(c['Body'] for c in self.s.list_comments(self.tid))
        self.assertIn('Saved your bank.example sign-in to the vault - remove it under Settings → Agent permissions → Saved sign-ins.', said)
        # NOWHERE in the clear: not the comments, the events, the audit, the logs - the vault row is sealed
        self.assertNotIn(PW, self.everything_written()); self.assertNotIn(PW, json.dumps(signin.listing(self.s)))
        # ...and the next ask on the site is filled from the vault by itself
        t2, typed = Factory(self.s).task('Pay the toll again'), []
        with on_page('https://login.bank.example/signin'):
            self.assertTrue(signin.needs(self.s, t2, 'sess2', fill=lambda sid, site, u, pw, **k: typed.append((site, u, pw)), watch=None)['auto'])
        self.wait_for(lambda: typed)
        self.assertEqual(typed, [('bank.example', USER, PW)])

    def test_his_signed_in_on_the_steps_card_is_said_by_the_card_never_a_line_under_it(self):
        """The owner, 2026-11-27: "if you write something it's not the card, not below it". He pressed the sign-in step's card; the card read
        done, and a trigger line filed for the chat agent's next turn stood under it: "You pressed Signed in on <site>." The agent is told once."""
        from taskuary import card, general, pagestep
        sess = self.chat(); p = self.ask(sess); pagestep.sync(self.s, self.tid)
        step = pagestep.card_of(self.s, self.tid, p['request_id'])['ReviewId']
        with mock.patch.dict('taskuary.terminal.SESSIONS', {'sess1': sess}), mock.patch.object(signin, 'keep_typed', return_value=''):
            self.assertTrue(card.press(self.s, step, 'approve')['ok'])
        self.assertEqual(len(sess.said), 1); self.assertTrue(sess.said[0].startswith("The owner pressed I'm done") and 'bank.example' in sess.said[0], sess.said)
        self.assertEqual(self.s.get_review(step)['Status'], 'approved', 'the card shows his press')
        self.assertEqual([c['Body'] for c in self.s.list_comments(self.tid, internal=True) if c.get('ActorType') == general.USER_TYPE], [])
        self.assertEqual(general.press_lines(self.s, self.tid), [])

    def test_his_sign_in_on_the_page_is_said_on_the_steps_card_never_a_line_under_it_while_it_waits(self):
        """The recorded re-walk, 2026-12-02: "You signed in to <host> - saved for next time" stood as a chat line under the step's card while
        it still waited - before his I'm done. The sign-in is no line of the chat: once the step is over, its card says it, kept and where."""
        from taskuary import card, chatlog, general, pagestep
        sess = self.chat(); p = self.ask(sess); pagestep.sync(self.s, self.tid)
        step = pagestep.card_of(self.s, self.tid, p['request_id'])['ReviewId']
        signin._audit(self.s, self.tid, 'bank.example', 'page', True, saved=True)          # ...the page went past the sign-in (watch)
        self.assertEqual(general.press_lines(self.s, self.tid), [], 'no line under the card that waits')
        self.assertFalse([x for x in chatlog.read(self.s, self.tid, 'everything')['items'] if x['kind'] == 'press'])
        with mock.patch.dict('taskuary.terminal.SESSIONS', {'sess1': sess}), mock.patch.object(signin, 'keep_typed', return_value=''):
            self.assertTrue(card.press(self.s, step, 'approve')['ok'])
        got = json.loads(self.s.get_review(step)['FinalText'])['result']
        # ...and it says only what that step did (walk 2, 2026-12-03: a code step's card read "Signed in to localhost." while the site's device
        # check still waited): the page moved past its form and what he typed was kept - never "signed in", which only the site's own end says
        self.assertTrue(got['fact'].startswith('Kept the bank.example sign-in you typed for next time (remove it under'), got)
        self.assertNotIn('igned in', got['fact'])

    def test_a_step_past_its_form_with_nothing_kept_says_nothing_of_a_sign_in_on_its_card(self):
        "Walk 2, 2026-12-03: the code step went past its form (a device check came next) - its card read \"Signed in to localhost.\""
        from taskuary import card, pagestep
        sess = self.chat(); p = self.ask(sess); pagestep.sync(self.s, self.tid)
        step = pagestep.card_of(self.s, self.tid, p['request_id'])['ReviewId']
        signin._audit(self.s, self.tid, 'bank.example', 'page', True, saved=False)         # ...the code went in; the device check is next
        with mock.patch.dict('taskuary.terminal.SESSIONS', {'sess1': sess}), mock.patch.object(signin, 'keep_typed', return_value=''):
            self.assertTrue(card.press(self.s, step, 'approve')['ok'])
        self.assertNotIn('igned in', json.dumps(json.loads(self.s.get_review(step)['FinalText'] or '{}')))

    def test_a_password_the_site_refused_is_not_kept_and_another_sites_form_is_not_heard(self):
        sess = self.chat(); p = self.ask(sess)
        # sent on a lookalike's page: not heard. Sent on the site, and the form comes back: not past, nothing kept, the ask stays
        page = WatchPage([form('https://login.bank.example/signin')] * 4,
                         sent=[{'u': USER, 'p': PW, 'href': 'https://bank-example.example/signin'},
                               {'u': USER, 'p': 'wrong', 'href': 'https://login.bank.example/signin'}])
        with mock.patch.dict('taskuary.terminal.SESSIONS', {'sess1': sess}):
            self.assertFalse(signin.watch(self.s, self.tid, 'sess1', 'bank.example', p['request_id'], conn=page, every=0, until=.2))
        self.assertIsNone(signin.saved(self.s, 'bank.example')); self.assertEqual(sess.said, [])
        self.assertTrue(signin.pending(self.s, self.tid)); self.assertNotIn(self.tid, signin._TYPED)

    def test_a_sign_in_typed_a_page_at_a_time_with_a_code_after_is_kept_whole(self):
        """The owner's own sign-ins (2026-11): typed on the page several times, seen through, none kept. User name on one page, password on the
        next, a code on a third, each sent by a control that fires no submit - so what is typed is handed over as it is typed, a box at a
        time; and the code typed after the password is not the user name."""
        sess = self.chat(); p = self.ask(sess)
        at = 'https://login.bank.example/signin'
        code = {'top': True, 'href': at, 'password': False, 'user': False, 'otp': True}
        page = WatchPage([form(at, password=False), form(at, user=False), code, code, form('https://app.bank.example/home', False, False)],
                         sent=[{'u': USER[:3], 'p': '', 'href': at}, {'u': USER, 'p': '', 'href': at},        # ...each key of it
                               {'u': '', 'p': PW[:4], 'href': at}, {'u': '', 'p': PW, 'href': at},
                               {'u': '482913', 'p': '', 'href': at}])                                          # an older page's script: the code as "user"
        with mock.patch.dict('taskuary.terminal.SESSIONS', {'sess1': sess}):
            self.assertTrue(signin.watch(self.s, self.tid, 'sess1', 'bank.example', p['request_id'], conn=page, every=0))
        from taskuary import vault
        row = signin.saved(self.s, 'bank.example')
        self.assertEqual((vault.unseal(row['User']), vault.unseal(row['Secret'])), (USER, PW))

    def test_a_sign_in_page_handed_over_as_his_turn_is_a_sign_in_all_the_same(self):
        """The agent may hand a sign-in it cannot type over as its turn (browserview.TURN_LINE). That road tried no saved sign-in and kept
        nothing he typed: a page asking for a password or a code is raised as the sign-in it is."""
        from taskuary import browserview
        sess = self.chat()
        with on_page('https://login.bank.example/signin'), mock.patch.dict('taskuary.terminal.SESSIONS', {'sess1': sess}), \
             mock.patch.object(signin, 'on_signin_page', return_value=True), mock.patch.object(signin, 'watch') as watched:
            rid = browserview.your_turn(self.s, self.tid, 'sess1', 'sign in and type the code from your phone', watch=None)
            self.wait_for(lambda: watched.called)
        self.assertEqual((rid, signin.pending(self.s, self.tid)['site']), ('signin:bank.example', 'bank.example'))
        # ...and asked as the step the agent named, never as a bare "sign in" (design round 5)
        self.assertEqual(signin.pending(self.s, self.tid)['text'], 'Your turn in the browser on bank.example: sign in and type the code from your phone')

    def test_a_human_check_on_a_sign_up_page_at_a_bare_address_is_named_for_the_site_and_the_step(self):
        """The walks, design round 5 (2026-11-19): a vendor's sign-up page with a human check on it, at a local address, was handed over as
        "Sign in to 127.0.0.6 to continue" - a raw address, and "sign in" on a sign-up. It is named by the page's own title and the step the
        agent named; what a fill is pinned to stays the address."""
        from taskuary import browserview
        sess = self.chat()
        class Title:
            def js(self, src): return json.dumps(['  PermitWatch — Create your account ', '', 'http://127.0.0.6:18791/s/permitwatch/signup'])
            def close(self): pass
        with on_page('http://127.0.0.6:18791/s/permitwatch/signup'), mock.patch.dict('taskuary.terminal.SESSIONS', {'sess1': sess}), \
             mock.patch.object(signin, 'on_signin_page', return_value=True), mock.patch.object(signin, 'connect', return_value=Title()), \
             mock.patch.object(signin, 'watch'):
            rid = browserview.your_turn(self.s, self.tid, 'sess1', 'answer the human check.', watch=None)
        p = signin.pending(self.s, self.tid)
        self.assertEqual((rid, p['site']), ('signin:127.0.0.6', '127.0.0.6'))
        self.assertEqual(p['text'], 'Your turn in the browser on PermitWatch: answer the human check')
        self.assertNotIn('Sign in', p['text']); self.assertNotIn('127.0.0.6', p['text'])
        # ...and a named site is called by its name, with nothing read off the page
        with mock.patch.object(signin, 'connect', side_effect=AssertionError('not read')): self.assertEqual(signin.page_name('s', 'bank.example'), 'bank.example')

    def test_a_step_giving_way_to_the_next_is_not_through_and_through_is_taken_back(self):
        """The owner's own sign-in, in its order (2026-11-14): the user name on one page, the password on the next, then a code page on
        another name of the site, moved by its fragment, the code split over six unnamed numeric boxes - read as "no box at all", so the
        sign-in was called through as the code page came up, the page was taken from him and handed straight back. Then the page behind
        the sign-in, with a search box - read as "a user box", so it was never taken back at all."""
        sess = self.chat(); p = self.ask(sess)
        step = lambda href, **k: {'top': True, 'href': href, 'password': False, 'user': False, 'otp': False, 'digits': 0, 'named': False, **k}
        code = step('https://accounts.bank.example/#/mfa/verify', digits=6)
        home = step('https://www.bank.example/home/home.jsp', user=True)                      # its search box, alone on the page
        page = WatchPage([step('https://login.bank.example/signin', user=True), step('https://login.bank.example/signin', password=True),
                          *[code] * 8, home])
        told = []
        sess.send_prompt = lambda text, as_owner=True: told.append((text, page.pages[0]['href']))
        with mock.patch.dict('taskuary.terminal.SESSIONS', {'sess1': sess}):
            self.assertTrue(signin.watch(self.s, self.tid, 'sess1', 'bank.example', p['request_id'], conn=page, every=0))
        self.assertEqual(told, [], "kept only on the page behind it - and told nothing before his I'm done")
        self.assertEqual(page.pages, [home]); self.assertTrue(ws.status(self.s, self.tid)['requests'])
        # ...and each step by itself: a code row is a step, one fragment to another is a move, a lone unnamed box behind it is no step
        self.assertFalse(signin.past(code, 'bank.example', 'https://login.bank.example/signin'))
        self.assertTrue(signin.past(step('https://accounts.bank.example/#/home'), 'bank.example', code['href']))
        self.assertFalse(signin.past(step('https://www.bank.example/reset', user=True, named=True), 'bank.example', code['href']))
        for want in ('digits,', "named: !!user && (named(user)"): self.assertIn(want, signin.FIELDS)

    def test_only_the_asks_own_choice_is_its_hand_back_and_other_words_are_his_line(self):
        """Rule 2: no word list reads what his words mean. The ask's own choice (DONE), as a chooser's label is matched (workerstate.pick_of),
        is the hand-back; "done", "I'm in" or "not yet" are his line, for the agent to read."""
        self.assertTrue(signin.said_done('signin:bank.example', 'Signed in.'))
        for words in ('done', "I'm in", 'logged in', 'not yet'): self.assertFalse(signin.said_done('signin:bank.example', words), words)
        self.assertFalse(signin.said_done('abc123', 'Signed in'))


class Removing(unittest.TestCase):
    def test_remove_takes_the_password_and_the_sites_cookies(self):
        s = MemoryStore()
        signin.save(s, 'bank.example', USER, PW)
        d = Path(tempfile.mkdtemp()); (d / 'sessions').mkdir()
        kept = {'cookies': [{'name': 'sid', 'domain': '.bank.example', 'value': 'x'}, {'name': 'a', 'domain': 'login.bank.example', 'value': 'y'},
                            {'name': 'keep', 'domain': '.other.example', 'value': 'z'}, {'name': 'nope', 'domain': 'bank.example.evil.example', 'value': 'w'}],
                'origins': [{'origin': 'https://login.bank.example', 'localStorage': []}, {'origin': 'https://other.example', 'localStorage': []}]}
        (d / 'sessions' / 'taskuary-tq-abc.json').write_text(json.dumps(kept), encoding='utf-8')
        (d / 'sessions' / 'someone-else.json').write_text(json.dumps(kept), encoding='utf-8')
        with mock.patch.dict(os.environ, {'AGENT_BROWSER_HOME': str(d)}):
            self.assertEqual(signin.remove(s, 'bank.example')['kind'], 'signin')
        self.assertIsNone(signin.saved(s, 'bank.example'))
        self.assertEqual(signin.listing(s), [])
        left = json.loads((d / 'sessions' / 'taskuary-tq-abc.json').read_text(encoding='utf-8'))
        self.assertEqual([k['name'] for k in left['cookies']], ['keep', 'nope'])
        self.assertEqual([o['origin'] for o in left['origins']], ['https://other.example'])
        self.assertEqual(json.loads((d / 'sessions' / 'someone-else.json').read_text(encoding='utf-8')), kept)   # not Taskuary's: untouched


class RedirectLogins(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore()
        self.tid = Factory(self.s).task('Open the clock')
        self.source = 'https://portal.bank.example'
        self.dest = 'https://login.bank.example'
        self.site = 'bank.example'
        self.form = dict(top=True, href=self.dest + '/signin', usernameFirst=True, named=True, user=True)
        signin.save(self.s, self.source, USER, PW)
        for patcher in (mock.patch.object(server, 'store', self.s), on_page(self.dest),
                        mock.patch.object(signin, 'fields_of', return_value=self.form)):
            patcher.start()
            self.addCleanup(patcher.stop)
        signin._TRIED.clear()
        self.assertFalse(signin.needs(self.s, self.tid, 'test', watch=None)['auto'])
        self.rid = signin.pending(self.s, self.tid)['request_id']
        self.url = f'/api/signins/matches/{self.tid}'

    def choices(self):
        return [{**m, 'request_id': self.rid} for m in signin.matches(self.s, self.tid, self.rid)]

    def test_owner_can_allow_one_origin_and_reuse_then_revoke_it(self):
        [choice] = self.choices()
        self.assertEqual((choice['source'], choice['destination']), (self.source, self.dest))
        self.assertNotIn(PW, json.dumps(choice))
        # ...on the card as it is raised: put in after it was drawn, the card grew under him
        from taskuary import pagestep
        pagestep.sync(self.s, self.tid)
        [card] = self.s._rows("SELECT DraftText FROM review WHERE TaskId=? AND Kind='action'", (self.tid,))
        self.assertEqual([{**m, 'request_id': self.rid} for m in json.loads(card['DraftText'])['logins']], [choice])
        self.assertEqual(c.post(self.url, json=choice, headers=AGENT).status_code, 403)
        self.assertIsNone(signin.usable(self.s, self.site, self.dest))
        with mock.patch.object(signin, 'type_in', return_value={}) as typed, mock.patch.object(signin, '_continue') as done:
            self.assertEqual(c.post(self.url, json=choice).status_code, 200)
            self.assertTrue(until(lambda: done.called, 5))
            typed.assert_called_once_with('test', self.site, USER, PW, origin=self.dest)
            self.assertEqual(c.post(self.url, json=choice).status_code, 409)
        self.assertTrue(signin.usable(self.s, self.site, self.source))
        self.assertFalse(signin.usable(self.s, self.site, 'https://other.bank.example'))
        visits = []
        with on_page(self.source):
            out = signin.needs(self.s, Factory(self.s).task('Visit again'), 'again', watch=None,
                               fill=lambda *a, **k: visits.append(k['origin']))
            out['typed'].wait(5)
        self.assertEqual(visits, [self.dest])
        self.assertEqual(signin.listing(self.s)[0]['allowed'], [self.dest])
        self.assertEqual(c.post('/api/signins/bank.example/forget-address', json=choice).status_code, 200)
        self.assertIsNone(signin.usable(self.s, self.site, self.dest))

    def test_its_agent_picks_from_the_saved_addresses_and_only_his_press_types_it(self):
        """The owner, 2026-12-23: "why don't we tell ai this is list of saved url's which ones' should it try?" - "first check exact match of course"."""
        from taskuary import pagestep
        signin.save(self.s, 'https://portal.payworth.example', BILLING, 'other-pw')
        idp = 'https://login.vendor.example'; form = {**self.form, 'href': idp + '/signin'}
        ask = lambda tid, **k: browserview.hand_over(self.s, tid, 'sign in', 'vendor.example', 'pick', watch=None, **k)
        with on_page(idp), mock.patch.object(signin, 'fields_of', return_value=form), mock.patch.object(signin, 'shows_signin', return_value=True), \
             mock.patch('taskuary.browsergate.page_error', return_value=''), mock.patch.object(signin, 'type_in', return_value={}) as typed, mock.patch.object(signin, '_continue'):
            tid = Factory(self.s).task('Read the vendor invoice')
            got = ask(tid)
            self.assertFalse(got['ok'])
            for w in (self.source, 'https://portal.payworth.example', USER, BILLING, '`login`'): self.assertIn(w, got['why'] + got['fix'])          # ...`fix` is the one next step its answer says (agenttools)
            for w in (PW, 'other-pw'): self.assertNotIn(w, got['why'] + got['fix'])
            self.assertIsNone(signin.pending(self.s, tid), 'nothing is put to him yet')
            self.assertIn('no login is saved', ask(tid, login='https://nowhere.example')['why'])
            self.assertTrue(ask(tid, login='https://portal.payworth.example')['ok']); pagestep.sync(self.s, tid)
            card = lambda t: json.loads(self.s._rows("SELECT DraftText FROM review WHERE TaskId=? AND Kind='action'", (t,))[-1]['DraftText'])
            [m] = card(tid)['logins']
            self.assertEqual((m['source'], m['destination'], m['other']), ('https://portal.payworth.example', idp, True)); typed.assert_not_called()
            rid = signin.pending(self.s, tid)['request_id']
            self.assertEqual(c.post(f'/api/signins/matches/{tid}', json={**m, 'request_id': rid}).status_code, 200)
            self.assertTrue(until(lambda: typed.called, 5)); typed.assert_called_once_with('pick', 'vendor.example', BILLING, 'other-pw', origin=idp)
            # ...allowed once, it is the exact match from then on: typed with no list and no card
            typed.reset_mock(); signin._TRIED.clear(); nxt = Factory(self.s).task('Read it again')
            got = ask(nxt); self.assertTrue(got.get('auto'), got); typed.assert_called_once()
        # ...and "none" is his own sign-in, with no saved login on its card; a stranger's task is told no address
        with on_page('https://login.other.example'), mock.patch.object(signin, 'fields_of', return_value={**self.form, 'href': 'https://login.other.example/x'}), \
             mock.patch.object(signin, 'shows_signin', return_value=True), mock.patch('taskuary.browsergate.page_error', return_value=''):
            t3 = Factory(self.s).task('Sign in'); self.assertTrue(ask(t3, login='none')['ok']); pagestep.sync(self.s, t3)
            self.assertFalse(card(t3).get('logins'))
            with mock.patch('taskuary.gate.theirs', return_value=True): self.assertNotIn('portal', json.dumps(ask(Factory(self.s).task('Theirs'))))

    def test_wrong_form_changed_request_and_changed_credential_never_authorize(self):
        [choice] = self.choices()
        for patch in (dict(href='https://bank.example.evil.example'), dict(top=False), dict(fresh=True),
                      dict(otp=True), dict(href=self.dest + ':444'), dict(href='http://login.bank.example')):
            with mock.patch.object(signin, 'fields_of', return_value={**self.form, **patch}):
                self.assertEqual(self.choices(), [])
                self.assertEqual(c.post(self.url, json=choice).status_code, 409)
        for patch in (dict(request_id='old'), dict(destination=self.source), dict(account='other')):
            self.assertEqual(c.post(self.url, json={**choice, **patch}).status_code, 409)
        signin.save(self.s, self.source, USER, 'replacement')
        self.assertEqual(c.post(self.url, json=choice).status_code, 409)
        self.assertIsNone(signin.usable(self.s, self.site, self.dest))


class Routes(unittest.TestCase):
    def setUp(self):
        self.s = server.store; self.tid = Factory(self.s).task('Pay the toll'); signin._TRIED.clear()
        with on_page('https://login.bank.example/'): signin.needs(self.s, self.tid, f'route-{self.tid}')

    def test_the_fill_page_names_the_site_and_works_once(self):
        r = c.post(f'/api/tasks/{self.tid}/signin/link'); self.assertEqual(r.status_code, 200, r.text)
        url = r.json()['url']
        page = c.get(url)
        self.assertEqual(page.status_code, 200)
        self.assertIn('<p class="site">bank.example</p>', page.text)
        self.assertIn("frame-ancestors 'none'", page.headers['content-security-policy'])
        with mock.patch.object(signin, 'type_in') as typed:
            r = c.post(url, data={'username': USER, 'password': PW})
            self.assertEqual(r.status_code, 200, r.text)
            typed.assert_called_once_with(f'route-{self.tid}', 'bank.example', USER, PW)
            self.assertEqual(c.post(url, data={'username': USER, 'password': PW}).status_code, 410)
        self.assertEqual(c.get(url).status_code, 410)

    def test_another_site_cannot_post_the_form(self):
        url = c.post(f'/api/tasks/{self.tid}/signin/link').json()['url']
        with mock.patch.object(signin, 'type_in') as typed:
            r = c.post(url, data={'password': PW}, headers={'Origin': 'https://evil.example', 'Sec-Fetch-Site': 'cross-site'})
        self.assertEqual(r.status_code, 403)
        typed.assert_not_called()

    def test_a_sign_in_saved_ahead_of_time_is_sealed_for_its_site_and_said_back_by_site_only(self):
        """Connections > Sign-ins (the owner, 2026-11-03): a site's sign-in kept before any agent asks - the vault's one store."""
        signin.remove(self.s, 'portal.example')
        r = c.post('/api/signins', json={'site': 'https://login.portal.example/start?x=1', 'user': USER, 'password': PW})
        self.assertEqual((r.status_code, r.json()), (200, {'ok': True, 'site': 'portal.example'}))
        row = signin.saved(self.s, 'portal.example')
        self.assertEqual((vault.unseal(row['User']), vault.unseal(row['Secret'])), (USER, PW))
        # ...listed with its user name, its password only on his own Show (one vault: an agent's account reads the same - 2026-11-23)
        self.assertNotIn(PW, c.get('/api/signins').text); self.assertIn(USER, c.get('/api/signins').text)
        self.assertEqual(c.get('/api/signins/portal.example/password').json()['password'], PW)
        self.assertEqual(c.get('/api/signins/portal.example/password', headers=AGENT).status_code, 403)
        # ...with the other box its form asks for: sealed with it, listed by its label only, kept when the password is saved again
        r = c.post('/api/signins', json={'site': 'portal.example', 'user': USER, 'password': PW, 'fields': {'Account code': 'NW-0042'}})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(signin.extra_of(signin.saved(self.s, 'portal.example')), {'Account code': 'NW-0042'})
        self.assertNotIn('NW-0042', c.get('/api/signins').text)
        row = next(x for x in c.get('/api/signins').json()['data'] if x['site'] == 'portal.example')
        self.assertEqual(row['fields'], ['Account code'])
        signin.save(self.s, 'portal.example', USER, 'new-' + PW)
        self.assertEqual(signin.extra_of(signin.saved(self.s, 'portal.example')), {'Account code': 'NW-0042'})
        self.assertEqual(c.post('/api/signins', json={'site': 'co.uk', 'password': PW}).status_code, 400)
        self.assertEqual(c.post('/api/signins', json={'site': 'http://portal.example', 'password': PW}).status_code, 400)
        self.assertEqual(c.post('/api/signins', json={'site': 'portal.example', 'password': PW}, headers=AGENT).status_code, 403)
        signin.remove(self.s, 'portal.example')

    def test_an_agent_reaches_none_of_it(self):
        self.assertEqual(c.post(f'/api/tasks/{self.tid}/signin/link', headers=AGENT).status_code, 403)
        self.assertEqual(c.get('/api/signins', headers=AGENT).status_code, 403)
        self.assertEqual(c.delete('/api/signins/bank.example', headers=AGENT).status_code, 403)
        self.assertEqual(c.get('/signin/whatever', headers=AGENT).status_code, 403)

    def test_settings_lists_and_removes(self):
        signin.save(self.s, 'https://login.bank.example', USER, PW)
        self.assertEqual([r['site'] for r in c.get('/api/signins').json()['data']], ['bank.example'])
        with mock.patch.object(browserview, 'forget_site', return_value=0), mock.patch.object(signin, '_forget_live'):
            self.assertEqual(c.delete('/api/signins/bank.example').status_code, 200)
            self.assertEqual(c.delete('/api/signins/bank.example').status_code, 404)
        self.assertEqual(c.get('/api/signins').json()['data'], [])

    # ONE PRESS, AND AN UNDO THAT IS TRUE (the owner, 2026-11-15: Remove asks nothing, and leaves an Undo line as a removed task does).
    # Undo puts back the whole saved sign-in - the password, the authenticator key and the other boxes it fills - not a row with holes
    def test_remove_answers_with_an_undo_that_puts_the_whole_sign_in_back(self):
        from taskuary import recentlydeleted, totp, vault
        key = 'JBSWY3DPEHPK3PXP'
        self.addCleanup(lambda: self.s._exec("DELETE FROM signin_vault WHERE Site='bank.example'"))
        signin.save(self.s, 'https://login.bank.example', USER, PW, key=key, extra={'Customer ID': 'NW-7'})
        was = signin.saved(self.s, 'bank.example')
        with mock.patch.object(browserview, 'forget_site', return_value=0), mock.patch.object(signin, '_forget_live'), \
                mock.patch.object(vault, 'forget') as forgot:
            out = c.delete('/api/signins/bank.example').json()
            self.assertEqual((out['kind'], out['title']), ('signin', 'bank.example')); did = out['deleted']
            # ...out of the vault at once: nothing types it from the press on, and nothing lists it
            self.assertIsNone(signin.saved(self.s, 'bank.example')); self.assertEqual(c.get('/api/signins').json()['data'], [])
            self.assertEqual([x for x in recentlydeleted.listing(self.s) if x['kind'] == 'signin'], [], "the Undo line's alone - not a shelf of kept passwords")
            forgot.assert_not_called()                         # its keychain entries wait for the Undo line to pass
            self.assertEqual(c.post(f'/api/deleted/{did}/restore').status_code, 200)
            forgot.assert_not_called()
        back = signin.saved(self.s, 'bank.example')
        self.assertEqual(vault.unseal(back['Secret']), PW); self.assertEqual(vault.unseal(back['User']), USER)
        self.assertEqual(totp.loads(vault.unseal(back['Totp'])), totp.loads(vault.unseal(was['Totp'])))
        self.assertEqual(signin.extra_of(back), {'Customer ID': 'NW-7'})
        self.assertEqual([(r['site'], r['code']) for r in c.get('/api/signins').json()['data']], [('bank.example', True)])
        self.assertEqual(c.post(f'/api/deleted/{did}/restore').status_code, 404, 'an Undo is one press')

    def test_an_undo_left_unpressed_forgets_the_keychain_and_never_overwrites_a_newer_sign_in(self):
        import time
        from taskuary import recentlydeleted, vault
        self.addCleanup(lambda: self.s._exec("DELETE FROM signin_vault WHERE Site='bank.example'"))
        signin.save(self.s, 'https://login.bank.example', USER, PW)
        old = signin.saved(self.s, 'bank.example')['Secret']
        with mock.patch.object(browserview, 'forget_site', return_value=0), mock.patch.object(signin, '_forget_live'):
            did = c.delete('/api/signins/bank.example').json()['deleted']
        # the owner signs in again on the page before pressing Undo: the new one stands
        signin.save(self.s, 'https://login.bank.example', USER, 'a newer password')
        self.assertEqual(c.post(f'/api/deleted/{did}/restore').status_code, 409)
        self.assertEqual(vault.unseal(signin.saved(self.s, 'bank.example')['Secret']), 'a newer password')
        # ...and once the line's minutes pass, the kept row goes and its sealed values are forgotten
        with mock.patch.object(vault, 'forget') as forgot:
            self.assertIn(did, recentlydeleted.purge(self.s, time.time() + recentlydeleted.UNDO_SECONDS + 1))
        self.assertIn(mock.call(old), forgot.call_args_list)
        self.assertEqual(c.post(f'/api/deleted/{did}/restore').status_code, 404)


if __name__ == '__main__': unittest.main()


class CodeByMail(unittest.TestCase):
    """THE REAL-CLI WALK, 2026-11-16: signed up, the site emailed "Your LienLens verification code is 383972" and asked for it on its page.
    Triage filed the mail, the task kept saying "press its button" over a code page, and nobody knew the code was in the inbox. The watch
    of the open ask finds a mail from the page's own site and types its one code on the pinned page, naming the mail."""
    def setUp(self): self.s = MemoryStore(); self.tid = Factory(self.s).task('Market data from ten vendors')

    def mail(self, frm, body):
        return self.s.add_message({'Channel': 'email', 'FromEmail': frm, 'FromName': 'LienLens', 'Subject': 'Your LienLens code', 'BodyText': body, 'Status': 'filed'})

    def test_only_a_mail_from_the_pages_own_site_since_the_ask_and_its_one_code(self):
        before = self.mail('no-reply@lienlens.example', 'Your code is 111111.')
        after = (self.s._one('SELECT MAX(MessageId) AS m FROM message') or {})['m']
        self.assertIsNone(signin.mailed_code(self.s, 'lienlens.example', after), 'a mail from before the ask is not this one')
        self.mail('alerts@lienlens.example.evil.example', 'Your code is 222222.')
        self.assertIsNone(signin.mailed_code(self.s, 'lienlens.example', after), 'a lookalike sender is another site')
        mid = self.mail('no-reply@mail.lienlens.example', 'Your LienLens verification code is 383972. It expires in 30 minutes.')
        self.assertEqual(signin.mailed_code(self.s, 'lienlens.example', after), (mid, '383972'))
        two = self.mail('no-reply@lienlens.example', 'Code 123456 or 654321, whichever.')
        self.assertEqual(signin.mailed_code(self.s, 'lienlens.example', after), (two, ''), 'two codes: his to read, never a guess')
        self.assertTrue(before)

    def test_a_code_mail_with_other_numbers_has_its_code_read_by_the_model(self):
        """Real code mails carry other numbers - the year in the footer, a street address, a zip. Every such mail read as "several codes",
        so none was ever typed. Which number is the code is the model's to read; it may only answer one of the numbers the mail holds."""
        after = (self.s._one('SELECT MAX(MessageId) AS m FROM message') or {})['m'] or 0
        mid = self.mail('no-reply@lienlens.example', 'Your LienLens verification code is 383972. It expires in 30 minutes.\n\n'
                                                     'LienLens Inc, 1200 Harbor Way, Millbrook 02139\n(c) 2026 LienLens')
        seen = []
        def brain(system, user, **k): seen.append(user); return '{"code": "383972"}'
        self.assertEqual(signin.mailed_code(self.s, 'lienlens.example', after, brain=brain), (mid, '383972'))
        self.assertEqual(len(seen), 1)
        self.assertEqual(signin.mailed_code(self.s, 'lienlens.example', after, brain=lambda *a, **k: '{"code": "999999"}'), (mid, ''),
                         'a number the mail does not hold is never typed')
        with mock.patch('taskuary.llm.build_llm', return_value=None):
            self.assertEqual(signin.mailed_code(self.s, 'lienlens.example', after), (mid, ''), 'no AI: his to read')

    def test_the_code_is_typed_on_the_pinned_page_and_the_mail_goes_on_the_task(self):
        mid = self.mail('no-reply@lienlens.example', 'Your LienLens verification code is 383972.')
        typed = []
        with mock.patch.object(signin, '_type_code', lambda c, site, code: typed.append((site, code()))):
            self.assertTrue(signin._code_from_mail(self.s, self.tid, 'lienlens.example', object(), mid, '383972'))
        self.assertEqual(typed, [('lienlens.example', '383972')])
        # ...the mail stays where it was filed: on the task, a site's no-reply mail made his own task a stranger's, held for Trust
        self.assertIsNone(self.s.get_message(mid)['TaskId'])
        said = [c['Body'] for c in self.s.list_comments(self.tid)]
        self.assertIn('Typed the code lienlens.example emailed you ("Your LienLens code").', said)
        self.assertNotIn('383972', json.dumps([said, self.s._rows('SELECT * FROM audit')]))


class TheAgentsOwnCode(unittest.TestCase):
    """THE VENDOR WALKS, 2026-11-18: the agent pressed Create account itself, the site emailed its code, and the code landed on his rail as four
    "unverified sender" FYI rows while the agent asked for it again. A code from the site the agent just acted on is its own act returning:
    kept off the inbox ahead of triage (triage itself unchanged), typed into that site's page only, and never shown to the agent."""
    def setUp(self):
        self.s = MemoryStore(); self.tid = Factory(self.s).task('Market data from every vendor'); signin._TYPING.clear()
        self.addCleanup(signin._TYPING.clear)

    def msg(self, frm, body, ext='m1'):
        return {'external_id': ext, 'channel': 'email', 'from_email': frm, 'from_name': 'LienLens', 'subject': 'Your LienLens code', 'body': body,
                'to': ['alex@northwind.example']}

    def test_a_code_from_the_site_the_agent_just_pressed_on_is_taken_off_his_rail_and_watched_for(self):
        from taskuary import ingest
        signin.acting(self.s, self.tid, 'sess1', 'lienlens.example')
        watched = []
        reads = lambda store, text, found, brain=None: '383972' if '383972' in found else ''
        with mock.patch.object(signin, '_pick_code', reads), mock.patch.object(signin, 'code_watch', lambda *a: watched.append(a)):
            out = ingest.ingest_message(self.s, self.msg('no-reply@lienlens.example', 'Your LienLens verification code is 383972.'))
            self.assertEqual((out['status'], out['task_id']), ('skipped', None), 'never an arrival of its own: no FYI, no task')
            until(lambda: watched, 5)
            self.assertEqual(watched, [(self.s, self.tid, 'sess1', 'lienlens.example')])
            # ...an invoice from the same site holds numbers too, and is his: the model reads it as no code
            self.assertIsNone(signin.take_code(self.s, self.msg('billing@lienlens.example', 'Invoice 48210 is due.', 'm2'), watch=None))
            # ...and a code from a site no agent of his acted on is mail like any other
            self.assertIsNone(signin.take_code(self.s, self.msg('no-reply@other.example', 'Your code is 555123.', 'm3'), watch=None))
        signin._TYPING[(self.tid, 'lienlens.example')] = (0, time.time() - signin.CODE_FRESH - 1, 'sess1')
        with mock.patch.object(signin, '_pick_code', reads):
            self.assertIsNone(signin.take_code(self.s, self.msg('no-reply@lienlens.example', 'Code 383972.', 'm4'), watch=None), 'stale: his mail')

    def test_the_code_is_typed_when_that_sites_page_asks_and_the_agent_told_to_look(self):
        from taskuary import browsergate
        signin.acting(self.s, self.tid, 'sess1', 'lienlens.example')
        self.s.add_message({'Channel': 'email', 'FromEmail': 'no-reply@lienlens.example', 'FromName': 'LienLens', 'Subject': 'Your LienLens code',
                            'BodyText': 'Your LienLens verification code is 383972.', 'Status': 'skipped'})
        form_page = {'top': True, 'href': 'http://lienlens.example/signup', 'otp': False}
        code_page = {'top': True, 'href': 'https://lienlens.example/verify', 'otp': True}
        typed, told = [], []
        with mock.patch.object(signin, '_type_code', lambda c, st, code: typed.append((st, code()))),              mock.patch.object(browsergate, '_tell', lambda s, t, text, **k: told.append(text)):
            self.assertTrue(signin.code_watch(self.s, self.tid, 'sess1', 'lienlens.example', every=0, until=5, conn=WatchPage([form_page, code_page])))
        self.assertEqual(typed, [('lienlens.example', '383972')])
        self.assertIn('Taskuary typed the code lienlens.example emailed', told[0]); self.assertNotIn('383972', told[0])


def test_a_sign_up_the_site_crashed_on_or_never_answered_is_no_account():
    """The vendor walk, 2026-11-18: a site that crashed on its form showed a 500 page with no password box, and Taskuary kept "an account"
    nobody could sign in to; one that never answered read "the browser could not be reached". What the site answered is read by its status,
    and a document still leaving after the wait is a site that did not answer."""
    from taskuary import browsergate
    class Page:
        def __init__(self, status, ready='complete', leaving=False): self.v = {browsergate.STATUS_JS: {'status': status}, 'document.readyState': ready,
                                                                              'window.__tqLeaving === true': leaving}
        def js(self, expr): return self.v[expr]
    assert signin.answered(Page(500)) == 500 and signin.answered(Page(200)) == 200
    assert signin.answered(Page(200, leaving=True), wait=0.6) is None, 'the old page, still leaving: no answer'


def test_a_saved_sign_in_whose_site_emails_a_code_types_the_code_from_the_mail():
    """The saved sign-in went in and the site emailed a login code as the password was sent. Its watch read mail only from the code step on -
    the code, already in the inbox, was never typed."""
    s = MemoryStore(); tid = Factory(s).task('Rent data'); signin._TRIED.clear()
    site, rid = 'rentscope.example', 'signin:rentscope.example'
    signin.save(s, f'https://{site}', USER, PW)
    def fill(sid, st, user, pw, **k):
        s.add_message({'Channel': 'email', 'FromEmail': 'no-reply@rentscope.example', 'FromName': 'RentScope', 'Subject': 'Your sign-in code',
                       'BodyText': 'Your RentScope sign-in code is 552019.', 'Status': 'filed'})
        return {}
    asked = []
    with mock.patch.object(signin, 'asks_code', side_effect=[False, True]):
        signin._auto(s, tid, 'sess1', site, rid, fill, lambda said=None: asked.append(said), origin=f'https://{site}')
    assert asked == [f'{site} took the saved sign-in and asks for a code - type it on the page to continue'], asked
    ws.record(s, tid, 'sess1', 'input_needed', request_id=rid, text=asked[0], choices=None, source='api')
    code_page = {'top': True, 'href': 'https://rentscope.example/verify', 'otp': True}
    page = WatchPage([code_page, code_page, {'top': True, 'href': 'https://rentscope.example/data'}])
    typed = []
    with mock.patch.object(signin, '_type_code', lambda c, st, code: typed.append(code())), mock.patch.object(signin, '_continue', lambda *a, **k: True):
        assert signin.watch(s, tid, 'sess1', site, rid, conn=page, every=0)
    assert typed == ['552019']


# ── A SIGN-UP IS ONE COMMAND IN THE AGENT'S TURN (design round 4, 2026-11-19) ──────────────────────────────────────────────────────────
class UpPage:
    """A vendor's sign-up as Taskuary's own DevTools connection sees it: its form (`pwbox` - a wizard's first step has none), then, sent, the
    page the site answers with (go; 'more': a next step that still asks a box). `pw`: what its password box holds - typed by the agent itself;
    `new`: the form makes a password (typed twice, or marked new-password)."""
    def __init__(self, href='https://www.rentscope.example/signup', user=USER, pw='', pwbox=True, new=False):
        self.href, self.user, self.pw, self.pwbox, self.new, self.state, self.ran = href, user, pw, pwbox, new, 'form', []
        self.fields_ = [{'k': 'name', 't': 'text', 'v': 'Alex Doyle'}, {'k': 'email', 't': 'email', 'v': USER}, {'k': 'terms', 't': 'checkbox', 'v': 'yes'}]
    def go(self, state, href): self.state, self.href = state, href
    def form(self): return self.state == 'form' and self.pwbox
    def js(self, expr):
        from taskuary import browsergate
        self.ran.append(expr)
        if expr == signin.FORM: return {'href': self.href, 'top': True, 'title': self.state.title(), 'user': self.user if self.state == 'form' else '',
                                        'pw': bool(self.pw), 'new': self.new, 'password': self.form(), 'fields': self.fields_, 'pay': getattr(self, 'pay', False)}
        if expr == signin.ASKS: return self.state == 'more'
        if expr == signin.FORM_PW: return self.pw
        if expr.startswith(signin.REFILL): self.user = USER; return 3
        if expr == 'location.href': return self.href
        if expr == 'document.readyState': return 'complete'
        if expr == browsergate.STATUS_JS: return {'status': 200}
        return False if 'tqLeaving ===' in expr else None
    def fields(self, want=''): return {'top': True, 'href': self.href, 'password': self.form(), 'otp': self.state == 'code'}
    def close(self): pass


def gate(hold):
    "The browser gate's verdict on sending the form, stood in: his ask makes it go (hold False), or it is one card for his press."
    from contextlib import ExitStack
    from taskuary import browsergate
    st = ExitStack()
    st.enter_context(mock.patch.object(browsergate, 'judge', return_value=[{'hold': hold, 'what': 'creates an account on the site', 'why': "it can't be undone"}]))
    st.enter_context(mock.patch.object(browsergate, 'page', return_value={})); st.enter_context(mock.patch.object(browsergate, 'asked', return_value=''))
    st.enter_context(mock.patch.object(signin, 'SETTLE', 0)); st.enter_context(mock.patch.object(signin, 'REJECT_WAIT', 0))
    return st


def signing_up(s, tid, page, send, typed=None, code=None):
    typed = [] if typed is None else typed
    with gate(False) as st, on_page(page.href), mock.patch.object(signin, 'connect', return_value=page), \
         mock.patch.object(signin, 'type_new', lambda sid, site, pw, c: typed.append(pw) or 1), mock.patch.object(signin, 'send_new', send):
        if code: st.enter_context(mock.patch.object(signin, '_type_code', code))
        return signin.signup(s, tid, 'sess1')


def test_the_sign_up_command_sends_the_form_he_asked_for_with_a_password_kept_before_it_goes():
    """Thirteen vendors, a turn ended per site with the [[TASKUARY-SIGNUP]] marker and the agent woken a turn later: 25-35 minutes, and what it
    made lost. `agent-browser signup` does it inside the turn: Taskuary makes the password, types it, keeps it BEFORE the form goes, sends it,
    and the command's own output says what the site answered - an account only where it let the agent in."""
    s = MemoryStore(); tid = Factory(s).task('Market data'); page, typed = UpPage(), []
    def send(sid, site, c):
        assert vault.unseal(signin.saved(s, site)['Secret']) == typed[0], 'kept before the form goes'
        c.go('data', 'https://www.rentscope.example/data'); return {'ok': True, 'user': USER}
    ok, said = signing_up(s, tid, page, send, typed)
    assert ok and said.startswith(f'rentscope.example took the sign-up as {USER}: the page shows "Data"'), said
    row = signin.saved(s, 'rentscope.example')
    assert (vault.unseal(row['Secret']), vault.unseal(row['User'])) == (typed[0], USER) and len(typed[0]) >= 16
    assert typed[0] not in json.dumps([s._rows('SELECT * FROM audit'), s._rows('SELECT * FROM comment'), said], default=str)


def test_a_sign_up_to_an_inbox_nobody_reads_goes_and_says_its_code_reaches_nobody():
    """Walk 9 (CLI 2-6): an agent made a web-mail inbox for tests, then put it on five sign-ups - every site emailed its code there, and Taskuary
    reads no such inbox. The sign-up was refused and a question put to him; the act is the agent's and the fact is what it needs: the form goes,
    and what the command prints names the inbox no code comes back from. Nothing is asked of him."""
    from taskuary import proposals
    made = 'alex.testbox26@tutamail.example'
    s = MemoryStore(); tid = Factory(s).task('Canva account')
    signin.save(s, 'tuta.example', 'alex.testbox26', PW, by='taskuary', task=tid)            # its form took a bare name; its mail is @tutamail
    signin.save(s, 'lienlens.example', 'alex+canvas@northwind.example', PW, by='taskuary', task=tid)     # an account on a site, not an inbox
    page, typed = UpPage('https://www.canvas.example/signup', user=made), []
    page.fields_ = [{'k': 'email', 't': 'email', 'v': made}]
    ok, said = signing_up(s, tid, page, lambda sid, site, c: c.go('data', 'https://www.canvas.example/home') or {'ok': True}, typed)
    assert ok and typed and said.endswith(f'{made} is an inbox an agent made that Taskuary does not read: a code canvas.example emails there reaches nobody.'), said
    assert not proposals.asks_waiting(s, tid), 'nothing is asked of him'
    s.save_source({'Channel': 'email', 'Address': 'alex@northwind.example', 'Owner': 'o', 'Active': 1, 'ConfigJson': '{}'}, 'o')
    page = UpPage('https://www.canvas.example/signup', user='alex+canvas@northwind.example'); page.fields_ = [{'k': 'email', 't': 'email', 'v': page.user}]
    ok, said = signing_up(s, tid, page, lambda sid, site, c: c.go('data', 'https://www.canvas.example/home') or {'ok': True}, typed)
    assert ok and 'reaches nobody' not in said, said                                 # a mailbox it reads: nothing to say


def test_a_sign_up_is_held_for_what_it_does_and_its_card_says_only_that():
    """Walk 12: the judge held a free sign-up as "through checkout (it spends your money)", and another's card read "creates an account under
    your name and email. You asked to see this Submit first" over a form that asked neither. The sign-up sends a password Taskuary makes with the
    boxes the agent filled: money only where a box of the form takes a card, and the card names the act - nothing the judge made up."""
    from taskuary import browsergate
    s = MemoryStore(); tid = Factory(s).task('Hacker News account'); seen = []
    money = [{'hold': True, 'kind': 'money', 'what': 'Submit your sign-up through checkout', 'why': 'it spends your money, so it waits for your press'}]
    def judge(store, todo, pg, said=''): seen.append(pg); return money
    page = UpPage('https://news.example/login'); page.fields_ = [{'k': 'acct', 't': 'text', 'v': 'northwind_ops'}]
    sent = lambda sid, site, c: c.go('data', 'https://news.example/news') or {'ok': True}
    with gate(True), mock.patch.object(browsergate, 'judge', judge), on_page(page.href), mock.patch.object(signin, 'connect', return_value=page), \
         mock.patch.object(signin, 'type_new', lambda *a: 1), mock.patch.object(signin, 'send_new', sent):
        ok, said = signin.signup(s, tid, 'sess1')
    assert ok and not said.startswith('HELD'), said                                        # ...no card box on it: it spends nothing
    assert seen[0]['pw'], 'the judge reads an account form that sends a password, never a message'
    page = UpPage('https://news.example/login'); page.pay = True
    with gate(True), mock.patch.object(browsergate, 'judge', judge), on_page(page.href), mock.patch.object(signin, 'connect', return_value=page):
        ok, said = signin.signup(s, tid, 'sess1')
    [rv] = s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))
    assert json.loads(rv['DraftText'])['what'] == 'Make an account on news.example' and said.startswith('HELD for the owner: Make an account on')


def test_a_sign_up_the_site_turned_down_puts_back_the_sign_in_it_replaced():
    """An agent that signed up twice on one site ("An account with that email already exists") must not cost the owner the sign-in that works."""
    s = MemoryStore(); tid = Factory(s).task('Market data'); signin.save(s, 'rentscope.example', USER, PW)
    refused = lambda sid, site, c: {'ok': False, 'why': 'An account with that email already exists - sign in instead.'}
    ok, said = signing_up(s, tid, UpPage(), refused)
    assert not ok and 'already exists' in said and 'Nothing was kept' in said, said
    assert vault.unseal(signin.saved(s, 'rentscope.example')['Secret']) == PW
    s2 = MemoryStore(); tid2 = Factory(s2).task('Market data')
    signing_up(s2, tid2, UpPage(), refused)
    assert signin.saved(s2, 'rentscope.example') is None


def test_a_failed_sign_up_card_a_later_sign_up_made_good_reads_done_not_a_red_failure():
    """Design round 6, D3 (the vendor walk): his press on a held sign-up failed - "No account: the site kept its sign-up form up" - and stood red
    under the agent's later line that the account was active. The failure a later step overcame is that outcome, where it happened."""
    from taskuary import conversation, general
    s = MemoryStore(); tid = Factory(s).task('Market data')
    rid = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Reason': 'Submit the sign-up on RentScope',
                        'DraftText': json.dumps({'action': 'browser_act', 'sid': 'sess1', 'args': ['signup'], 'signup': 'rentscope.example',
                                                 'site': 'rentscope.example', 'what': 'Submit the sign-up on RentScope'})})
    s.review_act_failed(rid, f'No account: rentscope.example kept its sign-up form up. {general.AGENT_TOLD}', 'owner')
    other = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Reason': 'Pay on DealFlow',
                          'DraftText': json.dumps({'action': 'browser_act', 'sid': 'sess1', 'args': ['click', '@e4'], 'site': 'dealflow.example', 'what': 'Pay $49'})})
    s.review_act_failed(other, 'the page covers that control', 'owner')
    # ...WALK 13: and only once the account exists - a form the site took that still asks a box (the next step) is no account, and the card
    # stood "Done on a later try: the account was made" before the page after the form was ever read
    ok, _ = signing_up(s, tid, UpPage(), lambda sid, site, c: c.go('more', 'https://www.rentscope.example/step2') or {'ok': True, 'user': USER})
    assert ok and s.get_review(rid)['ActError'], 'a form taken that asks more overcomes nothing'
    ok, _ = signing_up(s, tid, UpPage(), lambda sid, site, c: c.go('data', 'https://www.rentscope.example/data') or {'ok': True, 'user': USER})
    assert ok
    r = s.get_review(rid)
    assert (r['Status'], r['ActError']) == ('approved', None) and card_drawn(r)['status'] == 'approved'
    assert json.loads(r['FinalText'])['result']['performed'] == f"Done on a later try: {signin.made_words('rentscope.example', USER)}"
    assert s.get_review(other)['ActError'], 'a failure on another site is not overcome by this one'


def test_a_wizards_last_step_is_kept_under_the_email_its_first_step_named():
    """A two-step sign-up: the email on step one, Company and password on step two. Kept with no user name, the account was said "created"
    and every sign-in after was refused ("Wrong email or password"). The agent's press on step one is heard, and its email kept for the step
    that sends - and a page with no password box types nothing."""
    s = MemoryStore(); tid = Factory(s).task('Market data'); signin._USERS.clear()
    step1 = UpPage('https://capratehub.example/signup', pwbox=False)
    ok, said = signing_up(s, tid, step1, lambda *a: {'ok': True})
    assert not ok and 'no password box' in said and signin.saved(s, 'capratehub.example') is None
    signin.pressing(s, tid, 'sess1', 'capratehub.example', conn=step1)                     # ...its Next, pressed by the agent
    step2 = UpPage('https://capratehub.example/step2', user='')
    ok, said = signing_up(s, tid, step2, lambda sid, site, c: c.go('data', 'https://capratehub.example/data') or {'ok': True, 'user': ''})
    assert ok and said.startswith(f'capratehub.example took the sign-up as {USER}'), said
    assert vault.unseal(signin.saved(s, 'capratehub.example')['User']) == USER


def test_a_code_the_site_emails_is_typed_inside_the_command():
    """The site emailed its code as the form went, and the code landed on his rail as FYI rows while the agent asked for it again. Inside the
    command the mail is waited for and its one code typed on the page; past the wait the code watch goes on, on that page."""
    s = MemoryStore(); tid = Factory(s).task('Market data'); codes = []
    def send(sid, site, c):
        s.add_message({'Channel': 'email', 'FromEmail': 'no-reply@lienlens.example', 'FromName': 'LienLens', 'Subject': 'Your LienLens code',
                       'BodyText': 'Your LienLens verification code is 383972. It expires in 30 minutes.', 'Status': 'skipped'})
        c.go('code', 'https://lienlens.example/verify'); return {'ok': True, 'user': USER}
    def code(c, site, make): codes.append(make()); c.go('data', 'https://lienlens.example/data')
    ok, said = signing_up(s, tid, UpPage('https://lienlens.example/signup'), send, code=code)
    assert codes == ['383972'] and ok and said.startswith(f'lienlens.example took the sign-up as {USER}'), said
    assert 'The code it emailed was typed' in said and '383972' not in said
    # ...no mail within the wait: not an account yet, said so, and the code watch keeps that page
    watched = []
    with mock.patch.object(signin, 'CODE_INLINE', 0.2), mock.patch.object(signin, 'code_watch', lambda *a, **k: watched.append(k)):
        ok, said = signing_up(s, tid, UpPage('https://lienlens.example/signup'), lambda sid, site, c: c.go('code', 'https://lienlens.example/verify') or {'ok': True})
    until(lambda: watched, 5)
    assert said.startswith('Not an account yet') and watched == [{'url': 'https://lienlens.example/verify'}], (said, watched)


def test_a_password_the_agents_own_press_sends_is_kept_and_put_back_when_refused():
    """The vendor walk, 2026-11-19: accounts made in the owner's name and lost - the agent pressed the sign-up form itself, nothing kept what
    its password box held, and later it called them accounts that "already existed". A press of the agent's that sends a password seals it
    first, keeps it once the site takes it, and the command's output says so; refused, the row it replaced comes back."""
    s = MemoryStore(); tid = Factory(s).task('Market data')
    # ...A NEW ACCOUNT'S PASSWORD IS NEVER THE AGENT'S (walk 10, 2026-11-23: told ten times to run signup, it typed its own into every form):
    # its press on a form that makes one is the sign-up's to make, and nothing it typed is kept
    page = UpPage(pw='typed-by-the-agent-1!', new=True)
    assert signin.pressing(s, tid, 'sess1', 'rentscope.example', conn=page) == signin.UNSAVED
    assert signin.saved(s, 'rentscope.example') is None and signin.settled(s, 'sess1', conn=page) == ''
    # ...on a site with a saved sign-in, what its press sent is kept as it was
    signin.save(s, 'rentscope.example', USER, PW)
    signin.pressing(s, tid, 'sess1', 'rentscope.example', conn=page)
    page.go('data', 'https://www.rentscope.example/data')
    line = signin.settled(s, 'sess1', conn=page)
    assert 'kept' in line and 'Next time' not in line
    assert vault.unseal(signin.saved(s, 'rentscope.example')['Secret']) == 'typed-by-the-agent-1!'
    signin.save(s, 'vacancyiq.example', USER, PW)
    page = UpPage('https://vacancyiq.example/signup', pw='weak')
    signin.pressing(s, tid, 'sess1', 'vacancyiq.example', conn=page)
    with mock.patch.object(signin, 'REJECT_WAIT', 0): assert signin.settled(s, 'sess1', conn=page) == ''
    assert vault.unseal(signin.saved(s, 'vacancyiq.example')['Secret']) == PW, 'the sign-in that works is back'


def test_an_agents_sign_in_on_a_site_with_nothing_saved_is_a_sign_in_never_a_sign_up():
    """Walk 11: the agent typed a user name and password into a site's sign-in form - nothing saved for the site - and the gate ran Taskuary's
    sign-up on that sign-in form. A sign-in press is a sign-in: it goes, a refusal keeps nothing, one the site lets in is kept as signed in."""
    from taskuary import ledger
    s = MemoryStore(); tid = Factory(s).task('Trial account for Erin')
    login = UpPage('https://www.trailhub.example/login', pw='Typed-by-the-agent-7!')
    assert signin.pressing(s, tid, 'sess1', 'trailhub.example', conn=login) is None, 'the press goes - no sign-up is run on it'
    with mock.patch.object(signin, 'REJECT_WAIT', 0): assert signin.settled(s, 'sess1', conn=login) == ''
    assert signin.saved(s, 'trailhub.example') is None and not ledger.rows(s, 'account'), 'a refused sign-in keeps nothing'
    login = UpPage('https://www.trailhub.example/login', pw='Typed-by-the-agent-7!')
    signin.pressing(s, tid, 'sess1', 'trailhub.example', conn=login)
    login.go('data', 'https://www.trailhub.example/boards')
    assert 'kept' in signin.settled(s, 'sess1', conn=login)
    assert [r['Act'] for r in ledger.rows(s, 'account')] == ['signed_in'] and signin.listing(s)[0]['confirmed']


def test_a_password_the_agent_types_into_a_sign_up_form_is_replaced_by_the_sign_ups_own_and_kept_unconfirmed():
    """Walk 11: a sign-up typed into the page by hand (fill, fill, click Create) left nothing in the vault. A press on a form that MAKES a
    password (typed twice, or marked new-password) is refused as before, and the sign-up runs on that form: a password of Taskuary's own, kept
    for the agent, on the record as made - unconfirmed until a signed-in page, which a later act on the site confirms. The agent's password and
    Taskuary's go nowhere but the vault."""
    from taskuary import browsergate, ledger
    s = MemoryStore(); tid = Factory(s).task('Trial account for Erin'); agents, logs, made = 'Typed-by-the-agent-7!', [], []
    hid = logger.add(lambda m: logs.append(str(m)), level='DEBUG')
    try:
        page = UpPage('https://www.trailhub.example/signup', pw=agents, new=True)
        assert signin.pressing(s, tid, 'sess1', 'trailhub.example', conn=page) == signin.UNSAVED and signin.saved(s, 'trailhub.example') is None
        ok, said = signing_up(s, tid, page, lambda sid, site, c: c.go('more', 'https://www.trailhub.example/welcome') or {'ok': True, 'user': USER}, made)
        row = signin.saved(s, 'trailhub.example')
        assert (vault.unseal(row['Secret']), vault.unseal(row['User']), row['SavedBy'], row['Task']) == (made[0], USER, 'taskuary', tid)
        assert made[0] != agents and [r['Act'] for r in ledger.rows(s, 'account')] == [signin.MADE]
        assert signin.listing(s)[0]['by'] == 'agent' and not signin.listing(s)[0]['confirmed']
        page.go('data', 'https://www.trailhub.example/boards')                      # ...a later page of it, signed in
        with mock.patch.object(signin, 'connect', return_value=page), mock.patch.object(browsergate, '_outcome', return_value=''):
            browsergate.outcome('sess1', s)
        assert signin.listing(s)[0]['confirmed'] and ledger.rows(s, 'account')[0]['Act'] == 'signed_in'
    finally: logger.remove(hid)
    trace = json.dumps([s._rows('SELECT * FROM audit'), s._rows('SELECT * FROM comment'), ledger.rows(s), said, logs], default=str)
    assert agents not in trace and made[0] not in trace


def test_a_sign_up_whose_first_step_asks_only_the_email_is_made_on_its_password_step():
    """An email-first sign-up: step one has no password box, so its press goes and only the email is remembered; on the password step the
    agent's own password typed twice is the sign-up's to replace, and the account is kept under step one's email."""
    s = MemoryStore(); tid = Factory(s).task('Trial account for Erin'); signin._USERS.clear(); made = []
    step1 = UpPage('https://id.boardly.example/signup', pwbox=False)
    assert signin.pressing(s, tid, 'sess1', 'boardly.example', conn=step1) is None and signin.saved(s, 'boardly.example') is None
    step2 = UpPage('https://id.boardly.example/signup/password', user='', pw='Typed-by-the-agent-7!', new=True)
    assert signin.pressing(s, tid, 'sess1', 'boardly.example', conn=step2) == signin.UNSAVED
    with mock.patch.object(signin, 'CODE_INLINE', 0), mock.patch.object(signin, 'code_watch', lambda *a, **k: None):
        ok, said = signing_up(s, tid, step2, lambda sid, site, c: c.go('code', 'https://id.boardly.example/verify') or {'ok': True, 'user': ''}, made)
    from taskuary import ledger
    assert [r['Act'] for r in ledger.rows(s, 'account')] == [signin.MADE], 'a code still asked: made, not confirmed'
    row = signin.saved(s, 'boardly.example')
    assert (vault.unseal(row['User']), vault.unseal(row['Secret'])) == (USER, made[0]) and said.startswith('Not an account yet')


def test_a_sign_in_with_the_saved_password_keeps_nothing_new():
    from taskuary import ledger
    s = MemoryStore(); tid = Factory(s).task('Market data'); signin.save(s, 'rentscope.example', USER, PW)
    before = signin.saved(s, 'rentscope.example')
    page = UpPage('https://www.rentscope.example/login', pw=PW)
    signin.pressing(s, tid, 'sess1', 'rentscope.example', conn=page)
    page.go('data', 'https://www.rentscope.example/data')
    assert signin.settled(s, 'sess1', conn=page) == '' and signin.saved(s, 'rentscope.example') == before
    assert [r['Act'] for r in ledger.rows(s, 'account')] == ['given'], 'no account made by the agent'


def test_a_held_sign_up_is_sent_on_its_own_tab_only_never_the_tab_shown():
    """Walk 5, 2026-11-19: a sign-up held on one site's tab stayed lit while another site's tab was shown, and his Approve ran on that other
    site's page. The card names the tab it was held on; his press sends the form there only - while that tab is on its page - and where it
    left, nothing is sent and he reads why."""
    from taskuary import browsergate
    s = MemoryStore(); tid = Factory(s).task('Trial accounts for Erin'); page = UpPage(); page.target = 'T1'
    with gate(True), on_page(page.href), mock.patch.object(signin, 'connect', return_value=page):
        ok, said = signin.signup(s, tid, 'sess1')
    assert ok and said.startswith('HELD for the owner')
    [rv] = s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))
    p = json.loads(rv['DraftText'])
    assert (p['action'], p['signup'], p['tab']) == ('browser_act', 'rentscope.example', 'T1')
    shown = {'id': 'T2', 'url': 'http://127.0.0.12:8080/quota'}
    attached, told = [], []
    def exact(url, tab, exact=False): attached.append((tab, exact)); return UpPage(user='')
    with mock.patch.object(browserview, 'pages', return_value=[{'id': 'T1', 'url': p['url']}, shown]), mock.patch.object(signin, 'Cdp', exact),          mock.patch.object(signin, '_cdp_url', return_value='ws://x'), mock.patch.object(signin, 'type_new', lambda *a: 1),          mock.patch.object(signin, 'send_new', lambda sid, site, c: c.go('data', 'https://www.rentscope.example/data') or {'ok': True}),          mock.patch.object(signin, 'SETTLE', 0), mock.patch.object(browsergate, '_tell', lambda s_, t, text, **k: told.append(text)),          mock.patch.object(browserview, 'state', return_value={'open': True, 'url': shown['url']}):
        browsergate.perform(s, tid, p)
    assert attached == [('T1', True)], 'on the tab it was held on, never the one shown'
    assert told and told[0].startswith('The owner approved the sign-up on rentscope.example. rentscope.example took the sign-up'), told          # ...its form names nobody here
    # WALK 8 (2026-11-20): the agent took that tab on to the next vendor - as it was told it could - and the held card went off the chat. A held
    # sign-up stays lit wherever its tab goes; his press opens its form again in a tab of Taskuary's own, fills back the boxes kept with it, sends
    left = [{'id': 'T1', 'url': shown['url']}]
    again, told = UpPage(user=''), []
    class Own:
        def __init__(self, sid, url): self.url = url
        def __enter__(self): again.href = self.url; return again, True
        def __exit__(self, *a): pass
    with mock.patch.object(browserview, 'pages', return_value=left), mock.patch.object(signin, 'tab_at', Own), mock.patch.object(signin, 'type_new', lambda *a: 1), \
         mock.patch.object(signin, 'send_new', lambda sid, site, c: c.go('data', 'https://www.rentscope.example/data') or {'ok': True}), \
         mock.patch.object(signin, 'SETTLE', 0), mock.patch.object(browsergate, '_tell', lambda s_, t, text, **k: told.append(text)):
        browsergate.perform(s, tid, p)
    assert any(x.startswith(signin.REFILL) and 'Alex Doyle' in x for x in again.ran), 'the boxes kept with the card filled back'
    assert told[0].startswith('The owner approved the sign-up on rentscope.example. rentscope.example took the sign-up as'), told


def test_a_browser_socket_that_times_out_is_a_browser_that_did_not_answer():
    """The vendor walk, 2026-11-19: a page hung on a site that never answered, the DevTools socket raised its own TimeoutError, and the code
    watch died on it (no caller expects one) - the code LienLens emailed was never typed."""
    c = signin.Cdp.__new__(signin.Cdp); c.n, c.session, c.events = 0, None, []
    class Ws:
        def send(self, m): pass
        def recv(self, timeout=None): raise TimeoutError('timed out in 10.0s')
    c.ws = Ws()
    with pytest.raises(signin.SignInError): c.call('Runtime.evaluate')
    c.ws.send = lambda m: (_ for _ in ()).throw(ConnectionError('no close frame received or sent'))
    with pytest.raises(signin.SignInError): c.fields('')


# ONE NAME FOR A SITE (the roads audit, 2026-11-19): one payment step read www.toll.example on its card, toll.example on its hand-over and
# toll.example:8443 on the page - every surface names it by signin.site_name
def test_a_site_is_named_one_way_on_every_card_and_hand_over():
    for where in ('https://www.toll.example:8443/pay?x=1', 'https://pay.toll.example/', 'toll.example', 'WWW.Toll.Example.'):
        assert signin.site_name(where) == 'toll.example', where
    assert signin.site_name('http://127.0.0.6:8080/x') == '127.0.0.6'
    with mock.patch.object(signin, 'page_name', return_value='Northwind vendor portal'):
        assert signin.site_name('http://127.0.0.6:8080/x', 's1') == 'Northwind vendor portal'
    assert signin.site_name('') == ''
    from taskuary import browsergate
    pg = {'url': 'https://www.toll.example:8443/pay', 'elements': '- button "Pay $412.50" [ref=e12]'}
    assert browsergate.target({'verb': 'click', 'args': ['click', '@e12']}, pg).endswith(' on toll.example')


# WHICH KIND OF ASK, SAID BY THE SERVER (the roads audit, 2026-11-19): the page read `signin:` / `yourturn:` off the id in five places
def test_every_open_ask_carries_its_kind_and_site_so_the_page_never_reads_the_id():
    assert ws.ask_of(f'{signin.PREFIX}toll.example') == {'ask': 'signin', 'site': 'toll.example'}
    assert ws.ask_of(f'{browserview.TURN_PREFIX}ab12') == {'ask': 'turn', 'site': ''}
    assert ws.ask_of('q:where') == {'ask': 'question', 'site': ''}
    e = {'Id': 1, 'RequestId': f'{signin.PREFIX}toll.example', 'Kind': 'input_needed', 'Text': 'Sign in to toll.example', 'Sid': 's1', 'CreatedAt': 'now'}
    assert ws._public_request(e)['ask'] == 'signin' and ws._public_request(e)['site'] == 'toll.example'


# THE ONE FACT OF A TASK'S BROWSER is the server's (browserview.pane): whether he has a part on its page, and whether it is on his screen
def test_the_server_says_whether_he_is_needed_on_the_page():
    s = MemoryStore(); tid = s.create_task({'Title': 'Read the toll statement', 'Kind': 'general', 'Status': 'open'}, 'owner')
    act = lambda sid: {'DraftText': json.dumps({'action': 'browser_act', 'sid': sid})}
    waits = lambda ask, acts=(), sid='': browserview.pane(s, tid, sid, ask, list(acts))['waits']
    assert not waits(None) and not waits({'ask': 'question'})
    assert waits({'ask': 'signin', 'site': 'bank.example'}) and waits({'ask': 'turn'})
    assert waits(None, [act('s1')], 's1') and not waits(None, [act('s2')], 's1')
    assert not waits(None, [{'DraftText': json.dumps({'action': 'shell_act', 'sid': 's1'})}], 's1')


# ...AND IT RIDES THE PAYLOAD THAT CARRIES THE ASK (chatlog.beside), every kind's: a coding task read its chat's own state once at opening, so
# its agent's hand-over never drew the page (the design loop, 2026-11-20)
def test_the_chat_payload_says_whether_he_is_needed_on_the_page():
    from taskuary import chatlog, taskstate
    s = MemoryStore()
    tid = s.create_task({'Title': 'Comment the ledger totals', 'Kind': 'coding', 'Status': 'in_progress'}, 'owner')
    with mock.patch.object(taskstate, 'asking', return_value={'ask': 'turn', 'request_id': 'yourturn:1', 'text': 'sign in'}):
        assert chatlog.beside(s, tid, [], False, None)['needsOwner'] is True
    with mock.patch.object(taskstate, 'asking', return_value={'ask': 'question', 'request_id': 'q1', 'text': 'which month?'}):
        assert chatlog.beside(s, tid, [], False, None)['needsOwner'] is False


def test_the_payload_that_says_he_is_needed_on_a_page_carries_that_page():
    """Walk 6: after a reload the chat drew at its whole width, and narrowed to its half a beat later, once the page's session list and the
    view's own read of the browser answered. The payload carries the browser's one fact and its live session, so the first paint already
    stands beside it - a page the agent works in too, no step of his on it (the owner, 2026-12-09); none with no live session."""
    from taskuary import general, taskstate
    s = MemoryStore(); tid = s.create_task({'Title': 'Comment the ledger totals', 'Kind': 'coding', 'Status': 'in_progress'}, 'owner')
    live = mock.Mock(sid='gal1', hears_mid_turn=lambda: True)
    with mock.patch.object(browserview, 'state', lambda sid, fresh=False: {'open': True, 'url': 'https://portal.vendor.example/login', 'port': 9}):
        with mock.patch.object(taskstate, 'asking', return_value={'ask': 'turn', 'request_id': 'yourturn:1', 'text': 'sign in'}):
            with mock.patch.object(general, '_live_of', return_value=live): got = chatlog.beside(s, tid, [], False, None)['page']
            assert (got['open'], got['url'], got['sid'], got['shown']) == (True, 'https://portal.vendor.example/login', 'gal1', True), got
            assert chatlog.beside(s, tid, [], False, None)['page'] is None, 'no live session'
        with mock.patch.object(taskstate, 'asking', return_value=None), mock.patch.object(general, '_live_of', return_value=live):
            got = chatlog.beside(s, tid, [], False, None)
            assert got['needsOwner'] is False and (got['page']['shown'], got['page']['waits']) == (True, False), got


def test_a_press_of_done_is_told_as_a_press_never_as_a_sign_in():
    """Round 3, 2026-11-22: I'm done pressed on a sign-up page with nothing typed told the agent "the owner signed in on the page themselves".
    Seen on the page, he signed in; only pressed, the agent is told he pressed, and looks before it goes on."""
    from unittest import mock
    from taskuary.store import MemoryStore
    s = MemoryStore(); tid = s.create_task({'Title': 'Sign up for DealFlow', 'Kind': 'general', 'Status': 'in_progress'}, 'owner')
    with mock.patch.object(signin, '_continue') as told, mock.patch.object(signin, 'keep_typed', return_value=''):
        signin._through(s, tid, 'signin:dealflow.example', 'dealflow.example')
    did, said = told.call_args.kwargs['words']
    assert did == "You pressed I'm done on dealflow.example" and 'themselves' not in said and "pressed I'm done" in said


def test_a_site_on_a_bare_address_is_named_by_its_title_s_site_part_never_the_whole_title():
    "Round 2, 2026-11-22: the hand-over read \"Sign in to Sign in - DealFlow Pro to continue\" - the page's whole title used as the site's name."
    from unittest import mock
    from taskuary import signin
    class C:
        def js(self, _): return '["Sign in - DealFlow Pro", "", "http://127.0.0.1:18791/s/dealflow/login"]'
        def close(self): pass
    with mock.patch.object(signin, 'connect', return_value=C()):
        assert signin.page_name('s1', '127.0.0.1') == 'DealFlow Pro'


def test_a_new_password_is_in_every_box_or_the_sign_up_says_which_did_not_keep_it():
    """Walk 7, 2026-11-23: the app's own sign-up left the first Password box empty and only the confirm box filled - the form said "Passwords
    do not match" and the command said only that it stayed up. Every box holds the one password, read back; a box that lost it is typed
    again, and one that will not keep it is said in plain words."""
    class Page:
        def __init__(self, sticky): self.boxes, self.at, self.redraw, self.sticky = ['', ''], 0, True, sticky
        def js(self, code):
            if code == signin.FORMS: return []
            if code.startswith(f'({signin.MARK})'): return False
            if code.startswith(f'({signin.KEPT})'): return [b == json.loads(code[len(signin.KEPT) + 3:-1]) for b in self.boxes]
            self.at = int(code[len(signin.PASSBOX) + 3:-1])
            return {'n': 2, 'top': True, 'href': 'https://mail.vendor.example/signup', 'focused': self.at >= 0}
        def type(self, pw):
            self.boxes[self.at] = '' if self.sticky and self.at == 0 else pw          # ...or a box that never keeps it
            # ...the form re-draws its first box as the second is typed
            if self.at == 1 and self.redraw: self.boxes[0], self.redraw = '', False
    with mock.patch.object(signin, '_guard'):
        p = Page(sticky=False)
        assert signin.type_new('s1', 'vendor.example', 'Pw-1a!', p) == 2 and p.boxes == ['Pw-1a!', 'Pw-1a!']
        with pytest.raises(signin.SignInError, match='1 of its 2 password boxes'): signin.type_new('s1', 'vendor.example', 'Pw-1a!', Page(sticky=True))


class TwoForms:
    """A page with a Login form above a Create Account form, each a user box and a password box, named alike (acct, pw) - the forms as FORMS
    reads them off a real Chrome (checked on one), the agent's user name typed into the lower one and its focus left there."""
    HREF = 'https://news.vendor.example/login'
    def __init__(self, focus=1, auto=('', '')):
        self.forms = [{'acct': '', 'pw': '', 'auto': auto[0]}, {'acct': 'nwfin_seats', 'pw': '', 'auto': auto[1]}]
        self.focus, self.mark, self.at, self.sent = focus, None, None, None
    def boxes(self): return [i for i in range(2) if self.mark is None or self.mark == i]
    def js(self, code):
        if code == signin.FORMS:
            return [{'pw': 1, 'typed': bool(f['pw']), 'filled': int(bool(f['acct'])), 'active': self.focus == i, 'new': f['auto'] == 'new-password',
                     'current': f['auto'] == 'current-password'} for i, f in enumerate(self.forms)]
        if code.startswith(f'({signin.MARK})'): self.mark = json.loads(code[len(signin.MARK) + 3:-1]); return self.mark is not None
        if code.startswith(f'({signin.KEPT})'): return [self.forms[i]['pw'] == json.loads(code[len(signin.KEPT) + 3:-1]) for i in self.boxes()]
        if code.startswith(f'({signin.PASSBOX})'):
            n, bs = int(code[len(signin.PASSBOX) + 3:-1]), self.boxes()
            if 0 <= n < len(bs): self.at = bs[n]
            return {'n': len(bs), 'top': True, 'href': self.HREF, 'focused': 0 <= n < len(bs)}
        return ''
    def type(self, pw): self.forms[self.at]['pw'] = pw
    def enter(self): self.sent = self.at


def test_a_sign_up_beside_a_sign_in_form_fills_and_sends_only_the_form_the_agent_was_filling():
    """Walk 13: a page with a Login form and a Create Account form, each a user box and a password. Nothing was typed in either password box, so
    no form was marked: the new password went into both, and Enter was pressed in the first - the Login - "Bad login" three times, and the
    account was left for the owner to make by hand. Only the form the agent was filling gets the password, and Enter is pressed there."""
    site = 'vendor.example'
    with mock.patch.object(signin, '_guard', return_value={}), mock.patch.object(signin, 'accepted', return_value=True), \
         mock.patch.object(signin, 'answered', return_value=200), mock.patch.object(signin, 'SETTLE', 0):
        p = TwoForms()
        assert signin.type_new('s1', site, 'Pw-1a!', p) == 1
        assert [f['pw'] for f in p.forms] == ['', 'Pw-1a!'], 'the Login form is never typed into'
        assert signin.send_new('s1', site, p)['ok'] and p.sent == 1, 'Enter goes into the Create Account form'
        # ...the focus elsewhere: the boxes the agent filled say which; and where it filled none, the page's own marks
        p = TwoForms(focus=None); signin.type_new('s1', site, 'Pw-1a!', p); assert [f['pw'] for f in p.forms] == ['', 'Pw-1a!']
        p = TwoForms(focus=None, auto=('', 'current-password')); p.forms[1]['acct'] = ''
        signin.type_new('s1', site, 'Pw-1a!', p); assert [f['pw'] for f in p.forms] == ['Pw-1a!', ''], 'the one not marked as the sign-in'
        # ...and nothing to tell them apart: nothing is typed into a guess, and the agent is told what to do
        p = TwoForms(focus=None); p.forms[1]['acct'] = ''
        with pytest.raises(signin.SignInError, match='fill its own boxes'): signin.type_new('s1', site, 'Pw-1a!', p)
        assert [f['pw'] for f in p.forms] == ['', '']


def test_an_account_the_agent_made_is_one_vault_row_he_can_read_and_the_next_task_is_told():
    """WALK 9 (2026-11-23): a test inbox the agent made had no password anywhere - the site's next step stood on the same page, read as "kept
    its form up", and the row went; and the next tasks, asked to use "that email", knew of no inbox. A password a site was sent stays in the
    one vault unless the site said no: shown with its user name and the task that made it, "not signed in with yet" until a sign-in went in,
    its password his to reveal, and named (never the password) to every agent."""
    from taskuary import docsync
    s = MemoryStore(); tid = Factory(s).task('A test inbox'); typed = []
    ok, said = signing_up(s, tid, UpPage('https://mail.inbox.example/signup'), lambda *a: {'ok': False}, typed)
    assert not ok and 'kept with the owner' in said, said
    [row] = signin.listing(s)
    assert (row['site'], row['user'], row['by'], row['task'], row['confirmed']) == ('inbox.example', USER, 'agent', tid, False), row
    assert signin.reveal(s, 'inbox.example') == typed[0] and typed[0] not in json.dumps(row)
    # ...WALK 13: and no line says an account was made - the site never took the form ("The account was created", the phone repeated)
    lines = lambda: [c['Body'] for c in s.list_comments(tid) if c['Body'].startswith('Kept the')]
    assert lines() == []
    told = docsync.agent_systems(s)
    assert f'inbox.example as {USER} (made by the agent on' in told and 'not signed in with yet' in told and typed[0] not in told
    signin._used(s, 'inbox.example', tid)                # ...the site took a sign-in with it: the account is on the record (ledger.account)
    assert signin.listing(s)[0]['confirmed']
    assert [l for l in lines() if 'inbox.example account' in l], 'said once a sign-in with it went in'
    # ...and an account made AGAIN is unconfirmed again until a site takes the new one
    signin.save(s, 'inbox.example', USER, 'Another-pw-2!', by='taskuary', task=tid)
    s._exec('UPDATE signin_vault SET SavedAt=SavedAt+5 WHERE Site=?', ('inbox.example',))
    assert not signin.listing(s)[0]['confirmed']
    # ...WALK 11: a sign-up whose next page is the form's next step (a birth date, required and empty) is no account yet - it read "confirmed"
    # for an account the site then refused; the page past every step is one
    class NextStep(UpPage):
        def js(self, expr): return self.state == 'birthdate' if expr == signin.ASKS else super().js(expr)
    def to(state): return lambda sid, site, c: c.go(state, f'https://signup.mail.example/{state}') or {'ok': True, 'user': USER}
    assert signing_up(s, tid, NextStep('https://signup.mail.example/signup'), to('birthdate'))[0]
    assert not next(r for r in signin.listing(s) if r['site'] == 'mail.example')['confirmed']
    assert any('mail.example sign-up' in l and 'asks more' in l for l in lines()) and not any('mail.example account' in l for l in lines())
    assert signing_up(s, tid, NextStep('https://signup.mail.example/signup'), to('inbox'))[0]
    assert next(r for r in signin.listing(s) if r['site'] == 'mail.example')['confirmed']
    assert any('mail.example account' in l for l in lines())
    # ...and the saved sign-in typed again by Taskuary, then pressed by the agent, stays the owner's own row
    signin.save(s, 'bank.example', USER, PW)
    signin.pressing(s, tid, 'sess1', 'bank.example', conn=UpPage('https://www.bank.example/signin', pw=PW))
    assert next(r for r in signin.listing(s) if r['site'] == 'bank.example')['by'] == 'owner'


def test_an_account_a_site_took_on_one_task_is_known_on_another_and_a_sign_up_it_refused_writes_nothing():
    """The design review, 2026-11-23: whether an account exists was read off the vault's own columns (LastUsed, SavedBy), the next task told
    it by one door and not another. The account is on the record once the site lets it past (signin._answered -> ledger.account), and every
    task reads it there - the agent's systems, its task's facts, its search. A sign-up the site turned down is no account anywhere."""
    from taskuary import agenttools, docsync, ledger
    s = MemoryStore(); f = Factory(s); made, later, refused = f.task('Market data'), f.task('Pull the rent comps'), f.task('Another vendor')
    def took(sid, site, c): c.go('data', 'https://www.rentscope.example/data'); return {'ok': True, 'user': USER}
    assert signing_up(s, made, UpPage(), took)[0]
    told = docsync.agent_systems(s)
    assert f'rentscope.example as {USER} (made by the agent on TQ-{made:04d})' in told and 'not signed in with yet' not in told, told
    assert any('an account on rentscope.example' in x for x in ledger.of_task(s, made))
    assert 'account: rentscope.example' in agenttools._call(s, later, 'search_tasks', {'query': 'rentscope'}, {}, ())
    ok, said = signing_up(s, refused, UpPage('https://www.inbox.example/signup'), lambda *a: {'ok': False, 'why': 'That email is already in use'})
    assert not ok and 'already in use' in said, said
    assert [r['Subject'] for r in ledger.rows(s, 'account')] == ['rentscope.example'] and not signin.saved(s, 'inbox.example')


# ── SIGN-UPS USE HIS MAILBOX AND DETAILS (the owner, 2026-11-24): real sites refuse a throwaway inbox ───────────────────────────────────
MAILBOX = 'alex@northwind.example'
def his_mailbox(s, **d):
    s.save_source({'Channel': 'email', 'Address': MAILBOX, 'Owner': 'o', 'Active': 1, 'ConfigJson': '{}'}, 'o')
    return signin.set_identity(s, {'mailbox': MAILBOX, **d})


class WhoPage(UpPage):
    """A sign-up form whose email (the agent's throwaway in it), company and name boxes Taskuary fills from what sign-ups use, as BOXES reads
    them off a real Chrome: what SET wrote into each box, kept."""
    BOXES = [{'k': 'email|email|', 'a': '', 't': 'email', 'n': 'email ', 'v': True, 'at': True},
             {'k': 'text|company|', 'a': 'organization', 't': 'text', 'n': 'company ', 'v': False, 'at': False},
             {'k': 'text|fullname|', 'a': 'name', 't': 'text', 'n': 'fullname ', 'v': False, 'at': False}]
    def __init__(self, *a, **k): super().__init__(*a, **k); self.who = []
    def js(self, expr):
        if expr == signin.BOXES: return self.BOXES
        if expr.startswith(f'({signin.SET})'):
            self.who.append({k: v for _i, k, v in json.loads(expr[len(signin.SET) + 3:-1])}); self.user = self.who[-1].get('email|email|') or self.user
            return len(self.who[-1])
        return super().js(expr)


def test_a_sign_up_uses_his_mailbox_and_details_on_his_press_and_its_code_comes_back_to_that_mailbox():
    """A trial site refused the address an agent made for itself. With Sign-ups use set, the sign-up is one card that names his mailbox and
    details - nothing of his typed before the press, the judge not asked - and his press fills the form's email (the agent's throwaway replaced),
    company and name boxes, makes and keeps the password under his mailbox, and the code the site emails to that mailbox is typed from it."""
    from taskuary import browsergate
    s = MemoryStore(); tid = Factory(s).task('Trial account on RentScope')
    his_mailbox(s, company='Northwind', name='Alex Doyle')
    page = WhoPage(user='alex.trial77@tempbox.example'); page.fields_ = [{'k': 'email', 't': 'email', 'v': 'alex.trial77@tempbox.example'}]
    judged = []
    with gate(False), mock.patch.object(browsergate, 'judge', lambda *a, **k: judged.append(a) or [{'hold': False}]), on_page(page.href), \
         mock.patch.object(signin, 'connect', return_value=page):
        ok, said = signin.signup(s, tid, 'sess1')
    assert ok and said.startswith('HELD for the owner') and not judged and not page.who, said
    [rv] = s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))
    p = json.loads(rv['DraftText'])
    assert p['what'] == f'Make an account on rentscope.example with {MAILBOX} and Northwind, Alex Doyle', p['what']
    assert p['as'] == {'mailbox': MAILBOX, 'company': 'Northwind', 'name': 'Alex Doyle'}
    again, codes, told = WhoPage(user='alex.trial77@tempbox.example'), [], []
    class Own:
        def __init__(self, sid, url): self.url = url
        def __enter__(self): again.href = self.url; return again, True
        def __exit__(self, *a): pass
    def send(sid, site, c):
        s.add_message({'Channel': 'email', 'SourceName': MAILBOX, 'FromEmail': 'no-reply@rentscope.example', 'FromName': 'RentScope',
                       'RecipientsJson': json.dumps({'to': [MAILBOX]}), 'Subject': 'Your RentScope code', 'BodyText': 'Your code is 552019.'})
        c.go('code', 'https://www.rentscope.example/verify'); return {'ok': True}
    def code(c, site, make): codes.append(make()); c.go('data', 'https://www.rentscope.example/data')
    with mock.patch.object(browserview, 'pages', return_value=[]), mock.patch.object(signin, 'tab_at', Own), mock.patch.object(signin, 'type_new', lambda *a: 1), \
         mock.patch.object(signin, 'send_new', send), mock.patch.object(signin, '_type_code', code), mock.patch.object(signin, 'SETTLE', 0), \
         mock.patch.object(browsergate, '_tell', lambda s_, t, text, **k: told.append(text)):
        browsergate.perform(s, tid, p)
    assert again.who == [{'email|email|': MAILBOX, 'text|company|': 'Northwind', 'text|fullname|': 'Alex Doyle'}] and codes == ['552019'], (again.who, codes)
    assert vault.unseal(signin.saved(s, 'rentscope.example')['User']) == MAILBOX
    assert told[0].startswith(f'The owner approved the sign-up on rentscope.example. rentscope.example took the sign-up as {MAILBOX}'), told


def test_a_sign_up_the_agent_filled_with_his_own_details_is_his_card_and_names_them():
    """The owner, 2026-11-25: for a sign-up he asked for the agent may use his real name, company and mailbox - each one a fact of its brief -
    and the form is sent only on his press, the card naming them; one it filled with a throwaway is its own, as before."""
    from taskuary import brief, browsergate
    s = MemoryStore(); tid = Factory(s).task('Trial account on RentScope')
    s.save_source({'Channel': 'email', 'Address': MAILBOX, 'Owner': 'o', 'Active': 1, 'ConfigJson': '{}'}, 'o')
    for k, v in (('owner_name', 'Alex Doyle'), ('owner_company', 'Northwind'), ('owner_email', MAILBOX)): s.set_setting(k, v, 'owner')
    assert all(x in brief.background(s) for x in ('Name: Alex Doyle', 'Company: Northwind', f'Email: {MAILBOX}'))
    page = WhoPage(user=MAILBOX); page.fields_ = [{'k': 'email', 't': 'email', 'v': MAILBOX}, {'k': 'fullname', 't': 'text', 'v': 'Alex Doyle'}]
    with gate(False), mock.patch.object(browsergate, 'judge', lambda *a, **k: [{'hold': False}]), on_page(page.href), \
         mock.patch.object(signin, 'connect', return_value=page):
        ok, said = signin.signup(s, tid, 'sess1')
    assert ok and said.startswith('HELD for the owner') and not page.who, said
    [rv] = s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))
    p = json.loads(rv['DraftText'])
    assert p['what'] == f'Make an account on rentscope.example with {MAILBOX} and Alex Doyle', p['what']
    assert 'as' not in p                                   # ...his press sends the form as the agent filled it
    assert signin.typed_his(s, {'user': 'alex.trial77@tempbox.example', 'fields': [{'v': 'Sam Stone'}]}) == {}


def test_sign_ups_use_only_a_mailbox_taskuary_reads_and_empty_is_as_before():
    """A code sent where Taskuary reads nothing reaches nobody: a mailbox that is not connected is refused, and one disconnected later is no
    longer used. Empty, a sign-up is today's: the judge decides, the form goes as the agent filled it, and nothing of his is typed."""
    s = MemoryStore(); tid = Factory(s).task('Market data')
    with pytest.raises(ValueError): signin.set_identity(s, {'mailbox': 'someone@elsewhere.example'})
    assert signin.identity(s) == {}
    his_mailbox(s, phone='555-0100')
    assert signin.identity(s) == {'mailbox': MAILBOX, 'phone': '555-0100'}
    for r in s.list_sources(): s.delete_source(r['SourceId'])
    assert signin.identity(s) == {'phone': '555-0100'}
    signin.set_identity(s, {})
    page = WhoPage()
    ok, said = signing_up(s, tid, page, lambda sid, site, c: c.go('data', 'https://www.rentscope.example/data') or {'ok': True, 'user': USER})
    assert ok and not said.startswith('HELD') and page.who == [], said


def test_the_owner_alone_reads_and_sets_what_sign_ups_use():
    s = server.store
    s.save_source({'Channel': 'email', 'Address': MAILBOX, 'Owner': 'o', 'Active': 1, 'ConfigJson': '{}'}, 'o')
    try:
        r = c.post('/api/signins/as', json={'mailbox': MAILBOX, 'company': ' Northwind '})
        assert r.status_code == 200 and r.json()['data'] == {'mailbox': MAILBOX, 'company': 'Northwind'}, r.text
        got = c.get('/api/signins/as').json()
        assert got['data']['mailbox'] == MAILBOX and MAILBOX in got['mailboxes']
        assert c.post('/api/signins/as', json={'mailbox': 'x@elsewhere.example'}).status_code == 422
        assert c.get('/api/signins/as', headers=AGENT).status_code == 403
        assert c.post('/api/signins/as', json={'mailbox': ''}, headers=AGENT).status_code == 403
    finally: signin.set_identity(s, {})


def test_his_mailbox_goes_only_into_a_box_that_asks_an_email_never_the_account_name_a_sign_up_makes():
    """Walk 18: on Proton the account name box - named "email", marked autocomplete=username, "@proton.me" beside it - IS the new address. Sign-ups
    use wrote his mailbox over the username the agent had typed there; the site emptied it and the sign-up failed. His mailbox goes into the box
    the page marks as an email (the recovery address), the agent's username is kept, and a box already filled stays as it was. The boxes are as
    BOXES reads them off a real Chrome on a Proton-shaped form."""
    boxes = [{'k': 'text|email|email', 'a': 'username', 't': 'text', 'n': 'email email', 'v': True, 'at': False},
             {'k': 'email|recoveryEmail|recovery', 'a': 'email', 't': 'email', 'n': 'recoveryEmail recovery', 'v': False, 'at': False},
             {'k': 'text|company|', 'a': '', 't': 'text', 'n': 'company ', 'v': False, 'at': False},
             {'k': 'text|fname|', 'a': 'given-name', 't': 'text', 'n': 'fname ', 'v': True, 'at': False}]
    who = {'mailbox': MAILBOX, 'company': 'Northwind', 'name': 'Alex Doyle'}
    assert signin.who_fills(boxes, who) == [[1, 'email|recoveryEmail|recovery', MAILBOX, 'mailbox'], [2, 'text|company|', 'Northwind', 'company']]
    # ...the username box still empty is no box of his either; a box named email that holds the agent's throwaway address takes his mailbox
    assert signin.who_fills([{**boxes[0], 'v': False}], who) == []
    assert signin.who_fills([{'k': 'text|email|', 'a': '', 't': 'text', 'n': 'email ', 'v': True, 'at': True}], who) == [[0, 'text|email|', MAILBOX, 'mailbox']]


def test_a_sign_up_whose_password_boxes_no_longer_match_is_not_sent():
    """Walk 18: Proton's confirm box read "Passwords do not match" after the press. The boxes are read again just before Enter; two that no longer
    hold one password are not sent, and the agent is told why."""
    class Redrawn(TwoForms):
        def js(self, code): return False if code == signin.SAME else super().js(code)
    with mock.patch.object(signin, '_guard', return_value={}), mock.patch.object(signin, 'SETTLE', 0):
        p = Redrawn(); got = signin.send_new('s1', 'vendor.example', p)
    assert not got['ok'] and 'no longer held the same password' in got['why'] and p.sent is None, got


# ── SEVERAL ACCOUNTS A SITE (the owner, 2026-12-17: every sign-in is always saved; "then agent can look up logins and choose the right one").
# The vault kept one sign-in a site, so a second account's wrote over the first. Each account - a site and a user name - is its own row;
# a sign-in types the one account, else the one its agent names, else the one he presses on the card ───────────────────────────────────
BILLING, PW2 = 'billing@northwind.example', 'battery-staple-4?'
class SignInPage:
    def fields(self, want=''): return {'top': True, 'href': 'https://login.bank.example/', 'password': True, 'user': True, 'named': True}
    def close(self): pass


class SeveralAccounts(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore(); self.tid = Factory(self.s).task('Pay the toll'); self.sid = 'sess1'; signin._TRIED.clear()
        signin.save(self.s, 'https://login.bank.example', USER, PW); signin.save(self.s, 'https://login.bank.example', BILLING, PW2)
        self.typed = []
        for p in (on_page('https://login.bank.example/'), mock.patch.object(signin, 'connect', return_value=SignInPage())): p.start(); self.addCleanup(p.stop)
    def fill(self, sid, site, user, pw, **k): self.typed.append((user, pw))

    def test_a_second_account_is_its_own_row_and_a_save_changes_only_its_own(self):
        self.assertEqual(sorted(r['user'] for r in signin.listing(self.s)), [USER, BILLING])
        self.assertEqual((signin.reveal(self.s, 'bank.example', USER), signin.reveal(self.s, 'bank.example', BILLING)), (PW, PW2))
        signin.save(self.s, 'https://login.bank.example', USER.upper(), 'a-new-one-7!')               # ...the same account, any case: that row only
        self.assertEqual(len(signin.accounts(self.s, 'bank.example')), 2)
        self.assertEqual((signin.reveal(self.s, 'bank.example', USER), signin.reveal(self.s, 'bank.example', BILLING)), ('a-new-one-7!', PW2))
        signin.set_key(self.s, 'bank.example', 'JBSWY3DPEHPK3PXP', user=BILLING)
        self.assertEqual({r['user']: r['code'] for r in signin.listing(self.s)}, {USER.upper(): False, BILLING: True})
        with mock.patch.object(browserview, 'forget_site', return_value=0), mock.patch.object(signin, '_forget_live'):
            out = signin.remove(self.s, 'bank.example', user=USER)
            self.assertEqual([r['user'] for r in signin.listing(self.s)], [BILLING], 'his other account of the site stays')
            from taskuary import recentlydeleted
            recentlydeleted.restore(self.s, {}, out['deleted'])                                     # ...and Undo puts it back beside the other
        self.assertEqual(sorted(r['user'] for r in signin.listing(self.s)), sorted([USER.upper(), BILLING]))

    def test_among_several_the_one_its_agent_names_is_typed_and_a_name_it_keeps_none_under_raises_nothing(self):
        out = signin.needs(self.s, self.tid, self.sid, 'bank.example', fill=self.fill, watch=None, account=BILLING)
        self.assertTrue(out['auto']); out['typed'].wait(5)
        self.assertEqual(self.typed, [(BILLING, PW2)])
        self.assertIsNone(signin.pending(self.s, self.tid), 'nothing asked of him')
        t2 = Factory(self.s).task('Read the statement')
        out = signin.needs(self.s, t2, 'sess2', 'bank.example', fill=self.fill, watch=None, account='ray@northwind.example')
        self.assertEqual((out['auto'], out['unknown'], sorted(out['accounts'])), (False, 'ray@northwind.example', sorted([USER, BILLING])))
        self.assertIsNone(signin.pending(self.s, t2)); self.assertEqual(len(self.typed), 1)
        self.assertNotIn(PW, json.dumps(out)); self.assertNotIn(PW2, json.dumps(out))

    def test_with_none_named_nothing_is_typed_and_his_press_on_the_card_types_the_one_he_picked(self):
        from taskuary import pagestep
        out = signin.needs(self.s, self.tid, self.sid, 'bank.example', fill=self.fill, watch=None)
        self.assertEqual((out['auto'], sorted(out['accounts'])), (False, sorted([USER, BILLING])))
        self.assertTrue(stays(lambda: self.typed == [], .2), 'no account is guessed')
        self.assertEqual(signin.pending(self.s, self.tid)['site'], 'bank.example')
        pagestep.sync(self.s, self.tid)
        card = json.loads(pagestep._cards(self.s, self.tid)[0]['DraftText'])
        self.assertEqual(sorted(card['accounts']), sorted([USER, BILLING])); self.assertNotIn(PW, json.dumps(card))
        with self.assertRaises(LookupError): signin.use(self.s, self.tid, 'ray@northwind.example', fill=self.fill)
        signin.use(self.s, self.tid, USER, fill=self.fill)
        self.assertTrue(until(lambda: self.typed == [(USER, PW)] and not signin.pending(self.s, self.tid), 5), self.typed)
        used = {r['user']: bool(r['used']) for r in signin.listing(self.s)}
        self.assertEqual(used, {USER: True, BILLING: False})

    def test_the_tool_is_answered_with_the_names_it_keeps_and_takes_the_one_named(self):
        with mock.patch.object(signin, 'shows_signin', return_value=True):
            got = browserview.hand_over(self.s, self.tid, 'sign in', 'bank.example', self.sid, watch=None, account='ray@northwind.example')
            self.assertFalse(got['ok']); self.assertIn(USER, got['why']); self.assertIn(BILLING, got['why'])
            self.assertIsNone(signin.pending(self.s, self.tid))
            with mock.patch.object(signin, 'type_in', self.fill):
                got = browserview.hand_over(self.s, self.tid, 'sign in', 'bank.example', self.sid, watch=None, account=BILLING)
            self.assertTrue(got['ok'] and got.get('auto'), got); self.assertEqual(self.typed, [(BILLING, PW2)])
        from taskuary import agenttools
        self.assertIn('account', agenttools.TOOLS['hand_over'][2]['properties'])

    def test_the_browser_s_answer_names_the_way_through_every_sign_in_and_says_where_a_login_is_kept(self):
        """His live routine, 2026-12-24: the 9:00 run opened the site, met its sign-in, was told nothing of the login saved for that very page and
        skipped the job as the owner's to sign in for. A site with two accounts, another address or none kept is no dead end either."""
        from taskuary import agenttools, webtools
        signin.save(self.s, 'clock.example', USER, PW, origin='https://online.clock.example')
        page = lambda href, **f: {'top': True, 'user': True, 'named': True, 'usernameFirst': True, 'href': href, **f}
        def answer(f):
            with mock.patch.object(webtools, 'browse', return_value='Done: PAGE'), mock.patch.object(signin, 'fields_of', return_value=f), \
                 mock.patch.object(agenttools, '_browser_sid', return_value=self.sid): return agenttools.call(self.s, self.tid, 'browser', {'act': 'read'}, {})
        said = answer(page('https://online.clock.example/signin?app=1'))
        self.assertIn('keeps the login for https://online.clock.example', said); self.assertIn('hand_over', said); self.assertNotIn(USER, said); self.assertNotIn(PW, said)
        for href in ('https://other.clock.example/signin', 'https://clock.example.evil.test/signin', 'https://bank.example/signin', 'https://nothing-kept.example/login'):
            said = answer(page(href)); self.assertIn('hand_over', said, href); self.assertNotIn('keeps the login', said, href)
        self.assertIn('hand_over', answer(page('https://online.clock.example/code', user=False, usernameFirst=False, otp=True)), 'a code page')
        for f in (page('https://online.clock.example/home', user=False, usernameFirst=False), None): self.assertNotIn('sign_in:', answer(f), f)

    def test_the_one_account_of_a_site_goes_in_by_itself_as_before(self):
        signin.save(self.s, 'https://app.portal.example', 'alexd', PW)
        with on_page('https://app.portal.example/login'):
            out = signin.needs(self.s, self.tid, self.sid, 'portal.example', fill=self.fill, watch=None)
            self.assertTrue(out['auto']); out['typed'].wait(5)
        self.assertEqual(self.typed, [('alexd', PW)])


def test_a_vault_from_before_accounts_keeps_every_row_as_its_users_account():
    "A home whose vault was keyed by site alone: each row stays, typed as before, and a second account of its site is kept beside it."
    s = MemoryStore()
    s.cx.execute('CREATE TABLE signin_vault (Site TEXT PRIMARY KEY, User TEXT, Secret TEXT, SavedAt REAL, SavedBy TEXT, LastUsed REAL, Totp TEXT, Extra TEXT, Task INTEGER, Origin TEXT)')
    s.cx.execute('INSERT INTO signin_vault (Site, User, Secret, SavedAt, SavedBy, Origin) VALUES (?,?,?,?,?,?)',
                 ('bank.example', vault.seal(USER), vault.seal(PW), 1000.0, 'owner', 'https://login.bank.example'))
    s.cx.execute('INSERT INTO signin_vault (Site, User, Secret, SavedAt, SavedBy, Origin) VALUES (?,?,?,?,?,?)', ('portal.example', '', vault.seal(PW2), 1001.0, 'owner', 'https://portal.example'))
    s.cx.commit()
    assert [(r['site'], r['user']) for r in signin.listing(s)] == [('bank.example', USER), ('portal.example', '')]
    assert signin.reveal(s, 'bank.example') == PW and signin.usable(s, 'bank.example', 'https://login.bank.example')['Acct'] == signin.acct(USER)
    signin.save(s, 'https://login.bank.example', BILLING, PW2)
    assert sorted(r['user'] for r in signin.listing(s) if r['site'] == 'bank.example') == sorted([USER, BILLING])
    assert signin.reveal(s, 'bank.example', USER) == PW
    signin.save(s, 'https://portal.example', '', 'changed-5!')               # ...a new password with no name on it is the one account's
    assert len(signin.accounts(s, 'portal.example')) == 1 and signin.reveal(s, 'portal.example') == 'changed-5!'
