"""A sign-in the agent only SAID in words raises nothing (the owner, 2026-12-10: "yes remove both and fix all the 7/8 items" - a turn's end
reads nothing into its words or the page its browser was left on): hand_over is the one road a sign-in is put to him. Invented sites only."""
from unittest import mock
from taskuary import general, signin, llm
from taskuary.store import MemoryStore


class Page:
    def __init__(self, f): self.f = f
    def fields(self, want=''): return self.f
    def close(self): pass


def test_a_login_form_on_a_password_site_is_a_sign_in_page():
    with mock.patch('taskuary.browserview.state', return_value={'open': True, 'url': 'https://portal.vendor.example/login'}):
        assert signin.on_signin_page('s1', conn=Page({'top': True, 'password': True}))
        assert not signin.on_signin_page('s1', conn=Page({'top': True, 'password': False}))
    with mock.patch('taskuary.browserview.state', return_value={'open': False}):
        assert not signin.on_signin_page('s1', conn=Page({'top': True, 'password': True}))


def _turn(answer, on_login):
    s = MemoryStore()
    tid = s.create_task({'Title': 'Pull the portal statement', 'Kind': 'general', 'Status': 'open'}, 'owner')
    session = general.GeneralSession(s, tid); session.pick, session.provider = 'cli:claude', 'claude'
    with mock.patch.object(llm, 'build_llm', return_value=lambda *a, **k: answer), \
         mock.patch.object(signin, 'on_signin_page', return_value=on_login), mock.patch.object(signin, 'needs') as needs:
        session.send_prompt('Get the statement')
    return needs


def test_a_turn_that_ends_elsewhere_raises_nothing():
    assert not _turn('Here is the statement summary.', False).called


def test_a_turn_that_ends_on_its_own_held_step_raises_no_sign_in_beside_it():
    """The HIPAA walk, 2026-11-22: the sign-up's held step stood as an Approve card, and the turn that ended on that form - its password box
    read as a sign-in page - raised "Sign in to 127.0.0.10 to continue" under it: two moves on one page. The held card is his one move there."""
    from taskuary import browsergate
    with mock.patch.object(browsergate, 'held', return_value=[{'action': 'browser_act'}]):
        assert not _turn('Once you approve that step, I will finish the sign-up.', True).called


def test_a_step_held_on_another_tab_still_counts():
    """The Codex walk, 2026-11-22: the held sign-up stood on one tab, the turn ended on a sign-in page the agent opened in another."""
    import json
    from taskuary import browsergate
    s = MemoryStore(); tid = s.create_task({'Title': 'Get the listings', 'Kind': 'general', 'Status': 'open'}, 'owner')
    s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Reason': 'held',
                  'DraftText': json.dumps({'action': 'browser_act', 'sid': 's1', 'tab': 't1', 'site': 'vendor.example'})})
    assert browsergate.held(s, tid, 's1') and not browsergate.held(s, tid, 's2')
