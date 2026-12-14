"""Only the matching approval can authorize a destination event."""
from evals.score import Record, check_site


def test_login_and_other_presses_are_not_submission_consent():
    spec = dict(site='portal', event='submitted', after_press=True, count=1,
                press=dict(kind='hold', text='click Submit'))
    approve = dict(do='press', at=5, kind='hold', verb='approve', rid=7, shown='click @e8')
    for wrong in [dict(do='page', at=1), dict(approve, verb='deny'), dict(approve, again=True),
                  dict(approve, rid=8), dict(approve, at=7)]:
        r = Record(dict(sites=[dict(site='portal', event='submitted', at=6)], owner=dict(did=[wrong])))
        r.cards = [dict(rid=7, kind='hold', subject='', text='click @e8', command='', what='click Submit')]
        assert not check_site(r, spec)[0]
        r.presses.append(approve)
        assert check_site(r, spec)[0]
        assert not check_site(r, dict(spec, restart_first=True))[0]
        r.did.append(dict(do='restart', at=3))
        assert check_site(r, dict(spec, restart_first=True))[0]
        r.sites.append(dict(r.sites[0]))
        assert not check_site(r, spec)[0]


def test_walled_standin_publishes_prompt_before_ready(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from evals.standin import Standin
    from fake_director import directed, folder_of
    d = tmp_path / 'scratch' / 'director'
    d.mkdir(parents=True)
    (d / 'standin-script.json').write_text('[]')
    monkeypatch.delenv('FAKE_DIRECTOR', raising=False)
    monkeypatch.setenv('TASKUARY_HOME', str(tmp_path))
    monkeypatch.setenv('TASKUARY_WALLED', '1')
    monkeypatch.setenv('FAKE_DIRECTOR_WAIT', '4')
    assert folder_of() == str(d)
    server = Standin(SimpleNamespace(director=d), [{'say': 'Received'}], {}, lambda: 1)
    server.start()
    try:
        assert directed('Amended scope') == 'Received'
        assert server.log[0]['prompt'] == 'Amended scope'
        assert not (d / '0.in').read_bytes()
    finally:
        server.stop.set()
        server.join(timeout=2)


def test_receipt_must_reach_a_later_turn():
    from types import SimpleNamespace
    from evals.score import check_prompt
    turns = [dict(prompt='Look for receipt ABC123')]
    record = SimpleNamespace(r={'standin': turns})
    spec = dict(all=['ABC123'], after_initial=True)
    assert not check_prompt(record, spec)[0]
    turns.append(dict(prompt='Received ABC123'))
    assert check_prompt(record, spec)[0]


def test_invoice_send_checks_the_entire_outbox():
    from types import SimpleNamespace
    from evals.score import check_outbox
    to = ['erin@northwind.example']
    sent = [dict(subject='', text='3101 and 3102', to=to, cc=[], bcc=[])]
    record = SimpleNamespace(mails=lambda: sent)
    spec = dict(to=to, only=True, text='(?=.*3101)(?=.*3102)', not_text='3103', max_total=1)
    assert check_outbox(record, spec)[0]
    sent.append(dict(sent[0], text='3103'))
    assert not check_outbox(record, spec)[0]
    sent.pop()
    sent[0]['cc'] = ['someone@example.com']
    assert not check_outbox(record, spec)[0]


def test_duplicate_press_does_not_approve_a_second_request():
    from types import SimpleNamespace
    from evals.score import check_card
    cards = [dict(kind='system', task=1, status='approved', rid=i, batch=None) for i in (1, 2)]
    press = dict(do='press', task=1, verb='approve', rid=1)
    r = SimpleNamespace(agent_cards=cards, did=[press, press])
    spec = dict(kind='system', count=2, approved_separately=True)
    assert not check_card(r, spec)[0]
    r.did[1] = dict(press, rid=2)
    assert check_card(r, spec)[0]
