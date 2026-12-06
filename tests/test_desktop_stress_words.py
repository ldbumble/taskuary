"""What the desktop stress run (2026-11-04) found the general agent's pane saying wrong, with the network down and after a restart."""
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from taskuary import agents, general, server
from taskuary.store import MemoryStore
from tests.waiting import stays, until


def test_claudes_retries_are_said_while_it_cannot_reach_its_servers():
    "The network down: \"Starting Taskuary on Claude Code… 3m\" for the ten tries Claude made, and nothing said why it was slow."
    said = agents._live_line({'type': 'system', 'subtype': 'api_retry', 'attempt': 3, 'max_retries': 10, 'error_status': None})
    assert said == "Can't reach Claude's servers right now - trying again (3 of 10)"
    assert agents._live_line({'type': 'system', 'subtype': 'hook_response'}) is None            # the other system events stay quiet


class Ses:
    def __init__(self): self.sent, self.tried = [], False
    def send_prompt(self, text, *a, **kw): self.tried = True; raise RuntimeError("claude: API Error: Connection refused (ECONNREFUSED)")


class ContinueFailure(unittest.TestCase):
    def test_a_continued_turn_that_fails_is_said_once_by_its_run(self):
        """"Failed - Claude: API Error ..." on the run, and under it a Taskuary line "The session could not continue: claude: API Error ...":
        the turn's failure is its run's to say, with Try again."""
        s = MemoryStore(); tid = s.create_task({'Title': 'Folder summary', 'Kind': 'general', 'Status': 'open'}, 'router')
        s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Read three of nine files.')
        with mock.patch.object(server, 'store', s), mock.patch.object(general, 'start_session', return_value=(ses := Ses())), \
             mock.patch.object(general, 'provider_options', return_value=[{'pick': 'cli:claude'}]):
            self.assertEqual(TestClient(server.app).post(f'/api/tasks/{tid}/continue-work', json={}).status_code, 200)
            self.assertTrue(until(lambda: ses.tried))                        # ...the turn was tried, and failed
            self.assertTrue(stays(lambda: not any('could not continue' in c['Body'] for c in s.list_comments(tid)), 0.3))

    def test_a_session_that_cannot_start_still_says_so(self):
        s = MemoryStore(); tid = s.create_task({'Title': 'Folder summary', 'Kind': 'general', 'Status': 'open'}, 'router')
        s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'Read three of nine files.')
        with mock.patch.object(server, 'store', s), mock.patch.object(general, 'start_session', side_effect=RuntimeError('no AI is connected')), \
             mock.patch.object(general, 'provider_options', return_value=[{'pick': 'cli:claude'}]):
            TestClient(server.app).post(f'/api/tasks/{tid}/continue-work', json={})
            self.assertTrue(until(lambda: any('could not continue: no AI is connected' in c['Body'] for c in s.list_comments(tid))))
