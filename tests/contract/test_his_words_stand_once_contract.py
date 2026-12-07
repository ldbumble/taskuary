"""THE AGENT'S WORDS STAND ONCE, AND NEVER NAME TASKUARY'S OWN FOLDERS - LOCKED (the owner, 2026-12-06: "all flaws fix like this and then lock").

A recorded walk, 2026-12-07, Claude CLI: its answer stood twice - "Files are in C:\\...\\scratch\\outputs\\TQ-0001:" as it streamed, and under it
"Files are in this task's files:" as it was filed. Two writers of its words, one of them cleaned: the copies differed, so the second was drawn.
There is one cleaner of what the agent says (conversation.clean) and it says a task's outputs folder as its files (say.paths); every writer -
the stream's steps, the answer filed, the compare between them - reads through it, so no road's copy can differ from another's.
Every road x every way its words name a place. Real code, no browser, no model. The people are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import pytest

from taskuary import chatlog, conversation, general, say, turnend
from taskuary.store import MemoryStore
from taskuary.testing import Factory

WIN, NIX = r'C:\Users\alex\AppData\Local\Temp\home\scratch\outputs\TQ-0001', '/home/alex/.taskuary/scratch/outputs/TQ-0001'
WORDS = {'the folder': f'Files are in {WIN}:\n\nBrief.txt is the one Erin asked for.',
         'the folder, posix': f'Everything is saved under {NIX} now.\n\nTell me if Gail needs a copy.',
         'a file in it': f'I wrote the brief to `{WIN}\\Brief.txt`.\n\nIt covers both vendors.',
         'a file in it, posix': f'The sheet is {NIX}/Costs.xlsx - two tabs.',
         'a file elsewhere': 'The plan is at C:\\work\\plan.md and /home/alex/notes.md.\n\nNothing else changed.',
         'none': 'Payworth is two dollars a head cheaper than Trainly.\n\nI would pick Payworth.'}


def _stream(s, tid, text):
    for i, p in enumerate(text.split('\n\n')):
        chatlog.feed(s, tid, 'r1', 'acp', {'sessionUpdate': 'agent_message_chunk', 'messageId': f'm{i}', 'content': {'type': 'text', 'text': p}})
def _streamed_and_filed(s, tid, text): _stream(s, tid, text); turnend.file(s, tid, 'r1', 'acp', text, answer=True)
def _filed_only(s, tid, text): turnend.file(s, tid, 'r1', 'acp', text, answer=True)
def _streamed_then_its_comment(s, tid, text):
    _stream(s, tid, text); chatlog.flush(s, tid)
    s.add_comment(tid, 'agent', general.ASSISTANT_TYPE, text); chatlog.logged(s, tid)
def _a_comment_alone(s, tid, text): s.add_comment(tid, 'agent', general.ASSISTANT_TYPE, text); chatlog.logged(s, tid)
ROADS = (_streamed_and_filed, _filed_only, _streamed_then_its_comment, _a_comment_alone)


@pytest.mark.parametrize('road', ROADS, ids=lambda f: f.__name__.strip('_'))
@pytest.mark.parametrize('kind', WORDS)
def test_every_paragraph_stands_once_and_none_names_the_outputs_folder(road, kind):
    s = MemoryStore(); tid = Factory(s).task(title='Vendor brief for Erin', kind='general', status='in_progress')
    conversation.hear(s, tid, turn=True)
    road(s, tid, WORDS[kind])
    turns = [x for x in chatlog.read(s, tid, 'everything')['items'] if x['kind'] == 'turn']
    drawn = [t for x in turns for t in [st.get('text') or '' for st in x['steps'] if st['k'] == 'said'] + [x.get('tail') or '']]
    flat = lambda t: ' '.join(t.split())
    for p in say.paths(WORDS[kind]).split('\n\n'):
        assert sum(flat(d).count(flat(p)) for d in drawn) == 1, (p, drawn)
    assert not any(say._OUTPUTS.search(d) for d in drawn), drawn
    if kind == 'a file elsewhere': assert any('C:\\work\\plan.md' in d and '/home/alex/notes.md' in d for d in drawn), 'a path that is his stays the agent\'s words'


def test_one_cleaner_says_it_for_every_writer():
    for kind, raw in WORDS.items():
        assert conversation.clean(raw) == say.paths(raw) == conversation.clean(conversation.clean(raw)), kind
        assert chatlog.one_step({'k': 'said', 'text': raw})['text'] == conversation.clean(raw), kind
        assert conversation.unsaid(raw, [{'k': 'said', 'text': raw}]) == '' == conversation.unsaid(say.paths(raw), [{'k': 'said', 'text': raw}]), kind
