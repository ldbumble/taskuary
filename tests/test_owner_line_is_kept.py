"""Every line the owner sends is kept the moment it is sent (the owner, 2026-11-07: "a word typed is a word kept").

The audit's stress run: a first turn ran fourteen minutes, and the five lines typed in its first seconds lived only in the server's memory and
the page's own state - a page opened mid-turn showed none of them, a restart would have lost them, and when they finally drew they were stamped
with the time the next turn took them. And a line held behind a turn that failed came back "reload the page and ask again", red in the box,
where the first line's road started again quietly. One road now: kept at once with its typed time, shown on every screen as waiting for the
agent, taken together when the turn ends, and started again on a fresh session where the old one ended under it.
"""
import json, os, threading, time, unittest
from unittest import mock

from fastapi.testclient import TestClient

from taskuary import general, server
from taskuary.store import MemoryStore
from tests.waiting import stays, until



class Brain:
    "The model: answers after `delay` - or once `go` is set, where a test holds it there - fails the turns named in `fail`, keeps what each turn was handed."
    def __init__(self, delay=0.0, fail=()): self.delay, self.fail, self.calls, self.go = delay, set(fail), [], None
    def __call__(self, system, user, **k):
        self.calls.append(user); n = len(self.calls); self.go.wait(60) if self.go else time.sleep(self.delay)       # the sleep is the point: a model that takes `delay` to answer
        if n in self.fail: raise RuntimeError('the model gave up')
        return f'Answer {n}.'


class OwnerLineIsKept(unittest.TestCase):
    def setUp(self):
        self.s = MemoryStore()
        self.tid = self.s.create_task({'Title': 'Compare expense tools for Northwind', 'Kind': 'general'}, 'o')
        self.brain = Brain(delay=1.0)
        for p in [mock.patch.object(general.llm_mod, 'build_llm', side_effect=lambda *a, **k: self.brain),
                  mock.patch.object(general, 'provider_options', return_value=[{'pick': 'cli:claude', 'type': 'cli', 'label': 'Claude Code', 'model': ''}]),
                  mock.patch('taskuary.agents.ready_brains', return_value=['claude']),
                  mock.patch.object(server, 'store', self.s)]:
            p.start(); self.addCleanup(p.stop)
        self.addCleanup(self.end)

    def end(self):
        if (g := general.session_for(self.tid)): g.close(learn=False, report=False)
        general.drop_session(self.tid); general.IDLED.pop(self.tid, None); general.answered(self.tid, every=True)

    def said(self): return [(c['ActorType'], c['Body']) for c in general.chat_rows(self.s, self.tid)]

    def test_a_line_typed_mid_turn_is_kept_at_once_with_its_time_and_taken_with_the_next_turn(self):
        # waits for the state, never a fixed sleep: CI's macOS box had not started the first turn 0.3s in, so nothing was held (2026-11-08)
        self.brain.go = threading.Event(); self.addCleanup(self.brain.go.set)          # ...and its answer waits for the lines: in one second Windows CI had not sent three (2026-12-31)
        first = threading.Thread(target=lambda: general.take_line(self.s, self.tid, 'Compare three tools.')); first.start()
        until(lambda: self.brain.calls)          # ...its turn has taken what waited: busy is said before that, and a line sent in between goes in with it (Windows CI, 2027-01-01)
        held = [threading.Thread(target=lambda w=w: general.take_line(self.s, self.tid, w)) for w in ('Make it cheapest first.', 'And add Trainly.')]
        for i, t in enumerate(held): t.start(); until(lambda n=i + 1: len(general.waiting_lines(self.s, self.tid)) >= n)
        kept = general.waiting_lines(self.s, self.tid)
        self.assertEqual([w['text'] for w in kept], ['Make it cheapest first.', 'And add Trainly.'])      # kept the moment they were sent...
        self.assertEqual([w['text'] for w in server._assistant_payload(self.tid)['waiting']], [w['text'] for w in kept])   # ...on every screen
        self.assertNotIn('And add Trainly.', [b for _, b in self.said()])                                # ...waiting, not yet a turn of its own
        typed = {w['text']: w['at'] for w in kept}; self.brain.go.set()
        for t in [first, *held]: t.join(15)
        self.assertEqual(self.said(), [(general.USER_TYPE, 'Compare three tools.'), (general.ASSISTANT_TYPE, 'Answer 1.'),
                                       (general.USER_TYPE, 'Make it cheapest first.'), (general.USER_TYPE, 'And add Trainly.'),
                                       (general.ASSISTANT_TYPE, 'Answer 2.')])                         # one turn took both, after the first
        rows = {c['Body']: c['CreatedAt'] for c in self.s.list_comments(self.tid)}
        self.assertEqual({w: rows[w] for w in typed}, typed)                                          # ...each at the time it was typed
        self.assertEqual(general.waiting_lines(self.s, self.tid), [])

    def test_lines_kept_when_the_server_restarted_stay_by_the_box_and_go_in_as_one_turn_when_the_agent_is_ready(self):
        """The owner, 2026-11-11: "yes pending should go in when agent ready" - they came back as text in his box, his to send again."""
        from taskuary import conversation, waitroom
        for w in ('And copy Erin Blake.', 'Before Friday.'): general.wait_line(self.s, self.tid, w)    # typed mid-turn; then the process went away
        self.assertNotIn('box', server._assistant_payload(self.tid))
        # ...and the turn the restart cut says so without asking him to type: his lines carry on by themselves
        with mock.patch('taskuary.sessionrecord.cut_turns', return_value=[(self.tid, [])]), mock.patch('taskuary.sessionrecord.keep_turn'):
            general.keep_cut_turns(self.s)
        self.assertEqual(self.said()[-1][1], general.CUT_ON)
        self.assertEqual([x['text'] for x in conversation.items(self.s, self.tid)['pending']], ['And copy Erin Blake.', 'Before Friday.'])   # ...by the box
        self.brain.delay = 0
        waitroom.tick(self.s)                                                              # the clock: nobody is taking them, so one turn begins
        self.assertFalse(general.run_kept(self.s, self.tid))                               # ...one, not one a tick
        until(lambda: (general.ASSISTANT_TYPE, 'Answer 1.') in self.said(), 15)
        self.assertEqual(self.said()[-3:], [(general.USER_TYPE, 'And copy Erin Blake.'), (general.USER_TYPE, 'Before Friday.'), (general.ASSISTANT_TYPE, 'Answer 1.')])
        self.assertEqual(len(self.brain.calls), 1)                                         # both in one turn, each said once
        self.assertEqual(general.waiting_lines(self.s, self.tid), [])
        until(lambda: not general.at_work(self.s, self.tid)); waitroom.tick(self.s)
        self.assertTrue(stays(lambda: len(self.brain.calls) == 1, 0.2), self.brain.calls)                                        # ...and nothing left to start another

    def test_a_held_line_behind_a_turn_that_failed_starts_the_agent_again_quietly(self):
        "Bug 10: the held road had no restart - the line came back 'reload the page and ask again'."
        self.brain.fail = {1}
        c = TestClient(server.app)
        first = threading.Thread(target=lambda: c.post(f'/api/tasks/{self.tid}/assistant/messages', json={'text': 'Compare three tools.'})); first.start()
        # waits for the first turn to be working, never a fixed sleep: on CI's Windows box 0.3s in it had not started, so both lines went
        # into the one turn that failed and nothing was held behind it (2026-11-24)
        until(lambda: getattr(general.session_for(self.tid), 'busy', False))
        r = c.post(f'/api/tasks/{self.tid}/assistant/messages', json={'text': 'Cheapest first, please.'})
        first.join(15)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json().get('kept'))                                             # a line sent while a turn works is kept and answered at once...
        until(lambda: (general.ASSISTANT_TYPE, 'Answer 2.') in self.said(), 15)
        self.assertIn((general.ASSISTANT_TYPE, 'Answer 2.'), self.said())                 # ...and answered on a fresh session
        self.assertEqual([b for t, b in self.said() if t == general.USER_TYPE].count('Cheapest first, please.'), 1)    # ...the line said once

    def test_a_cancelled_line_is_taken_back(self):
        ses = general.start_session(self.s, self.tid)
        threading.Thread(target=lambda: ses.send_prompt('Compare three tools.'), daemon=True).start(); until(lambda: ses.busy)
        cancel = threading.Event(); threading.Timer(0.2, cancel.set).start()
        with self.assertRaises(RuntimeError): ses.send_prompt('Never mind.', cancel=cancel)
        self.assertEqual(general.waiting_lines(self.s, self.tid), [])

    def test_a_line_keeps_the_name_its_page_gave_it_while_it_waits_and_as_the_turn_it_becomes(self):
        """THE SPINE AUDIT, 2026-11-09: the page that sent a line draws it at once and has to know when the conversation has it. It knew by
        the line's words and by counting the owner's lines, so a line from another window retired one the server did not have yet, and "ok"
        sent twice stood once. The page names its line; the name is kept on the waiting row and on the turn it becomes, and comes back on both."""
        self.brain.go = threading.Event(); self.addCleanup(self.brain.go.set)
        say = lambda w, name: threading.Thread(target=lambda: general.take_line(self.s, self.tid, w, line_id=name))
        first = say('Compare three tools.', 'held-1'); first.start()
        until(lambda: getattr(general.session_for(self.tid), 'busy', False))
        held = [say('ok', 'held-2'), say('ok', None), say('ok', 'held-3')]
        for i, t in enumerate(held): t.start(); until(lambda n=i + 1: len(general.waiting_lines(self.s, self.tid)) >= n)
        # ...and a line the page gave no name gets one here (general.new_line_id): the ledger says by it that the agent heard it
        waits = [(w['text'], w.get('line')) for w in server._assistant_payload(self.tid)['waiting']]
        self.assertEqual([(w, n) for w, n in waits if n in ('held-2', 'held-3')], [('ok', 'held-2'), ('ok', 'held-3')])
        made = waits[1][1]; self.assertTrue(made and made.startswith('s')); self.brain.go.set()
        for t in [first, *held]: t.join(15)
        mine = [(m['content'][0]['text'], m.get('line')) for m in server._assistant_payload(self.tid)['messages'] if m['role'] == 'user']
        self.assertEqual(mine, [('Compare three tools.', 'held-1'), ('ok', 'held-2'), ('ok', made), ('ok', 'held-3')])

    def test_a_line_typed_while_a_chat_poll_holds_its_lock_is_kept_and_answered_never_refused(self):
        """The owner's live task, 2026-11-12: his agent at rest with no process left, a chat poll holding its lock - the start waited 45 s on
        it, was refused, and his line came back red with that glued to it. And 2026-11-16: the turn then went on under "The newest mail could
        not be read first" - about mail, on a line he typed. His line is kept and heard at once, nothing is fetched or said first."""
        from taskuary import chatlog, conversation
        self.brain.delay = 0
        refused = mock.patch.object(server, '_refresh_chat_context', side_effect=RuntimeError('messages are still syncing; I did not use stale chat context - try again in a moment'))
        with refused as read:
            self.assertIsNone(general.session_for(self.tid))
            r = TestClient(server.app).post(f'/api/tasks/{self.tid}/assistant/messages', json={'text': 'Compare three tools.', 'line_id': 'l-sync'})
        self.assertEqual(r.status_code, 200, r.text)
        until(lambda: not general.at_work(self.s, self.tid), 15)                              # ...its turn answers in the chat
        got = conversation.items(self.s, self.tid)['items']
        self.assertEqual([x['id'] for x in got if x['kind'] == 'line'], ['l-sync'])
        self.assertFalse(read.called)
        self.assertEqual([x['text'] for x in got if x['kind'] == 'note'], [])
        self.assertEqual([chatlog.turn_words(x) for x in got if x['kind'] == 'turn'], ['Answer 1.'])
        self.assertNotIn('syncing', json.dumps(got))

    def test_a_line_to_an_agent_at_rest_is_answered_once_kept_and_its_turn_answers_in_the_chat(self):
        """The load run, 2026-11-24: a line typed to an agent at rest held its request until the turn ended - up to 242 s behind a full house,
        each a request thread borrowed. It answers once the line is kept and heard, as one typed mid-turn does; the turn answers in the chat."""
        from taskuary import conversation
        hold = threading.Event()
        self.brain.delay = 0
        brain = self.brain.__call__
        self.brain = lambda *a, **k: (hold.wait(15), brain(*a, **k))[1]
        r = TestClient(server.app).post(f'/api/tasks/{self.tid}/assistant/messages', json={'text': 'Compare three tools.', 'line_id': 'l-rest'})
        self.assertEqual((r.status_code, r.json().get('kept')), (200, True), r.text)
        got = conversation.items(self.s, self.tid)
        self.assertEqual([x['id'] for x in got['items'] if x['kind'] == 'line'], ['l-rest'])       # ...heard, its turn under it, before it answers
        hold.set()
        until(lambda: (general.ASSISTANT_TYPE, 'Answer 1.') in self.said(), 15)
        self.assertIn((general.ASSISTANT_TYPE, 'Answer 1.'), self.said())

    def test_a_start_that_fails_behind_the_answer_is_said_in_the_chat(self):
        "No AI to answer: the page's answer has gone, so the failed start is filed where it happened - never a line with nothing under it."
        from taskuary import conversation
        with mock.patch.object(general, 'start_session', side_effect=ValueError('No AI is connected')):
            r = TestClient(server.app).post(f'/api/tasks/{self.tid}/assistant/messages', json={'text': 'Compare three tools.', 'line_id': 'l-none'})
            self.assertEqual(r.status_code, 200, r.text)
            until(lambda: any(x.get('fail') or x.get('state') == 'failed' for x in conversation.items(self.s, self.tid)['items']))
        turns = [x for x in conversation.items(self.s, self.tid)['items'] if x['kind'] == 'turn']
        self.assertTrue(turns and turns[-1].get('state') == 'failed', turns)
        self.assertIn('No AI', json.dumps(turns[-1]))

    def test_the_chats_door_takes_the_name_and_a_long_one_is_cut(self):
        self.brain.delay = 0
        TestClient(server.app).post(f'/api/tasks/{self.tid}/assistant/messages', json={'text': 'Compare three tools.', 'line_id': 'h' * 200})
        until(lambda: not general.at_work(self.s, self.tid), 15)
        out = server._assistant_payload(self.tid)
        out['messages'] += [{'role': 'user', 'line': w.get('line')} for w in out.get('waiting') or []]
        self.assertEqual([m.get('line') for m in out['messages'] if m['role'] == 'user'], ['h' * 80])


if __name__ == '__main__':
    unittest.main()


# EVERY FILE HE ATTACHES REACHES THE AGENT, AND STAYS ON HIS LINE (the owner, 2026-11-17: "if you attach item on prompt it's not being sent to
# agnet. Make sure all attachmetns work"): on a coding task the picture he attached stayed in Taskuary's own attachments folder, and the
# agent's Read of it was refused as "Taskuary's own data"; and once a turn took his line its files were dropped, so his bubble drew the words
# alone. Every door copies what he attached into the task's own folder first, and his line keeps its files once heard
class AttachedFilesReachTheAgent(unittest.TestCase):
    def setUp(self):
        from taskuary import config
        self.s = MemoryStore()
        self.d = config.home() / 'attachments' / 'prompt' / '209901'; self.d.mkdir(parents=True, exist_ok=True)
        self.pic = self.d / '20991231-235959-abc123-the person.png'; self.pic.write_bytes(b'\x89PNG fake')
        self.addCleanup(self.pic.unlink, missing_ok=True)
        p = mock.patch.object(server, 'store', self.s); p.start(); self.addCleanup(p.stop)
        import shutil
        from taskuary import outputs
        shutil.rmtree(outputs.folder(1), ignore_errors=True)          # ...each store's first task is TQ-0001: no file of another test's in its folder

    def inside(self, tid, path):
        from taskuary import outputs
        return str(path).startswith(str(outputs.folder(tid)))

    def test_a_coding_tasks_line_hands_over_a_file_in_its_own_folder(self):
        from taskuary import waitroom
        tid = self.s.create_task({'Title': 'Check the Relias account', 'Kind': 'coding', 'Status': 'in_progress'}, 'o')
        with mock.patch.object(waitroom, 'deliver', return_value={'delivered': 0, 'state': 'working'}):
            general.take_line(self.s, tid, 'it was this person', [str(self.pic)], 'owner')
        files = general.waiting_lines(self.s, tid)[0]['files']
        self.assertEqual(len(files), 1); self.assertTrue(self.inside(tid, files[0]), files)

    def test_a_heard_line_keeps_its_files_in_the_chat(self):
        from taskuary import conversation
        tid = self.s.create_task({'Title': 'Check the Relias account', 'Kind': 'general', 'Status': 'in_progress'}, 'o')
        general.wait_line(self.s, tid, 'it was this person', [str(self.pic)])
        general.take_kept(self.s, tid)
        line = next(x for x in conversation.items(self.s, tid)['items'] if x['kind'] == 'line')
        self.assertEqual((line['text'], line['files']), ('it was this person', [str(self.pic)]))

    def test_a_task_new_makes_with_a_file_names_it_in_its_own_folder(self):
        c = TestClient(server.app)
        tid = c.post('/api/tasks', json={'Title': 'Who is this', 'Summary': 'Who is this?', 'Files': [str(self.pic)]}).json()['taskId']
        from taskuary import outputs, store
        t = self.s.get_task(tid)
        self.assertEqual(t['Summary'], 'Who is this?', 'his words alone: the file is a field beside them')
        self.assertEqual(store.files_of(t), [str(outputs.folder(tid) / 'the person.png')])

    # ...AND A CARD HIS LINE GREYED SAYS HIS WORDS, NEVER THE FILE BLOCK (the attach stress round, 2026-11-18): once heard, his line's body was the
    # words and the block (with_files) - now the words, its files a field beside them - and the greyed card's sentence read it as JSON - the block's path ran into "you wrote ... after it",
    # a line of the file alone read as the path, and a heard "42" (JSON, but no line) threw, taking the whole chat's payload with it
    def heard_card(self, text, files=()):
        from taskuary import conversation, proposals
        tid = self.s.create_task({'Title': 'Price site two', 'Kind': 'general', 'Status': 'in_progress'}, 'o')
        rid = self.s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Reason': 'close the issue', 'DraftText': json.dumps({'action': 'close_issue'})})
        self.s._exec("UPDATE review SET CreatedAt='2026-11-16 09:00:00' WHERE ReviewId=?", (rid,))
        general.wait_line(self.s, tid, text, list(files), line_id='l-1')
        general.take_kept(self.s, tid)
        from taskuary import store
        row = self.s.list_comments(tid, internal=True)[-1]
        self.assertEqual((row['Body'], store.files_of(row)), (text, list(files)), 'his words as the body, his files beside them')
        return tid, proposals.passed_why(self.s, self.s.get_review(rid))

    def test_a_card_his_line_with_a_file_greyed_says_his_words(self):
        self.assertEqual(self.heard_card('it was this person', [str(self.pic)])[1], 'Not sent - you wrote "it was this person · the person.png" after it')

    def test_a_card_a_file_alone_greyed_names_the_file(self):
        why = self.heard_card('', [str(self.pic)])[1]
        self.assertNotIn('ATTACHED', why); self.assertNotIn(str(self.d), why)
        self.assertEqual(why, 'Not sent - you wrote "the person.png" after it')

    def test_a_heard_line_that_reads_as_json_never_breaks_the_chat(self):
        from taskuary import conversation
        tid, why = self.heard_card('42')
        self.assertEqual(why, 'Not sent - you wrote "42" after it')
        self.assertTrue(conversation.items(self.s, tid)['items'])

    # ...AND ONLY A FILE HE UPLOADED IS HIS FILE (the attach stress round, 2026-11-18): the chat's box handed the agent whatever path the request
    # named - Taskuary's own config, with its tokens, read "ATTACHED FILES (read these files)" on his line and in the turn - where Continue's door
    # names only what this server saved under attachments/ (server.prompt_images). One rule, where every door's line goes (take_line)
    def test_a_line_names_only_the_files_this_server_saved(self):
        from taskuary import config, conversation, waitroom
        tid = self.s.create_task({'Title': 'Who is this', 'Kind': 'coding', 'Status': 'in_progress'}, 'o')
        # ...a file of Taskuary's own home - never its config.toml, which every later test reads (made here, it held one line, was cached
        # as the whole config, and every test after it in CI's shard read no AI connected and an out-of-date token)
        own = config.home() / 'kept-by-taskuary.txt'; own.write_text('token = "x"'); self.addCleanup(own.unlink, missing_ok=True)
        with mock.patch.object(waitroom, 'deliver', return_value={'delivered': 0, 'state': 'working'}):
            general.take_line(self.s, tid, 'look at these', [str(own), str(self.pic)], 'owner')
            with self.assertRaises(ValueError): general.take_line(self.s, tid, '', [str(own)], 'owner')    # ...nothing left to send: said, never an empty line
        [w] = general.waiting_lines(self.s, tid)
        self.assertEqual([os.path.basename(p) for p in w['files']], ['the person.png'])
        self.assertTrue(self.inside(tid, w['files'][0]))

    # ...AND WHAT HE SENT IS NEVER DRAWN AS WHAT THE AGENT MADE (the attach stress round, 2026-11-18, recorded): his file is copied into the
    # task's folder, and every file there is listed as the agent's work - his picture stood under the answer of the turn at work when he sent
    # it, a preview card with Download, though that turn never read it. A file on a line of his is his until an agent writes it again
    def test_a_file_he_sent_is_not_listed_as_the_agents_work_until_it_writes_it(self):
        import os
        from taskuary import outputs
        tid = self.s.create_task({'Title': 'Who is this', 'Kind': 'general', 'Status': 'in_progress'}, 'o')
        general.wait_line(self.s, tid, 'and this one', outputs.take_in(tid, [str(self.pic)]), line_id='l-1')
        general.take_kept(self.s, tid)
        self.s.add_comment(tid, 'assistant', general.ASSISTANT_TYPE, 'That is Gail Moreno at the offsite.')
        made = lambda: [o['name'] for o in server._assistant_payload(tid)['outputs']]
        self.assertEqual(made(), [])
        mine = outputs.named(tid, 'the person.png'); later = time.time() + 30
        os.utime(mine, (later, later))                                          # ...the agent wrote over it: now it is its work
        self.assertEqual(made(), ['the person.png'])

    # ...AND A LINE HE TAKES BACK TAKES ITS FILE BACK (the attach stress round, 2026-11-18): the trash dropped the line, and its copy stayed in the
    # task's folder - where the agent works, and where the chat then listed it as the agent's own. One another line of his sent stays
    def test_a_line_taken_back_takes_back_the_file_it_alone_sent(self):
        from taskuary import outputs
        tid = self.s.create_task({'Title': 'Who is this', 'Kind': 'general', 'Status': 'in_progress'}, 'o')
        other = self.d / '20991231-235959-def456-the venue.png'; other.write_bytes(b'\x89PNG venue'); self.addCleanup(other.unlink, missing_ok=True)
        general.wait_line(self.s, tid, 'this one', outputs.take_in(tid, [str(self.pic), str(other)]), line_id='l-1')
        general.wait_line(self.s, tid, 'and again', outputs.take_in(tid, [str(other)]), line_id='l-2')
        self.assertEqual(general.drop_line(self.s, tid, 'l-1'), {'ok': True})
        self.assertEqual(sorted(o['name'] for o in outputs.listing(tid)), ['the venue.png'])
        self.assertEqual(server._assistant_payload(tid)['outputs'], [])


# A TASK MADE IN NEW WITH A FILE OPENS ITS CHAT WITH HIS WORDS AND THE FILE'S PILL (the stress round of New's attachments): its ask line is the
# task's own Summary - his words, then the block naming the file - and it was drawn with no files at all, so the paths stood in his bubble as
# text and no pill was drawn. Its files are the task's Files field now, read by ownwork.ask as a line's are by general.his_line
class NewTasksAskKeepsItsFiles(unittest.TestCase):
    def setUp(self):
        from taskuary import config
        self.s = MemoryStore()
        self.d = config.home() / 'attachments' / 'prompt' / '209901'; self.d.mkdir(parents=True, exist_ok=True)
        p = mock.patch.object(server, 'store', self.s); p.start(); self.addCleanup(p.stop)

    def made(self, name, data, words='what does this say?'):
        f = self.d / f'20991231-235959-abc123-{name}'; f.write_bytes(data); self.addCleanup(f.unlink, missing_ok=True)
        c = TestClient(server.app)
        tid = c.post('/api/tasks', json={'Title': words, 'Summary': words, 'Files': [str(f)], 'Kind': 'general'}).json()['taskId']
        from taskuary import ownwork, conversation, chatlog
        # ...its session opens (ownwork.ensure) and its first turn is heard: the chat opens on his ask (chatlog.opener)
        ownwork.ensure(self.s, tid); chatlog.heard(self.s, tid, [('turn', 'first')], time.time())
        return tid, next(x for x in conversation.items(self.s, tid)['items'] if x['kind'] == 'line')

    def test_each_kind_of_file_is_a_pill_on_the_ask_not_a_path_in_its_words(self):
        from taskuary import outputs
        for name, data in (('shot.png', b'\x89PNG fake'), ('q3 report.pdf', b'%PDF-1.4'), ('ledger.xlsx', b'PK\x03\x04'),
                           ('rows.csv', b'a,b\n1,2\n'), ('memo.docx', b'PK\x03\x04')):
            with self.subTest(name):
                tid, line = self.made(name, data)
                self.assertEqual(line['text'], 'what does this say?')
                self.assertEqual(line['files'], [str(outputs.folder(tid) / name)])
                self.assertTrue((outputs.folder(tid) / name).is_file())
                from taskuary import ownwork
                self.assertEqual(ownwork.row_for(self.s, tid)['BodyText'], 'what does this say?', 'his message in Came from is his words, no path')


# ...AND SEND TO AGENT ON A REPORT, A DASHBOARD OR AN FYI IS THE SAME (the stress round, 2026-11-18): his words and the picture he put on the
# box ride the dispatch's instruction, which never went through the task's folder - the agent was told the upload's path under Taskuary's own
# attachments, and on a held sender's task the line waited with the files block spelled out as words, no pill
class SendToAgentCarriesItsFiles(AttachedFilesReachTheAgent):
    class Session:
        quick, provider, model = False, 'Claude Code', ''
        def __init__(self): self.said = []
        # ...the turn names his files from the field it is handed (attachments): said here as the prompt the turn builds from them
        def send_prompt(self, prompt, attachments=None, brief=False): self.said.append(general.with_files(prompt, attachments or []))
        def info(self, tail=0): return {}

    def send(self, mid, words):
        from fastapi import BackgroundTasks
        bg, ses = BackgroundTasks(), self.Session()
        # ...his words take the road every typed line takes (general.take_line): what it is handed is what the turn names
        typed = lambda store, tid, text, files=None, *a, **k: ses.said.append(general.with_files(text, files or []))
        with mock.patch.object(general, 'start_session', return_value=ses), mock.patch.object(general, 'take_line', side_effect=typed):
            out = server.dispatch_message(mid, server.DispatchBody(kind='general', instruction=words, files=[str(self.pic)]), bg)
            for t in bg.tasks: t.func(*t.args, **t.kwargs)
        return out, ses.said

    def test_a_report_sent_on_with_a_picture_names_it_in_the_tasks_folder(self):
        mid = self.s.add_message({'ExternalId': 'r1', 'Channel': 'report', 'SourceName': 'Weekly AR aging', 'Subject': 'Weekly AR aging', 'BodyText': '| Payworth | 95 |'})
        with mock.patch('taskuary.origin.hold', return_value=None):
            out, said = self.send(mid, 'Is this invoice on it?')
        self.assertEqual(len(said), 1, out)
        self.assertNotIn(str(self.pic), said[0]); self.assertIn(str(outputs_folder(out['taskId'])), said[0])

    def test_a_held_senders_fyi_keeps_his_line_with_its_files_as_files(self):
        mid = self.s.add_message({'ExternalId': 'f1', 'Channel': 'email', 'FromEmail': 'billing@vendor.example', 'FromName': 'Trainly',
                                  'Subject': 'Renewal notice', 'BodyText': 'Your plan renews on Dec 1.', 'Status': 'filed'})
        with mock.patch('taskuary.origin.hold', return_value={'line': 'You have not trusted Trainly yet.'}):
            out, said = self.send(mid, 'Is this invoice theirs?')
        self.assertEqual((out['dispatch'], said), ('held', []))
        line = general.waiting_lines(self.s, out['taskId'])[0]
        self.assertEqual(line['text'], 'Is this invoice theirs?')
        self.assertEqual(len(line['files']), 1); self.assertTrue(self.inside(out['taskId'], line['files'][0]), line['files'])

    def test_an_fyi_handfuls_line_draws_his_words_and_the_agent_still_reads_the_other_lines(self):
        """Send to agent on one line of an FYI handful: the page writes the handful's other lines under his words for the agent to read - his
        bubble drew them, minted ids and all, as if he had typed them."""
        from taskuary import conversation
        mid = self.s.add_message({'ExternalId': 'f1', 'Channel': 'email', 'FromEmail': 'erin@northwind.example', 'FromName': 'Erin Blake',
                                  'Subject': 'Office closed Friday', 'BodyText': 'The office is closed on Friday.', 'Status': 'filed'})
        also = '\n\nTHE OTHER MESSAGES OF THIS LIST IT IS ABOUT (read each with read_message)\nm7 - Gail Moreno: Parking moves Monday'
        with mock.patch('taskuary.origin.hold', return_value=None):
            out, said = self.send(mid, f'Which of these change my week?{also}')
        self.assertIn('m7 - Gail Moreno: Parking moves Monday', said[0])                            # ...the agent is told
        general.wait_line(self.s, out['taskId'], f'Which of these change my week?{also}', [str(outputs_folder(out['taskId']) / 'the person.png')], line_id='l-9')
        general.take_kept(self.s, out['taskId'])                                                   # ...and the turn keeps it as his line
        line = next(x for x in conversation.items(self.s, out['taskId'])['items'] if x['kind'] == 'line')
        self.assertEqual(line['text'], 'Which of these change my week?')
        self.assertEqual(len(line['files']), 1)
        # ...held for a sender not yet trusted, the same line by the box
        general.wait_line(self.s, out['taskId'], f'And this one?{also}')
        # (the FYI itself waits by the box here too: its hand-over, which hears it, is the session mocked above)
        self.assertEqual([p['text'] for p in conversation.items(self.s, out['taskId'])['pending'] if p['kind'] == 'line'], ['And this one?'])


def outputs_folder(tid):
    from taskuary import outputs
    return outputs.folder(tid)


# ATTACHMENTS ARE A FIELD (the design loop, 2026-11-20): every door wrote his files into his words as a block, ~40 readers parsed it back, and a
# door that wrote it slightly differently lost them from his bubble. A line, a task's ask and a kept note hold them in a Files field beside the
# words; a home written before keeps every file it had - the block at the end of a row's words is moved into the field once, at start-up
def test_a_line_and_an_ask_written_before_the_field_keep_their_files_after_the_upgrade():
    from taskuary import ownwork
    from taskuary.store import files_of
    s = MemoryStore()
    tid = s.create_task({'Title': 'Who is this', 'Kind': 'general', 'Status': 'open', 'OriginBase': 'owner'}, 'o')
    block = lambda words, *fs: words + '\n\nATTACHED IMAGES (read these files)\n' + '\n'.join(fs)
    s._exec('UPDATE task SET Summary=? WHERE TaskId=?', (block('who is this?', '/w/TQ-0001/badge.png'), tid))
    s._exec("INSERT INTO comment (TaskId,Actor,ActorType,Body,CreatedAt,LineId) VALUES (?,?,?,?,?,?)",
            (tid, 'owner', general.USER_TYPE, block('and her?', '/w/TQ-0001/a.png', '/w/TQ-0001/b.png'), '2026-11-19 09:00:00', 'l-old'))
    s._exec("INSERT INTO comment (TaskId,Actor,ActorType,Body,CreatedAt) VALUES (?,?,?,?,?)",
            (tid, 'owner', general.WAITING_TYPE, json.dumps({'text': 'one more', 'files': ['/w/TQ-0001/c.png'], 'after': 0}), '2026-11-19 09:01:00'))
    with s.lock: s._files_out()
    rows = s.list_comments(tid, internal=True)
    assert [(general.his_line(r)['text'], files_of(r)) for r in rows] == [('and her?', ['/w/TQ-0001/a.png', '/w/TQ-0001/b.png']),
                                                                          ('one more', ['/w/TQ-0001/c.png'])]
    assert 'ATTACHED' not in ''.join(str(r['Body']) for r in rows)
    t = s.get_task(tid)
    assert (t['Summary'], files_of(t)) == ('who is this?', ['/w/TQ-0001/badge.png'])
    assert ownwork.ask(s, t) == {'text': 'who is this?', 'files': ['/w/TQ-0001/badge.png']}
    # ...and the prompt still names them, built from the field (general.prompt_line)
    assert general.prompt_line(rows[0]).endswith('ATTACHED IMAGES (read these files)\n/w/TQ-0001/a.png\n/w/TQ-0001/b.png')



# HIS LINE UNDER A QUESTION ANSWERS IT (walk 10, 2026-11-23): an API agent asked one question and went on working; he typed the answer while it
# worked, the turn used it - and every later turn was told it still waited over a box still asking for it
def test_a_line_typed_while_the_agent_asks_answers_its_question_and_nothing_says_it_still_waits():
    from taskuary import waitroom, workerstate as ws
    s = MemoryStore()
    tid = s.create_task({'Title': 'Board pack', 'Kind': 'coding', 'Status': 'in_progress'}, 'o')
    ws.record(s, tid, 'run1', 'input_needed', request_id='ask1', text='Who are the other board members?', source='api')
    ws.record(s, tid, 'run1', 'input_needed', request_id='signin:board.example', text='Sign in to board.example', source='api')
    with mock.patch.object(waitroom, 'deliver', return_value={'delivered': 0, 'state': 'working'}):
        general.take_line(s, tid, 'Erin and Paula, one email each.', None, 'owner')
    # ...and the sign-in's card, his step on the page, is one his line moved past (locked rules 4 and 10): greyed for good, its request closed
    # in Taskuary's words - never as his no (proposals.set_aside_drafts)
    from taskuary.proposals import STEP_PASSED
    assert ws.status(s, tid)['requests'] == []
    assert [e['Text'] for e in ws.events(s, tid, 'run1') if e['Kind'] == 'answered' and e['RequestId'] == 'signin:board.example'] == [STEP_PASSED]
    from taskuary import events
    assert 'other board members' not in events.take(s, tid)[0], 'nothing says it still waits'
