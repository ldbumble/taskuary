"""THE AGENT'S WORDS STAND ONCE, EXACTLY AS IT SAID THEM - LOCKED (the owner, 2026-12-06: "all flaws fix like this and then lock"; rewritten with
his written OK, 2026-12-10: "never reinterpret or mess with agent output ... You can add links to what the canvas shows but never change the
agent output. What type of dumb lock is that to never show output folder paths why??? yes change that").

A recorded walk, 2026-12-07, Claude CLI: its answer stood twice - once as it streamed, once as it was filed - two writers of its words whose
copies differed. There is one reader of what the agent says (conversation.clean) for every writer, so no road's copy can differ from another's.
And it changes nothing the agent wrote: his live app, 2026-12-10 - he asked for the path to a script, the agent wrote it in full, and the chat
rewrote it to the bare file name as it streamed in (say.paths, deleted). A path - into the task's outputs folder or anywhere - a link to a file
on this computer, a code block: each is drawn as the agent wrote it.
Every road x every way its words name a place. Real code, no browser, no model. The people are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import pytest

from taskuary import chatlog, conversation, general, turnend
from taskuary.store import MemoryStore
from taskuary.testing import Factory

WIN, NIX = r'C:\Users\alex\AppData\Local\Temp\home\scratch\outputs\TQ-0001', '/home/alex/.taskuary/scratch/outputs/TQ-0001'
WORDS = {'the folder': f'Files are in {WIN}:\n\nBrief.txt is the one Erin asked for.',
         'the folder, posix': f'Everything is saved under {NIX} now.\n\nTell me if Gail needs a copy.',
         'a file in it': f'I wrote the brief to `{WIN}\\Brief.txt`.\n\nIt covers both vendors.',
         'a file in it, posix': f'The sheet is {NIX}/Costs.xlsx - two tabs.',
         'a file elsewhere': 'The plan is at C:\\work\\plan.md and /home/alex/notes.md.\n\nNothing else changed.',
         'a link to a file here': f'Open [the brief](<{WIN}\\Brief.txt>) or [the plan](C:/work/plan.md).',
         'a code block': f'Run this:\n\n```powershell\n& \'{WIN}\\run_once.ps1\'\n```',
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
def test_every_paragraph_stands_once_exactly_as_the_agent_said_it(road, kind):
    s = MemoryStore(); tid = Factory(s).task(title='Vendor brief for Erin', kind='general', status='in_progress')
    conversation.hear(s, tid, turn=True)
    road(s, tid, WORDS[kind])
    turns = [x for x in chatlog.read(s, tid, 'everything')['items'] if x['kind'] == 'turn']
    drawn = [t for x in turns for t in [st.get('text') or '' for st in x['steps'] if st['k'] == 'said'] + [x.get('tail') or '']]
    flat = lambda t: ' '.join(t.split())
    for p in WORDS[kind].split('\n\n'):
        assert sum(flat(d).count(flat(p)) for d in drawn) == 1, (p, drawn)


def test_one_reader_for_every_writer_changes_none_of_its_words():
    for kind, raw in WORDS.items():
        assert conversation.clean(raw) == raw == conversation.clean(conversation.clean(raw)), kind
        assert chatlog.one_step({'k': 'said', 'text': raw})['text'] == raw, kind
        assert conversation.unsaid(raw, [{'k': 'said', 'text': raw}]) == '', kind
