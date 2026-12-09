"""THE SAME JOBS ON EVERY BRAIN ROAD, judged by what they leave behind (the owner, 2026-11-15: "how many times do we have to fix the same thing
... Goal was to make hipaa ai the same as all other ones").

Every road is a CLI's now - his own Claude Code or Codex, and every AI card's agent on Codex or OpenCode (harness.py; the owner,
2026-12-09) - and what is Taskuary's on each is the one /api/mcp they are all pointed at, checked here through the real server.
"""
import json, time
from unittest import mock

from fastapi.testclient import TestClient

from taskuary import config, outputs, server, session_artifacts
from taskuary.store import MemoryStore

CLIENT = TestClient(server.app)


def world(files: dict, ask='Fill in the invoice template for October and send it to Erin.'):
    s = MemoryStore()
    tid = s.create_task({'Title': 'October invoice for Erin', 'Summary': ask, 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'owner')
    mid = s.add_message({'TaskId': tid, 'ExternalId': f'x{time.time_ns()}', 'ConversationId': 'conv-inv', 'Channel': 'email', 'SourceName': 'alex@northwind.example',
                         'FromName': 'Erin Blake', 'FromEmail': 'erin@northwind.example', 'Subject': 'October invoice', 'BodyText': ask,
                         'SentAt': '2026-11-02 09:00:00', 'Status': 'routed'})
    s._exec('UPDATE task SET TrustedThrough=? WHERE TaskId=?', (10 ** 9, tid))          # a sender he trusts: the agent works it (origin.hold)
    d = config.home() / 'attachments' / f'm{mid}'; d.mkdir(parents=True, exist_ok=True)
    paths = {}
    for n, data in files.items():
        (p := d / n).write_bytes(data)
        s.add_attachment({'MessageId': mid, 'ExternalId': f'a{time.time_ns()}', 'Name': n, 'ContentType': outputs.content_type(n), 'Size': len(data), 'Path': str(p)})
        paths[n] = str(p)
    return s, tid, paths


def emails(s, tid) -> list:
    "The email cards waiting for the owner's Send, each as its review row (its envelope names what it carries)."
    from taskuary import verdicts
    return [s.get_review(c['rid']) for c in verdicts.unsent(s, tid)]
def carries(card, name) -> bool: return name in json.dumps(card, default=str)


CHART = {'root': 'c', 'elements': {'c': {'type': 'chart', 'props': {'kind': 'bar', 'format': 'currency', 'description': 'Billed per week',
         'points': [{'label': f'Week {i}', 'value': v} for i, v in enumerate((900, 1150, 780, 1320), 1)]}}}}


class TestTheCliRoadsReachTheSameTools:
    def test_a_cli_session_attaching_its_file_and_showing_a_chart_gets_the_card_and_the_view_an_ai_card_does(self):
        from taskuary import guard, terminal, viewspec
        s, tid, _ = world({})
        d = outputs.folder(tid); d.mkdir(parents=True, exist_ok=True)
        from taskuary import officefiles
        (d / 'Invoice INV-2026-10.docx').write_bytes(officefiles.docx('Invoice INV-2026-10\n| Date | Amount |\n| 2026-10-01 | 60.00 |'))
        env = terminal.session_env('assistant', tid, sid='sid-cli')
        h = {'X-Taskuary-Token': env[guard.AGENT_ENV], guard.TASK_HDR: env[guard.TASK_ENV]}
        def call(name, a):
            r = CLIENT.post(f'/api/mcp?task={tid}', headers=h, json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': name, 'arguments': a}})
            return r.json()['result']['content'][0]['text']
        with mock.patch.object(server, 'store', s):
            # ...the view first: a card holds its agent, and nothing of its turn is drawn after it while it waits (locked rule 3)
            assert viewspec.MARK not in (got := call('show', CHART)) and 'Shown' in got      # ...what the view holds, never its spec (F8)
            call('propose_email', {'to': 'erin@northwind.example', 'subject': 'Re: October invoice', 'text': 'Attached.', 'attach': ['Invoice INV-2026-10.docx']})
        assert [carries(c, 'Invoice INV-2026-10.docx') for c in emails(s, tid)] == [True]
        assert [a['Kind'] for a in s.list_task_artifacts(tid)] == [session_artifacts.VIEW]
