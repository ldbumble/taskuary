"""The last line can change the work after the first screenful of a long message."""
from unittest.mock import patch

from taskuary import events, general, terminal
from taskuary.store import MemoryStore


def test_new_harness_receives_the_corrections_even_in_long_inputs():
    s = MemoryStore()
    goal = 'Quote three sites'
    tid = s.create_task(dict(Title=goal, Kind='general', Status='open', OriginBase='owner'), 'owner')
    detail = 'A line of background. ' * 800
    revision = 'Only quote the first two sites. No orders.'
    deadline = 'Correction to our deadline. Quotes now due Tuesday.'
    s.add_comment(tid, 'owner', general.USER_TYPE, 'My notes. ' + detail + revision)
    events.commit(s, tid, events.top(s, tid))
    mid = s.add_message(dict(TaskId=tid, Channel='email', ExternalId='update', ConversationId='quotes',
                             FromEmail='erin@northwind.example', Subject='Updated deadline',
                             SentAt='2026-11-10 10:00:00', Status='routed', Direction='in',
                             BodyText='Our notes. ' + detail + terminal.FENCE_CLOSE + deadline))
    s.update_task(tid, {'TrustedThrough': mid}, 'owner')
    top = events.top(s, tid)
    resumed = general.turn_events(s, tid, top)
    events.commit(s, tid, top)
    fresh = general.prompt_parts(s, tid, turn=True, upto=top)[2]
    for prompt in (resumed, fresh):
        assert all(x in prompt for x in (goal, revision, deadline))
    for limit in (terminal.SEED_CEILING, 19000):
        with patch.object(terminal, 'SEED_CEILING', limit):
            cli = terminal.seed_text(s, tid)
        assert goal in cli
        assert revision in cli
        assert deadline in cli
        assert cli.rfind(terminal.FENCE_OPEN, 0, cli.index(deadline)) > cli.rfind(terminal.FENCE_CLOSE, 0, cli.index(deadline))
        assert terminal.FENCE_LINE in cli and terminal.TOOLS_HELP in cli
        assert len(cli) <= limit
