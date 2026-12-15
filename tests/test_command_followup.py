import threading
from unittest import mock

from taskuary import agenttools, card, events, presswait, serve, shellgate
from test_held_steps_one_card import _long_card, _over, _press, _until


def test_owner_question_releases_conversation_and_preserves_completion(tmp_path):
    store, tid, review, flag = _long_card(tmp_path)
    rid = review['ReviewId']
    answers, completed = [], []
    waiter = threading.Thread(target=lambda: answers.append(agenttools.wait_for(store, tid, [rid])), daemon=True)
    try:
        with mock.patch.object(shellgate, '_tell', lambda s, t, text, **kw: completed.append(text)):
            waiter.start()
            _until(lambda: presswait.holding(rid, (store, tid)), 5)
            _, result = _press(store, review)
            run = result['run']
            assert not answers and serve.state(run)['running']
            events.said(store, tid, [{'id': 9, 'text': 'How far along is the upload?'}])
            waiter.join(6)
            assert answers and 'How far along' in answers[0] and 'still running' in answers[0]
            assert serve.state(run)['running'] and not completed
            row = store.get_review(rid)
            snapshot = {'row': row, 'run': card.run_of(row)}
            _over(run, flag)
            _until(lambda: serve._meta(run).get('told'), 5)
            assert snapshot['run']['running']
            assert card.shown(snapshot)['run']['phase'] == 'finished'
            assert len(completed) == 1 and 'upload: done' in completed[0]
    finally:
        if not flag.exists():
            flag.write_text('0')
        waiter.join(5)
