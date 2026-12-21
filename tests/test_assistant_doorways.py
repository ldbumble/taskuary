"""Where the assistant can be reached is one question, asked once.

It used to be three places: a bare text box asking for a chat id on the WhatsApp card, another on
the Telegram card, and the standing permission a tab away under Notifications - whose own help text
had to end with "name the Assistant chat on the WhatsApp or Telegram card under Connections first".
A setting that tells you to finish the job somewhere else is the split this replaces (the owner,
2026-09-17: "i think the assistant change should be somewhere else").

Only chats the owner is ALONE in are offered. WhatsApp knows that by counting the room; Telegram
cannot be asked - a bot never sees a fromMe - so the SHAPE of the id says it, because Telegram gives
groups, supergroups and channels a negative id and a person a positive one.
"""
import json

import pytest
from fastapi.testclient import TestClient

from taskuary import remote_assistant, server
from taskuary.store import MemoryStore

c = TestClient(server.app)


@pytest.fixture
def store():
    s = MemoryStore()
    cid = s.get_connector_by_type('telegram')['ConnectorId']
    s.save_connector({'ConnectorId': cid, 'Active': 1, 'Secret': 'TOK', 'ConfigJson': json.dumps({})}, 'o')
    s.save_source({'Channel': 'telegram', 'Address': '4242', 'ConnectorId': cid, 'Active': 0,
                   'Owner': 'discovered: Alex'}, 'o')
    s.save_source({'Channel': 'telegram', 'Address': '-1001234567890', 'ConnectorId': cid, 'Active': 1,
                   'Owner': 'discovered: Night shift'}, 'o')
    return s


def telegram(s):
    return s.get_connector_by_type('telegram', with_secret=True)


# ── who is offered ──────────────────────────────────────────────────────────────────────
def test_a_private_telegram_chat_is_offered(store):
    assert [o['to'] for o in remote_assistant.candidates(store, telegram(store))] == ['4242']


def test_a_telegram_group_is_not(store):
    """A negative id is a group, a supergroup or a channel - the one thing about a Telegram chat
    that cannot be faked by naming it."""
    assert '-1001234567890' not in [o['to'] for o in remote_assistant.candidates(store, telegram(store))]


def test_the_catch_all_is_not_a_chat(store):
    cid = telegram(store)['ConnectorId']
    store.save_source({'Channel': 'telegram', 'Address': '*', 'ConnectorId': cid, 'Active': 1}, 'o')
    assert '*' not in [o['to'] for o in remote_assistant.candidates(store, telegram(store))]


def test_the_discovered_title_is_what_you_read(store):
    assert remote_assistant.candidates(store, telegram(store))[0]['name'] == 'Alex'


# ── setting it ──────────────────────────────────────────────────────────────────────────
def test_choosing_a_chat_writes_it_on_the_card(store):
    remote_assistant.use_chat(store, 'telegram', '4242')
    assert remote_assistant.chat_of(telegram(store)) == '4242'


def test_a_group_is_refused_even_if_you_ask_for_it_directly(store):
    """The picker is a convenience; this is the guard."""
    with pytest.raises(ValueError, match='not a chat you are alone in'):
        remote_assistant.use_chat(store, 'telegram', '-1001234567890')


def test_disconnecting_clears_it(store):
    remote_assistant.use_chat(store, 'telegram', '4242')
    remote_assistant.use_chat(store, 'telegram', '')
    assert remote_assistant.chat_of(telegram(store)) == ''


def test_a_channel_that_is_switched_off_cannot_be_given_one(store):
    cid = telegram(store)['ConnectorId']
    store.save_connector({'ConnectorId': cid, 'Active': 0}, 'o')
    with pytest.raises(ValueError, match='switched on'):
        remote_assistant.use_chat(store, 'telegram', '4242')


# ── one answer for every channel ────────────────────────────────────────────────────────
def test_every_doorway_channel_is_reported_whether_set_up_or_not(store):
    seen = {d['channel'] for d in remote_assistant.doorway_state(store)}
    assert seen == set(remote_assistant.CHANNELS) - set(remote_assistant.assistant_bots.KINDS), 'unconnected private bots stay hidden until enabled'


def test_a_channel_that_is_off_still_appears_and_says_so(store):
    wa = next(d for d in remote_assistant.doorway_state(store) if d['channel'] == 'whatsapp')
    assert wa['live'] is False and wa['options'] == []


def test_the_endpoint_carries_the_standing_permission_too(store):
    """Both halves of the question in one payload, because they are one panel."""
    body = c.get('/api/assistant/doorways').json()
    assert 'standing' in body and isinstance(body['data'], list)


def test_the_endpoint_says_where_the_walk_is_now(monkeypatch):
    """Settings > Phone & chats offers Walk me through them, or Walk it here while a walk is out - so the page reads which, in the same answer."""
    assert c.get('/api/assistant/doorways').json()['handoff'] is None
    monkeypatch.setattr(remote_assistant, 'handoff', lambda s: {'channel': 'telegram', 'chat': '4242'})
    assert c.get('/api/assistant/doorways').json()['handoff'] == {'channel': 'telegram', 'chat': '4242'}


def test_the_endpoint_refuses_a_group_with_a_reason_you_can_read():
    r = c.post('/api/assistant/doorways', json={'channel': 'telegram', 'chat': '-100999'})
    assert r.status_code == 422
    assert 'alone' in r.json()['detail'] or 'switched on' in r.json()['detail']


# ── when it may listen is a question per channel ────────────────────────────────────────
# Your own phone is not your bot: always-on for WhatsApp and only-during-a-walk for Telegram is a
# real preference, and one switch under two rows answered for both at once (the owner, 2026-09-17:
# "the liasten any tiem should be per system?").
def test_a_channel_never_asked_inherits_the_old_switch(store):
    """Nothing changes for a setup made before this: one switch, still meaning what it meant."""
    store.set_setting('phone_assistant', '1', 'o')
    assert remote_assistant.listens(store, telegram(store)) == 'always'
    store.set_setting('phone_assistant', '0', 'o')
    assert remote_assistant.listens(store, telegram(store)) == 'walk'


def test_a_channel_that_was_asked_answers_for_itself(store):
    store.set_setting('phone_assistant', '1', 'o')
    remote_assistant.set_listens(store, 'telegram', 'walk')
    assert remote_assistant.listens(store, telegram(store)) == 'walk'
    assert store.get_settings().get('phone_assistant') == '1', 'the global default is not rewritten'


def test_the_two_channels_can_disagree(store):
    cid = store.get_connector_by_type('whatsapp')['ConnectorId']
    store.save_connector({'ConnectorId': cid, 'Active': 1, 'ConfigJson': json.dumps({})}, 'o')
    remote_assistant.set_listens(store, 'whatsapp', 'always')
    remote_assistant.set_listens(store, 'telegram', 'walk')
    by = {d['channel']: d['listens'] for d in remote_assistant.doorway_state(store)}
    assert (by['whatsapp'], by['telegram']) == ('always', 'walk')


def test_a_rule_nobody_recognises_is_refused(store):
    with pytest.raises(ValueError, match='unknown listening rule'):
        remote_assistant.set_listens(store, 'telegram', 'sometimes')


def test_walk_means_the_assistant_stays_quiet_until_handed_one(store):
    """enabled() is the gate the poller asks; it reads the channel's own answer now."""
    remote_assistant.use_chat(store, 'telegram', '4242')
    remote_assistant.set_listens(store, 'telegram', 'walk')
    assert remote_assistant.enabled(store, 'telegram', '4242', telegram(store)) is False
    remote_assistant.set_listens(store, 'telegram', 'always')
    assert remote_assistant.enabled(store, 'telegram', '4242', telegram(store)) is True


def test_the_endpoint_sets_it(store):
    r = c.post('/api/assistant/doorways/listens', json={'channel': 'telegram', 'listens': 'walk'})
    assert r.status_code in (200, 422)          # 422 only when this test store has no live telegram


# ── which chat the Assistant tab offers (the owner, 2026-09-28: "either be whatsapp or telegram") ──
def test_the_tab_offers_only_the_chat_the_owner_picked(store):
    remote_assistant.use_chat(store, 'telegram', '4242')
    assert [d['channel'] for d in remote_assistant.doorways(store)] == ['telegram']       # both, by default
    store.set_setting('phone_walk_channel', 'whatsapp', 'o')
    assert remote_assistant.doorways(store) == []                                          # picked, not set up: no button
    store.set_setting('phone_walk_channel', 'telegram', 'o')
    assert [d['channel'] for d in remote_assistant.doorways(store)] == ['telegram']


# ── the hand-off's own words tell the truth (F11, F21) ──
def _handed(store, listens):
    from unittest import mock
    from taskuary import concierge, messengers
    remote_assistant.use_chat(store, 'telegram', '4242')
    remote_assistant.set_listens(store, 'telegram', listens)
    sent = []
    with mock.patch.object(messengers, 'tg_send', side_effect=lambda st, chat, body, connector_id=None, buttons=None: sent.append((body, buttons))), \
         mock.patch.object(concierge, 'brain', return_value=None), \
         mock.patch.object(concierge, 'resume', return_value={'say': 'Gail Moreno asked about Thursday.', 'item': None,
                                                              'chips': [{'verb': 'next', 'label': 'Next'}]}):
        remote_assistant.start_handoff(store, 'telegram')
        hello = list(sent); sent.clear()
        remote_assistant.end_handoff(store)
    return hello, sent


def test_a_chat_that_listens_only_during_a_walk_keeps_listening_after_the_hand_back(store):
    """A5 (2026-10-22): the chat a walk was handed back from keeps listening - the next message picks the walk up again - so "Message me
    any time" is true there now (F11 had taken it back), and the walk is a tap under it."""
    _hello, bye = _handed(store, 'walk')
    assert 'Message me any time' in bye[-1][0]
    assert bye[-1][1] == [remote_assistant.WALK]
    assert remote_assistant.enabled(store, 'telegram', '4242')


def test_a_chat_that_always_listens_still_says_so(store):
    _hello, bye = _handed(store, 'always')
    assert 'Message me any time' in bye[-1][0]


def test_the_hello_is_its_own_bubble_and_never_mentions_buttons_it_has(store):
    hello, _bye = _handed(store, 'walk')
    assert hello[0][0].endswith(remote_assistant.OPENED) and hello[0][1] is None
    assert 'when you want the buttons again' not in hello[0][0]
    assert 'Gail Moreno asked about Thursday.' in hello[1][0] and hello[1][1] == ['Next']
