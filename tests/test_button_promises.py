"""A button's words are a promise: the action-row audit (2026-09-30) found three chip words (Stop and save, Mark done, Run it again)
that carried no sentence on hover at all."""
from taskuary import concierge


def test_every_state_changing_chip_word_says_what_it_does():
    for verb in ('stop_agent', 'close', 'rerun', 'continue', 'defer', 'mine', 'regular_agent', 'not_ours'):
        assert concierge.CHIP_HINTS.get(verb), f'the {verb!r} chip has no sentence on hover'

