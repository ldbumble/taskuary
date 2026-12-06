"""WHAT AN AGENT IS TOLD IS FACTS, NEVER ITS LINES (the owner, 2026-11-23 and 2026-11-27: "code should never tell an agent what to do"). An agent
gets context, tools and one sentence; a sentence the code scripts for it to say ("say so in one line: ...", "never call it ...") is the
code doing its job. This guards only that shape, over every registry an agent reads from: each tool's description and short line, and each
guide. It names no string of today's - a new scripted line anywhere fails it."""
import re
from taskuary import agenttools, apiagent, guides

SCRIPTED = re.compile('|'.join([
    r'\bsay (?:so|it|that|why)?\s*in one (?:plain |short )?line',            # "say so in one line"
    r'\b(?:tell|say to) (?:the owner|him|them)\b[^.]{0,40}\bin one (?:plain )?line',
    r'\bnever call it\b', r'\byou must say\b', r'\bas if for the first time\b',
    r'\bnever (?:say|tell (?:the owner|him|them))\b', r'\bdo not (?:say|mention)\b',
    r'\b(?:say|tell (?:the owner|him|them))\s*:?\s*"[A-Z][^"]{8,}"',         # a quoted sentence it must say
]), re.I)


def _described(o, where):
    if isinstance(o, dict):
        if isinstance(o.get('description'), str): yield where, o['description']
        for k, x in o.items(): yield from _described(x, f'{where}.{k}')
    elif isinstance(o, (list, tuple)):
        for x in o: yield from _described(x, where)


def _registries():
    for n, (_, d, s, _door) in agenttools.TOOLS.items(): yield f'tool {n}', d; yield from _described(s, f'tool {n}')
    for t in (apiagent.SHOW, *apiagent.FILES, *apiagent.WRITE, *apiagent.WEB, *apiagent.SHELL): yield f"api {t['function']['name']}", t['function']['description']
    for t in guides.GUIDES: yield f'guide {t}', guides.read(t)


def test_nothing_an_agent_reads_scripts_what_it_says():
    bad = [f'{w}: ...{t[max(0, m.start() - 60):m.end() + 40]}...' for w, t in _registries() if (m := SCRIPTED.search(t))]
    assert not bad, 'scripted speech in what an agent is told - say the fact, not its words:\n' + '\n'.join(bad)


def test_the_guard_sees_the_shape():
    for said in ('If so, say so in one line.', 'Never call it "unavailable".', 'tell the owner in one line what you did',
                 'say: "I did not read your earlier mail because of it."', 'and do not mention it.'):
        assert SCRIPTED.search(said), said
    for fact in ('The draft is put down - kept under Not sent.', 'his answer comes to you.', '`why`: one line on what changed.'):
        assert not SCRIPTED.search(fact), fact
