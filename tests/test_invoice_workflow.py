import json

import pytest

from taskuary.store import MemoryStore
from taskuary import invoice_workflow, verdicts, zoho


@pytest.fixture
def store():
    st = MemoryStore()
    card = st.get_connector_by_type('zoho_invoice')
    st.save_connector({'ConnectorId': card['ConnectorId'], 'Active': True, 'Scope': 'write',
                       'ConfigJson': json.dumps({'client_id': 'id', 'client_secret': 'secret',
                                                 'organization_id': 'org'}), 'Secret': 'refresh'}, 'test')
    return st


def source(store):
    card = store.get_connector_by_type('zoho_invoice')
    sid = store.save_source({'Channel': 'report', 'Address': 'Monthly invoices', 'ConnectorId': card['ConnectorId'],
        'Active': True, 'ConfigJson': json.dumps({'type': 'zoho_monthly_invoices', 'title': 'Monthly invoices',
            'connector_id': card['ConnectorId'], 'customers': [
                {'customer_id': 'cust-1', 'customer_name': 'Acme', 'recipient': 'ap@acme.test', 'currency': 'USD'}]})}, 'test')
    return store.get_source(sid)


def test_open_batch_is_idempotent_and_prefills_prior_total(store, monkeypatch):
    monkeypatch.setattr(zoho, 'latest_invoice', lambda *_: {'invoice_id': 'old-1', 'total': 125.5})
    src = source(store)
    one = invoice_workflow.open_batch(store, src, '2026-09')
    two = invoice_workflow.open_batch(store, src, '2026-09')
    assert one['BatchId'] == two['BatchId']
    assert len(store.list_invoice_batches(src['SourceId'])) == 1
    assert len(two['items']) == 1
    assert two['items'][0]['Amount'] == 125.5
    assert two['items'][0]['TemplateInvoiceId'] == 'old-1'
    assert two['items'][0]['Reference'] == f"TASKUARY-{src['SourceId']}-2026-09-cust-1"


def test_prepare_creates_a_durable_review_without_sending(store, monkeypatch):
    monkeypatch.setattr(zoho, 'latest_invoice', lambda *_: {'invoice_id': 'old-1', 'total': 125.5})
    monkeypatch.setattr(zoho, 'create_draft_from', lambda *_: {'invoice_id': 'new-1', 'invoice_number': 'INV-900'})
    monkeypatch.setattr(zoho, 'email_content', lambda *_: {'to': ['ap@acme.test'], 'subject': 'September invoice', 'body': 'Please see the invoice.'})
    batch = invoice_workflow.open_batch(store, source(store), '2026-09')
    out = invoice_workflow.prepare(store, batch['BatchId'])
    item = out['batch']['items'][0]
    assert out['created'] == 1
    assert item['Status'] == 'review_ready'
    rv = store.get_review(item['ReviewId'])
    assert rv['Status'] == 'pending'
    assert json.loads(rv['Deliver'])['invoice_id'] == 'new-1'
    assert store.get_message(rv['MessageId'])['Status'] == 'draft'


def test_approval_is_the_only_send_and_completes_batch(store, monkeypatch):
    monkeypatch.setattr(zoho, 'latest_invoice', lambda *_: {'invoice_id': 'old-1', 'total': 125.5})
    monkeypatch.setattr(zoho, 'create_draft_from', lambda *_: {'invoice_id': 'new-1', 'invoice_number': 'INV-900'})
    monkeypatch.setattr(zoho, 'email_content', lambda *_: {'to': ['ap@acme.test'], 'subject': 'September invoice', 'body': 'Draft body'})
    sent = []
    monkeypatch.setattr(zoho, 'send_invoice', lambda cfg, iid, to, subject, body: sent.append((iid, to, subject, body)) or {'channel': 'zoho_invoice', 'to': [to], 'invoice_id': iid})
    batch = invoice_workflow.open_batch(store, source(store), '2026-09')
    item = invoice_workflow.prepare(store, batch['BatchId'])['batch']['items'][0]
    rv = store.get_review(item['ReviewId'])
    out = verdicts.decide(store, rv, 'approve', 'Edited final body', actor='owner')
    assert out['ok'] is True
    assert sent[0][0] == 'new-1'
    assert sent[0][3] == 'Edited final body'
    assert store.invoice_item(item['ItemId'])['Status'] == 'sent'
    assert store.invoice_batch(batch['BatchId'])['Status'] == 'done'


def test_failed_send_stays_pending_and_keeps_item_retryable(store, monkeypatch):
    monkeypatch.setattr(zoho, 'latest_invoice', lambda *_: {'invoice_id': 'old-1', 'total': 125.5})
    monkeypatch.setattr(zoho, 'create_draft_from', lambda *_: {'invoice_id': 'new-1', 'invoice_number': 'INV-900'})
    monkeypatch.setattr(zoho, 'email_content', lambda *_: {'to': ['ap@acme.test'], 'subject': 'September invoice', 'body': 'Draft body'})
    monkeypatch.setattr(zoho, 'send_invoice', lambda *_: (_ for _ in ()).throw(zoho.ZohoError('mail refused')))
    batch = invoice_workflow.open_batch(store, source(store), '2026-09')
    item = invoice_workflow.prepare(store, batch['BatchId'])['batch']['items'][0]
    rv = store.get_review(item['ReviewId'])
    out = verdicts.decide(store, rv, 'approve', actor='owner')
    assert out['ok'] is False
    assert store.get_review(rv['ReviewId'])['Status'] == 'pending'
    assert store.invoice_item(item['ItemId'])['Status'] == 'review_ready'
    assert 'mail refused' in store.invoice_item(item['ItemId'])['Error']


def test_changed_total_on_multiline_template_is_refused(monkeypatch):
    monkeypatch.setattr(zoho, 'by_reference', lambda *_: None)
    monkeypatch.setattr(zoho, 'invoice', lambda *_: {'customer_id': 'c', 'total': 100, 'line_items': [
        {'item_id': 'one', 'quantity': 1, 'rate': 60}, {'item_id': 'two', 'quantity': 1, 'rate': 40}]})
    with pytest.raises(zoho.ZohoError, match='multiple line items'):
        zoho.create_draft_from({}, 'old', 110, 'ref', '2026-09')


def test_last_month_email_keeps_wording_but_advances_period_and_invoice_number():
    previous = {'Period': '2026-08', 'InvoiceNumber': 'INV-800'}
    text = 'August 2026 services — invoice INV-800 (2026-08). Thank you.'
    assert invoice_workflow._roll_email(text, previous, 'INV-900', '2026-09') == \
        'September 2026 services — invoice INV-900 (2026-09). Thank you.'


def test_an_agents_call_and_a_cards_press_open_the_real_batch_and_answer_what_is_in_it(store, monkeypatch):
    """The replay, 2026-12-09: asked what the connection shows, the agent's run_system answered one fixed sentence about a preview; the card
    it raised for the month's batch, pressed, ran that same sentence and read Done with nothing opened. Both run the registry's executor."""
    from taskuary import reports
    monkeypatch.setattr(zoho, 'latest_invoice', lambda *_: {'invoice_id': 'old-1', 'total': 125.5})
    monkeypatch.setattr(zoho, 'create_draft_from', lambda *_: pytest.fail('opening a batch made a draft in Zoho'))
    src, cid = source(store), store.get_connector_by_type('zoho_invoice')['ConnectorId']
    call = lambda: reports.pair(reports.ran('zoho_monthly_invoices', reports.resolve_cfg(store, {'type': 'zoho_monthly_invoices', 'connector_id': cid})))
    head, body = call()
    batch = store.invoice_batch_for(src['SourceId'], invoice_workflow.period_now())
    assert batch and 'opened now' in head and 'Preview' not in head + body
    row = json.loads(body)
    assert (row['customer'], row['amount'], row['status'], row['recipient']) == ('Acme', 125.5, 'ready', 'ap@acme.test')
    assert not row['invoice_number'] and 'No draft is made in Zoho' in head
    again, _ = call()                                    # ...his press after it: the same batch, said as the one already open
    assert 'open since' in again and len(store.list_invoice_batches(src['SourceId'])) == 1


def test_a_connection_with_no_saved_workflow_says_so(store):
    from taskuary import reports
    cid = store.get_connector_by_type('zoho_invoice')['ConnectorId']
    with pytest.raises(Exception, match='no monthly invoice workflow is saved'):
        reports.ran('zoho_monthly_invoices', reports.resolve_cfg(store, {'type': 'zoho_monthly_invoices', 'connector_id': cid}))


def test_what_the_card_holds_is_read_by_an_agent_and_listed_with_the_card(store, monkeypatch):
    """The replay, 2026-12-09: asked what Zoho shows right now, the agent found the monthly batch alone on the card - its invoices and
    customers were reads in the rulebook and no tool - and handed the owner a browser sign-in to read them by hand. Both are its tools,
    listed on the card's line, read with its own sign-in, and filtered only by what the call gives."""
    from taskuary import docsync, reports
    cid, asked = store.get_connector_by_type('zoho_invoice')['ConnectorId'], []
    def call(cfg, method, path, **kw):
        asked.append((method, path, kw.get('params')))
        return {'invoices': [{'invoice_id': 'i1', 'invoice_number': 'INV-7', 'customer_name': 'Northwind Bakery', 'status': 'overdue', 'total': 90, 'balance': 90}],
                'contacts': [{'contact_id': 'c1', 'contact_name': 'Northwind Bakery', 'outstanding_receivable_amount': 90}]}
    monkeypatch.setattr(zoho, '_call', call)
    run = lambda t, **a: reports.pair(reports.ran(t, reports.resolve_cfg(store, {'type': t, 'connector_id': cid, **a})))
    head, body = run('zoho_invoices', status='overdue', customer_id='')
    assert head == '1 invoice' and json.loads(body)['invoice_number'] == 'INV-7', (head, body)
    assert asked[-1][0] == 'GET' and asked[-1][2]['status'] == 'overdue' and 'customer_id' not in asked[-1][2], asked
    head, body = run('zoho_customers')
    assert head == '1 customer' and json.loads(body)['outstanding'] == 90, (head, body)
    store.save_connector({'ConnectorId': cid, 'Roles': 'report,tool'}, 'test')
    assert {'zoho_invoices', 'zoho_customers', 'zoho_monthly_invoices'} <= set(docsync._kinds(store.get_connector(cid)))


def test_every_read_the_rulebook_names_for_a_card_is_a_tool_that_runs():
    "A type scopes calls a read of a card's is an executor an agent can call - a read named in the rulebook and run by nothing is a tool missing."
    from taskuary import reports, scopes
    assert [t for t, k in scopes.ACTIONS.items() if k == 'read' and '_' in t and t not in reports.REGISTRY] == []


def test_a_refresh_that_gives_no_token_is_zohos_no_in_its_words(monkeypatch):
    "The replay, 2026-12-09: a 200 refresh with no token was a KeyError, read as the agent's call lacking `access_token`."
    class R:
        status_code = 200
        def json(self): return {'error': 'invalid_code'}
    monkeypatch.setattr(zoho.requests, 'post', lambda *a, **k: R())
    with pytest.raises(zoho.ZohoError, match='invalid_code'): zoho.token({'client_id': 'id', 'client_secret': 's', 'refresh_token': 'r', '_cid': 'nb-1'})


def test_a_customers_address_is_read_from_its_primary_person_too(monkeypatch):
    "The replay, 2026-12-09: the list holds a customer's address on its person, and every customer read back with a blank email."
    rows = [{'contact_id': '7', 'contact_name': 'Northwind', 'contact_persons': [{'email': 'x@vendor.example'}, {'email': 'ap@northwind.example', 'is_primary_contact': True}]}]
    monkeypatch.setattr(zoho, '_call', lambda *a, **k: {'contacts': rows})
    assert json.loads(zoho.run_customers({})[1])['email'] == 'ap@northwind.example'
