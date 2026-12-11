"""EVERY BACKEND REACHES THE CANVAS IN ONE SHAPE (the owner, 2026-10-21: "make the output on the general agent canvas more readable,
not some greps and gets"). One invented research turn - Alex Doyle's agent looking into a budget review - recorded as each backend
speaks it: claude's stream-json, codex's JSONL, opencode's JSON, gemini over ACP, and two API connectors' own web searches. Each is
read by the parser that reads the real one, and must come out as the trace in `<backend>.trace.json`; website/test/agentSteps.test.mjs
then renders those same files and asserts they read as the same plain steps. TASKUARY_REGEN_FIXTURES=1 rewrites the traces."""
import json, os, sys, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from taskuary import agents, llm

D = Path(__file__).parent / 'fixtures' / 'agent_steps'
KEEP = ('tool_call', 'tool_result', 'progress', 'live', 'error')


def recorder():
    ev = []
    # ...never the snapshots of a thought or an answer being written (agents.ACPSteps._live): they go by the clock, about once a second, so a
    # recorded trace cannot hold them - test_session_record's own test pins them on a fixed clock
    return ev, lambda kind, name, detail: ev.append({'type': kind, 'name': name, 'detail': detail}) if kind in KEEP and not (
        kind == 'live' and name in ('thinking', 'writing')) else None


def same(case, backend, ev):
    path = D / f'{backend}.trace.json'
    if os.environ.get('TASKUARY_REGEN_FIXTURES') == '1':
        path.write_text(json.dumps(ev, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    case.assertEqual(ev, json.loads(path.read_text(encoding='utf-8')))


def cli_run(backend, cmd, args):
    fake = [sys.executable, str(Path(__file__).parent / 'fake_recorded_cli.py'), f'{backend}.jsonl']
    ev, trace = recorder()
    with mock.patch.object(agents, '_resolve_cmd', return_value=fake):
        out, _sid, _ = agents.run_cli({'cmd': cmd, 'args': args, 'timeout': 60}, 'look into the budget review', trace)
    return out, ev


class EachBackendTracesTheTurn(unittest.TestCase):
    def test_claude_stream_json(self):
        out, ev = cli_run('claude', 'claude', ['-p', '--output-format', 'stream-json', '--verbose'])
        self.assertIn('Gail Moreno', out); same(self, 'claude', ev)

    def test_codex_jsonl(self):
        out, ev = cli_run('codex', 'codex', ['exec'])
        self.assertIn('Gail Moreno', out); same(self, 'codex', ev)

    def test_opencode_json(self):
        out, ev = cli_run('opencode', 'opencode', ['run', '--format', 'json'])
        self.assertIn('Gail Moreno', out); same(self, 'opencode', ev)

    def test_gemini_over_acp_is_structured_like_the_argv_road(self):
        """ACP traced a `live` line per tool ("ReadFile (completed)") and nothing the canvas could summarise."""
        ev, trace = recorder()
        show = agents.acp_tracer(trace, 'gemini')
        for u in json.loads((D / 'gemini_acp.json').read_text(encoding='utf-8')): show(u)
        self.assertEqual(sum(e['type'] == 'tool_call' for e in ev), 7)
        same(self, 'gemini_acp', ev)

    def test_claude_and_codex_over_their_acp_adapters_trace_each_call_once_with_its_whole_input(self):
        """Recorded shapes (claude-agent-acp 0.101.0, codex-acp 2.5.0, 2026-11-06): Claude announces a call with no input and a
        generic title, then streams the input; Codex announces a web search empty and fills it when it ends, and asks for a read
        with its own kind and a wrapped command. Each call is ONE tool_call, by the tool's own name, with the input it settled on."""
        for backend in ('claude_acp', 'codex_acp'):
            ev, trace = recorder()
            show = agents.acp_tracer(trace, backend.split('_')[0])
            for u in json.loads((D / f'{backend}.json').read_text(encoding='utf-8')):
                if '_ask' in u: show.asked(u['_ask'])
                else: show(u)
            show.flush('end_turn')
            calls = [e for e in ev if e['type'] == 'tool_call']
            self.assertEqual(len(calls), 7, backend)
            self.assertEqual(len({c['detail']['tool_call_id'] for c in calls}), 7, backend)
            self.assertTrue(all(c['detail']['args'] for c in calls), backend)                       # never "Read File" with no file
            self.assertEqual(sum(e['type'] == 'tool_result' for e in ev), 7, backend)              # every one ends: no spinner left
            same(self, backend, ev)

    def test_every_acp_tool_kind_becomes_one_plain_step(self):
        """read, edit, delete, move, search, execute, think, fetch and other - as a native ACP CLI sends them, named by kind and
        title only - plus a thought, a plan, a failed command, one Taskuary held, and one still open when the turn ends.
        website/test/agentSteps.test.mjs reads the trace and asserts each step's words against the stream-json spelling of it."""
        from taskuary import shellgate
        ev, trace = recorder()
        from taskuary import chatlog
        chatlog.answer('k-held', f'{shellgate.HELD}: push the agent\'s commits out of this computer')     # ...the gate's own answer (gate._no)
        show = agents.acp_tracer(trace, 'gemini')
        for u in json.loads((D / 'kinds_acp.json').read_text(encoding='utf-8')):
            if '_ask' in u: show.asked(u['_ask'])
            else: show(u)
        show.flush('end_turn')
        ids = [e['detail']['tool_call_id'] for e in ev if e['type'] == 'tool_call']
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(sorted(ids), sorted(e['name'] for e in ev if e['type'] == 'tool_result'))      # the open call ended too
        same(self, 'kinds_acp', ev)

    def test_a_call_still_open_when_a_turn_is_stopped_ends_as_not_done(self):
        ev, trace = recorder()
        show = agents.acp_tracer(trace, 'gemini')
        show({'sessionUpdate': 'tool_call', 'toolCallId': 'c1', 'title': 'npm test', 'kind': 'execute', 'status': 'in_progress',
              'rawInput': {'command': 'npm test'}})
        show.flush('cancelled')
        self.assertEqual([e['detail'] for e in ev if e['type'] == 'tool_result'], [{'result': '', 'is_error': True}])

    def test_an_openai_connector_reports_its_own_web_searches(self):
        ev, trace = recorder()
        fixture = json.loads((D / 'openai_responses.json').read_text(encoding='utf-8'))
        r = SimpleNamespace(status_code=200, json=lambda: fixture, text='')
        with mock.patch.object(llm, 'post_retrying', return_value=r), llm.watching(trace):
            out = llm._responses_web('openai', {}, {}, 'gpt-x', 'sys', 'user', None, 100)
        self.assertIn('Gail Moreno', out); same(self, 'openai_responses', ev)

    def test_an_anthropic_connector_reports_its_server_tool_searches(self):
        ev, trace = recorder()
        fixture = json.loads((D / 'anthropic_api.json').read_text(encoding='utf-8'))
        ns = lambda o: SimpleNamespace(**{k: [ns(x) if isinstance(x, dict) else x for x in v] if isinstance(v, list) and k != 'input'
                                          else v for k, v in o.items()})
        resp = SimpleNamespace(stop_reason=fixture['stop_reason'], content=[ns(b) for b in fixture['content']])
        cli = SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: resp))
        with llm.watching(trace):
            out = llm._anthropic_web(cli, 'claude-x', 'sys', 'user', 100)
        self.assertIn('Gail Moreno', out); same(self, 'anthropic_api', ev)

    def test_a_kept_claude_conversation_traces_the_same_steps_as_a_one_shot_run_thoughts_too(self):
        """One stream, two roads: claude's stream-json read by the one-shot run and by the kept conversation (the general agent, the
        Assistant). The kept one had its own copy of the mapping and never traced what the agent thought, so the same task read
        differently by road. The same recorded stream, a thought in it, must trace alike on both."""
        from taskuary import clipool
        lines = (D / 'claude_thought.jsonl').read_text(encoding='utf-8').splitlines()
        shown = lambda ev: [e for e in ev if e['type'] in ('tool_call', 'tool_result', 'progress')]
        out, ev = cli_run('claude_thought', 'claude', ['-p', '--output-format', 'stream-json', '--verbose'])
        kept, ktrace = recorder()
        def turn(key, cmd, prompt, on, **kw):
            for ln in lines: on(json.loads(ln))
            return json.loads(lines[-1]), lines
        with mock.patch.object(clipool, 'run', turn):
            agents._run_live({'cmd': 'claude'}, 'claude', ['claude'], 'look into the budget review', ktrace, 'general:1', None, None, None)
        self.assertIn({'type': 'progress', 'name': 'thinking', 'detail': 'The thread comes first.'}, shown(ev))
        self.assertEqual(shown(kept), shown(ev))

    def test_id_less_calls_and_a_sub_agents_step_trace_alike_on_both_roads_and_each_closes_once(self):
        """Two calls of one tool with no id, their results with none either, and a call a sub-agent made (parent): each is its own step,
        numbered once per turn by the one function (agents.ClaudeSteps), and every result closes the call it answers - on the one-shot
        run and the kept conversation alike. Pairing is by id (agentSteps.js, sessionrecord.trace_steps), so a shared `tool-0` left the
        first call running forever."""
        from taskuary import clipool, sessionrecord
        lines = (D / 'claude_idless.jsonl').read_text(encoding='utf-8').splitlines()
        ev = cli_run('claude_idless', 'claude', ['-p', '--output-format', 'stream-json', '--verbose'])[1]
        kept, ktrace = recorder()
        def turn(key, cmd, prompt, on, **kw):
            for ln in lines: on(json.loads(ln))
            return json.loads(lines[-1]), lines
        with mock.patch.object(clipool, 'run', turn):
            agents._run_live({'cmd': 'claude'}, 'claude', ['claude'], 'go', ktrace, 'general:1', None, None, None)
        steps = lambda e: [x for x in e if x['type'] in ('tool_call', 'tool_result')]
        self.assertEqual(steps(kept), steps(ev))
        calls = [x['detail']['tool_call_id'] for x in steps(ev) if x['type'] == 'tool_call']
        self.assertEqual(calls, ['tool-0', 'tool-1', 'h1', 'h2'])
        self.assertEqual(sorted(x['name'] for x in steps(ev) if x['type'] == 'tool_result'), sorted(calls))      # every call closed, once
        self.assertEqual(next(x for x in steps(ev) if x['detail'].get('tool_call_id') == 'h2')['detail']['parent'], 'h1')
        self.assertEqual([s.get('status') for s in sessionrecord.trace_steps(ev)], ['completed'] * 4)

    def test_nobody_watching_costs_nothing(self):
        fixture = json.loads((D / 'openai_responses.json').read_text(encoding='utf-8'))
        r = SimpleNamespace(status_code=200, json=lambda: fixture, text='')
        with mock.patch.object(llm, 'post_retrying', return_value=r):
            self.assertIn('Gail Moreno', llm._responses_web('openai', {}, {}, 'gpt-x', 'sys', 'user', None, 100))


if __name__ == '__main__':
    unittest.main()
