"""A PRESS THAT DID NOT GO HOLDS ITS AGENT NOWHERE (the owner, 2026-12-27: "failed cards used to always trigger the agent. What happened?"): the call at the
card was answered with the failure, and the card, still standing with its error, held every call the agent made after it - for good."""
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent / 'contract'))
from test_a_second_call_waits_at_its_own_call_contract import PAULA, RAY, Call, World, until
from taskuary import card


def test_after_a_send_that_failed_the_agents_next_calls_run():
    with World(fail=True) as w:
        a = w.letter(PAULA); ra = a.card(); w.press(ra)
        assert 'the account is closed' in a.answer()
        assert w.s.get_review(ra)['Status'] == 'pending', 'its Send stays on the card, his to press again'
        assert 'The launch moved' in Call(w, lambda: w.tool('my_task')).answer()
        b = w.letter(RAY)
        assert until(lambda: len(w.rows()) == 2), 'the next card is raised, not lost behind the failed one'
        assert b.waits(); w.press(ra, 'reject')
        rb = next(r['ReviewId'] for r in w.rows('pending')); assert card.of_review(w.s, w.s.get_review(rb))['state'] == 'pending'
        w.press(rb, 'reject'); b.answer()
