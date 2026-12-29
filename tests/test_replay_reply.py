"""Synthetic approval races at the mail provider and agent handoff boundaries."""
from contextlib import closing
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from taskuary import card, events, general, ingest, operations, outbound, server, verdicts, waitroom, workerstate
from taskuary.store import MemoryStore


RECIPIENT = 'erin@northwind.example'
DRAFT = 'I can send the August export on Thursday.'
FOLLOW_UP = 'Please include September and split both exports by region.'
RECEIPT = {'channel': 'email', 'to': [RECIPIENT], 'cc': []}


def mail(store, tid, key, body):
    return store.add_message({
        'TaskId': tid, 'ExternalId': f'graph:{key}', 'ConversationId': 'export-thread',
        'Channel': 'email', 'Direction': 'in', 'Status': 'routed',
        'SourceName': 'alex@northwind.example', 'FromEmail': RECIPIENT,
        'FromName': 'Erin Blake', 'Subject': 'Monthly exports', 'BodyText': body,
    })


@pytest.fixture
def scenario(monkeypatch):
    monkeypatch.setattr(outbound, 'send_block', lambda *_: '')
    with closing(MemoryStore()) as store:
        store.set_setting('owner_email', 'alex@northwind.example', 'owner')
        tid = store.create_task({
            'Title': 'Send the monthly exports', 'Kind': 'general', 'Status': 'open', 'Source': 'email',
        }, 'router')
        first = mail(store, tid, 'august', 'Can you send the August export?')
        yield store, tid, first


def draft(store, tid, first):
    rid = store.add_review({
        'TaskId': tid, 'MessageId': first, 'Kind': 'draft_reply', 'Status': 'pending',
        'Deliver': json.dumps({'kind': 'reply', 'to': [RECIPIENT], 'cc': []}),
    })
    store.update_review_draft(rid, DRAFT, None, by='agent:claude')
    return rid


def test_approval_read_before_target_change_cannot_send_to_new_target(scenario, monkeypatch):
    store, tid, first = scenario
    rid = draft(store, tid, first)
    shown = store.get_review(rid)
    later = mail(store, tid, 'september', FOLLOW_UP)
    store.set_review_answers(rid, later)
    provider = Mock(return_value=RECEIPT)
    monkeypatch.setattr(outbound, 'reply_to_message', provider)
    monkeypatch.setattr(verdicts, 'told', Mock())

    result = verdicts.decide(store, shown, 'approve')

    provider.assert_not_called()
    assert not result['ok']
    current = store.get_review(rid)
    assert (current['Status'], current['AnswersMid'], current['DraftText']) == ('pending', later, DRAFT)
    assert not current['DeliveryState']
    assert store.sent_reply(message_id=first) is None
    assert store.sent_reply(message_id=later) is None

    assert verdicts.decide(store, current, 'approve')['delivery'] == 'sent'
    provider.assert_called_once()
    assert provider.call_args.args[1]['MessageId'] == later
    assert provider.call_args.args[2] == DRAFT


def test_confirmed_approval_is_stale_if_only_its_reply_target_changed(scenario, monkeypatch):
    store, tid, first = scenario
    later = mail(store, tid, 'september', FOLLOW_UP)
    rid = draft(store, tid, first)
    old = operations.propose(store, 'review.approve', rid)
    store.set_review_answers(rid, later)
    provider = Mock(return_value=RECEIPT)
    monkeypatch.setattr(outbound, 'reply_to_message', provider)
    monkeypatch.setattr(verdicts, 'told', Mock())

    def approve():
        return verdicts.decide(store, store.get_review(rid), 'approve')

    result = operations.execute(store, old['id'], old['version'], approve)
    provider.assert_not_called()
    assert result['status'] == 'stale' and result['draft_changed']

    current = operations.propose(store, 'review.approve', rid)
    assert operations.execute(store, current['id'], current['version'], approve)['status'] == 'done'
    provider.assert_called_once()
    assert provider.call_args.args[1]['MessageId'] == later


def test_desk_press_refuses_a_target_changed_since_the_card_was_drawn(scenario, monkeypatch):
    store, tid, first = scenario
    rid = draft(store, tid, first)
    later = mail(store, tid, 'september', FOLLOW_UP)
    store.set_review_answers(rid, later)
    provider = Mock(return_value=RECEIPT)
    monkeypatch.setattr(outbound, 'reply_to_message', provider)
    monkeypatch.setattr(verdicts, 'told', Mock())

    def press(target):
        return server.press_review(store, rid, server.DecideBody(
            verb='approve', final_text=DRAFT, shown={'to': [RECIPIENT], 'answers': target},
        ))

    result = press(first)
    provider.assert_not_called()
    assert not result['ok'] and result['changed']
    assert press(later)['delivery'] == 'sent'
    provider.assert_called_once()
    assert provider.call_args.args[1]['MessageId'] == later


def test_desk_press_cannot_pick_up_a_retarget_during_freshness_repin(scenario, monkeypatch):
    store, tid, first = scenario
    rid = draft(store, tid, first)
    later = mail(store, tid, 'september', FOLLOW_UP)
    pin = store.pin_review_context

    def pin_then_retarget(*args):
        pin(*args)
        store.set_review_answers(rid, later)

    monkeypatch.setattr(store, 'pin_review_context', pin_then_retarget)
    provider = Mock(return_value=RECEIPT)
    monkeypatch.setattr(outbound, 'reply_to_message', provider)
    monkeypatch.setattr(verdicts, 'told', Mock())
    result = server.press_review(store, rid, server.DecideBody(
        verb='approve', final_text=DRAFT, shown={'to': [RECIPIENT], 'answers': first},
    ))

    provider.assert_not_called()
    assert not result['ok']
    assert store.get_review(rid)['AnswersMid'] == later


def test_new_mail_reaches_agent_after_unknown_delivery_without_a_second_send(scenario, monkeypatch):
    store, tid, first = scenario
    store.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'The August reply is ready.')
    events.commit(store, tid, events.top(store, tid))
    rid = draft(store, tid, first)
    shown = store.get_review(rid)
    store.hold_review_edit(rid, {'text': DRAFT})            # ...his hand on it: her mail waits for his press
    later = mail(store, tid, 'september', FOLLOW_UP)
    agent = SimpleNamespace(sid='fixture-agent', acp=True, mode='auto', taking=set(), prompt=Mock(side_effect=lambda *a, done, **k: (done(True), True)[1]))
    monkeypatch.setattr(workerstate, '_live', lambda *_: agent)
    monkeypatch.setattr(waitroom, 'state', lambda *_: ('parked', agent))
    assert ingest.thread_moved(store, tid, {'channel': 'email'}, later, None, 'router')
    assert not store.waiting_notes(tid)
    agent.prompt.assert_not_called()

    overlaps = []

    def lose_receipt(*args, **kwargs):
        overlaps.append(verdicts.decide(store, shown, 'approve', 'A different payload.'))
        raise TimeoutError('Synthetic provider lost its reply')

    provider = Mock(side_effect=lose_receipt)
    reconcile = Mock(return_value={'state': 'unknown'})
    monkeypatch.setattr(outbound, 'reply_to_message', provider)
    monkeypatch.setattr(outbound, 'reconcile_sent', reconcile)
    result = verdicts.decide(store, shown, 'approve', DRAFT)

    assert result['delivery'] == 'unknown'
    [overlap] = overlaps
    assert not overlap['ok'] and overlap['delivery'] == 'sending'
    provider.assert_called_once()
    assert provider.call_args.args[1]['MessageId'] == first
    assert provider.call_args.args[2] == DRAFT
    assert provider.call_args.kwargs['to'] == [RECIPIENT]

    unknown = store.get_review(rid)
    snapshot = json.loads(unknown['DeliveryEnvelope'])
    assert (snapshot['message']['MessageId'], snapshot['body']) == (first, DRAFT)
    store.set_review_answers(rid, later)
    assert store.get_review(rid)['AnswersMid'] == unknown['AnswersMid']
    agent.prompt.assert_called_once()
    prompt = agent.prompt.call_args.args[0]
    assert prompt.count(FOLLOW_UP) == 1
    assert card.view(store, unknown)['words'] in prompt
    assert not any(e.get('mid') == later for e in events.pending(store, tid))

    retry = verdicts.decide(store, store.get_review(rid), 'approve', 'A different payload.')
    assert not retry['ok'] and retry['delivery'] == 'unknown'
    provider.assert_called_once()
    assert [c.args[1]['MessageId'] for c in reconcile.call_args_list] == [first, first]
    assert [c.args[2] for c in reconcile.call_args_list] == [DRAFT, DRAFT]
    assert sum(c.args[0].count(FOLLOW_UP) for c in agent.prompt.call_args_list) == 1
    assert store.get_review(rid)['DeliveryState'] == 'unknown'
    assert store.sent_reply(message_id=first) is None
    assert store.sent_reply(message_id=later) is None
    assert store.get_task(tid)['Status'] == 'open'


def test_bulk_press_snapshot_changes_when_only_answer_target_moves(scenario):
    from taskuary import bulkcard
    store, tid, first = scenario
    rid = draft(store, tid, first)
    before = bulkcard.pressed(store.get_review(rid))
    later = mail(store, tid, 'september', FOLLOW_UP)
    store.set_review_answers(rid, later)
    assert bulkcard.pressed(store.get_review(rid)) != before


def test_correction_beyond_the_preview_reaches_learning_and_stale_evidence_is_ignored(scenario, monkeypatch):
    from taskuary import learning, memory
    store, tid, first = scenario
    prefix = 'Existing draft details. ' * 75
    rid = draft(store, tid, first)
    store._exec("UPDATE review SET DraftText=?, FinalText=?, Status='edited' WHERE ReviewId=?",
                (prefix + 'Deliver 42 units.', prefix + 'Deliver 24 units.', rid))
    jobs = []
    monkeypatch.setattr(learning, 'teach_soon', lambda *a, background=None, **kw: jobs.append((a, kw)))
    learning.from_card(store, rid)
    [(args, kw)] = jobs
    assert '42 units' in args[3] and '24 units' in args[3]
    store._exec("UPDATE review SET FinalText='Correction withdrawn' WHERE ReviewId=?", (rid,))
    learning.teach(*args, **kw, llm=lambda *a, **kw: '{"line":"Prefers smaller batches","subject":"batch size","without":"The next batch would be oversized"}')
    assert not memory.rows(store, memory.INFERRED)


def test_three_different_edits_are_required_and_withdrawing_one_retires_the_preference(scenario):
    from taskuary import learning, memory
    store, tid, first = scenario
    line = 'Prefers brief replies on estimates'
    def teach(source):
        learning.teach(store, 'card_edited', source, 'Edited estimate',
                       llm=lambda *a, **kw: json.dumps(dict(line=line, subject='estimate length', without='Estimates would include unwanted detail')))
    for source in ['rv1', 'rv1', 'rv2']: teach(source)
    assert line not in memory.whole(store, 'triage')
    teach('rv3')
    assert line in memory.whole(store, 'triage')
    assert learning.untaught(store, 'rv3') == 1
    assert line not in memory.whole(store, 'triage')
    [row] = memory.rows(store, memory.INFERRED)
    memory.mark(store, row['key'], 'keep')
    teach('rv4')
    assert learning.untaught(store, 'rv4') == 1
    assert line in memory.whole(store, 'triage')
